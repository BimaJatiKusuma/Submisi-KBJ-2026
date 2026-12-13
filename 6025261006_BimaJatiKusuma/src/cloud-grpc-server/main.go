package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"sync/atomic"
	"syscall"
	"time"

	pb "cloud-grpc-server/pb"

	"google.golang.org/grpc"
	"google.golang.org/grpc/keepalive"
	"google.golang.org/protobuf/proto"
)

type TelemetryRecordJSON struct {
	ID         int64   `json:"id"`
	FrameID    int32   `json:"frame_id"`
	TrackID    int32   `json:"track_id"`
	BboxX      float32 `json:"bbox_x"`
	BboxY      float32 `json:"bbox_y"`
	BboxW      float32 `json:"bbox_w"`
	BboxH      float32 `json:"bbox_h"`
	Confidence float32 `json:"confidence"`
	Timestamp  string  `json:"timestamp"`
}

type TelemetryBatchJSON struct {
	BatchID      string                `json:"batch_id"`
	SentUnixNano int64                 `json:"sent_unix_nano"`
	Records      []TelemetryRecordJSON `json:"records"`
}

type HTTPResponseAck struct {
	Success        bool   `json:"success"`
	ReceivedCount  int32  `json:"received_count"`
	Message        string `json:"message"`
	ServerUnixNano int64  `json:"server_unix_nano"`
}

type telemetryServer struct {
	pb.UnimplementedTelemetryServiceServer
	totalBatches atomic.Int64
	totalRecords atomic.Int64
	totalBytes   atomic.Int64
}

func (s *telemetryServer) SendBatch(ctx context.Context, batch *pb.TelemetryBatch) (*pb.TelemetryAck, error) {
	count := int32(len(batch.GetRecords()))
	batches := s.totalBatches.Add(1)
	records := s.totalRecords.Add(int64(count))

	if batches%50 == 0 || batches == 1 {
		log.Printf("[cloud-grpc-server][gRPC] Received batch=%s | batch_records=%d | total_batches=%d | total_records=%d",
			batch.GetBatchId(), count, batches, records)
	}

	return &pb.TelemetryAck{
		Success:        true,
		ReceivedCount:  count,
		Message:        "ACK",
		ServerUnixNano: time.Now().UnixNano(),
	}, nil
}

func (s *telemetryServer) StreamBatches(stream pb.TelemetryService_StreamBatchesServer) error {
	for {
		batch, err := stream.Recv()
		if err == io.EOF {
			return nil
		}
		if err != nil {
			return err
		}
		count := int32(len(batch.GetRecords()))
		batches := s.totalBatches.Add(1)
		records := s.totalRecords.Add(int64(count))

		if batches%50 == 0 || batches == 1 {
			log.Printf("[cloud-grpc-server][gRPC-Stream] batch=%s | batch_records=%d | total_batches=%d | total_records=%d",
				batch.GetBatchId(), count, batches, records)
		}

		ack := &pb.TelemetryAck{
			Success:        true,
			ReceivedCount:  count,
			Message:        "STREAM_ACK",
			ServerUnixNano: time.Now().UnixNano(),
		}
		if err := stream.Send(ack); err != nil {
			return err
		}
	}
}

func main() {
	grpcPort := os.Getenv("GRPC_PORT")
	if grpcPort == "" {
		grpcPort = "50051"
	}
	httpPort := os.Getenv("HTTP_PORT")
	if httpPort == "" {
		httpPort = "8080"
	}

	srv := &telemetryServer{}

	// --- 1. gRPC Server Setup ---
	lis, err := net.Listen("tcp", fmt.Sprintf("0.0.0.0:%s", grpcPort))
	if err != nil {
		log.Fatalf("[cloud-grpc-server] Failed to listen on gRPC port %s: %v", grpcPort, err)
	}

	kaParams := keepalive.ServerParameters{
		MaxConnectionIdle: 5 * time.Minute,
		Time:              10 * time.Second,
		Timeout:           3 * time.Second,
	}
	kaPolicy := keepalive.EnforcementPolicy{
		MinTime:             1 * time.Second,
		PermitWithoutStream: true,
	}

	grpcServer := grpc.NewServer(
		grpc.MaxRecvMsgSize(64*1024*1024),
		grpc.MaxSendMsgSize(64*1024*1024),
		grpc.KeepaliveParams(kaParams),
		grpc.KeepaliveEnforcementPolicy(kaPolicy),
	)
	pb.RegisterTelemetryServiceServer(grpcServer, srv)

	go func() {
		log.Printf("[cloud-grpc-server] Listening gRPC on 0.0.0.0:%s (HTTP/2 + Protobuf)", grpcPort)
		if err := grpcServer.Serve(lis); err != nil && err != grpc.ErrServerStopped {
			log.Fatalf("[cloud-grpc-server] gRPC serve error: %v", err)
		}
	}()

	// --- 2. HTTP/1.1 REST Server Setup ---
	mux := http.NewServeMux()

	// JSON REST Endpoint
	mux.HandleFunc("/api/v1/telemetry", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method Not Allowed", http.StatusMethodNotAllowed)
			return
		}
		body, err := io.ReadAll(r.Body)
		if err != nil {
			http.Error(w, "Read error", http.StatusBadRequest)
			return
		}
		defer r.Body.Close()

		var batch TelemetryBatchJSON
		if err := json.Unmarshal(body, &batch); err != nil {
			http.Error(w, fmt.Sprintf("JSON unmarshal error: %v", err), http.StatusBadRequest)
			return
		}

		count := int32(len(batch.Records))
		batches := srv.totalBatches.Add(1)
		records := srv.totalRecords.Add(int64(count))
		srv.totalBytes.Add(int64(len(body)))

		if batches%50 == 0 || batches == 1 {
			log.Printf("[cloud-grpc-server][REST-JSON] batch=%s | records=%d | total_batches=%d | total_records=%d",
				batch.BatchID, count, batches, records)
		}

		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_ = json.NewEncoder(w).Encode(HTTPResponseAck{
			Success:        true,
			ReceivedCount:  count,
			Message:        "ACK_JSON",
			ServerUnixNano: time.Now().UnixNano(),
		})
	})

	// Protobuf REST Endpoint
	mux.HandleFunc("/api/v1/telemetry/proto", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method Not Allowed", http.StatusMethodNotAllowed)
			return
		}
		body, err := io.ReadAll(r.Body)
		if err != nil {
			http.Error(w, "Read error", http.StatusBadRequest)
			return
		}
		defer r.Body.Close()

		var batch pb.TelemetryBatch
		if err := proto.Unmarshal(body, &batch); err != nil {
			http.Error(w, fmt.Sprintf("Protobuf unmarshal error: %v", err), http.StatusBadRequest)
			return
		}

		count := int32(len(batch.GetRecords()))
		batches := srv.totalBatches.Add(1)
		records := srv.totalRecords.Add(int64(count))
		srv.totalBytes.Add(int64(len(body)))

		if batches%50 == 0 || batches == 1 {
			log.Printf("[cloud-grpc-server][REST-Protobuf] batch=%s | records=%d | total_batches=%d | total_records=%d",
				batch.GetBatchId(), count, batches, records)
		}

		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_ = json.NewEncoder(w).Encode(HTTPResponseAck{
			Success:        true,
			ReceivedCount:  count,
			Message:        "ACK_PROTO",
			ServerUnixNano: time.Now().UnixNano(),
		})
	})

	// Health check endpoint
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("OK"))
	})

	httpServer := &http.Server{
		Addr:         fmt.Sprintf("0.0.0.0:%s", httpPort),
		Handler:      mux,
		ReadTimeout:  10 * time.Second,
		WriteTimeout: 10 * time.Second,
	}

	go func() {
		log.Printf("[cloud-grpc-server] Listening HTTP REST on 0.0.0.0:%s (/api/v1/telemetry & /api/v1/telemetry/proto)", httpPort)
		if err := httpServer.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("[cloud-grpc-server] HTTP serve error: %v", err)
		}
	}()

	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, syscall.SIGINT, syscall.SIGTERM)
	sig := <-sigCh
	log.Printf("[cloud-grpc-server] Received signal %v, shutting down... Total batches=%d, Total records=%d",
		sig, srv.totalBatches.Load(), srv.totalRecords.Load())

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = httpServer.Shutdown(ctx)
	grpcServer.GracefulStop()
}
