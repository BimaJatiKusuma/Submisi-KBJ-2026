package main

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"sync/atomic"
	"syscall"
	"time"

	pb "edge-daemon/pb"

	"github.com/eclipse/paho.golang/paho"
	"google.golang.org/grpc"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/protobuf/proto"
	_ "modernc.org/sqlite"
)

type TelemetryRow struct {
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

type MQTTBatchPayload struct {
	BatchID      string         `json:"batch_id"`
	SentUnixNano int64          `json:"sent_unix_nano"`
	Records      []TelemetryRow `json:"records"`
}

type DaemonMetrics struct {
	Protocol            string  `json:"protocol"`
	BatchSize           int     `json:"batch_size"`
	Connected           bool    `json:"connected"`
	TotalBatchesSynced  int64   `json:"total_batches_synced"`
	TotalRowsSynced     int64   `json:"total_rows_synced"`
	TotalPayloadBytes   int64   `json:"total_payload_bytes"`
	TotalWireBytes      int64   `json:"total_wire_bytes"`
	TotalFailedAttempts int64   `json:"total_failed_attempts"`
	AvgSqlReadMs        float64 `json:"avg_sql_read_ms"`
	AvgSerializeMs      float64 `json:"avg_serialize_ms"`
	AvgNetworkRttMs     float64 `json:"avg_network_rtt_ms"`
	AvgSqlUpdateMs      float64 `json:"avg_sql_update_ms"`
	AvgBatchTotalMs     float64 `json:"avg_batch_total_ms"`
	InternalRecoveryMs  float64 `json:"internal_recovery_ms"`
	UpdatedAtUnixMs     int64   `json:"updated_at_unix_ms"`
}

type MQTTTransmitter struct {
	brokerAddr   string
	resolvedAddr string
	topic        string
	conn         net.Conn
	client       *paho.Client
}

func NewMQTTTransmitter(brokerAddr, topic string) *MQTTTransmitter {
	resolved := brokerAddr
	if tcpAddr, err := net.ResolveTCPAddr("tcp", brokerAddr); err == nil {
		resolved = tcpAddr.String()
	}
	return &MQTTTransmitter{
		brokerAddr:   brokerAddr,
		resolvedAddr: resolved,
		topic:        topic,
	}
}

func (m *MQTTTransmitter) Close() {
	if m.client != nil {
		_ = m.client.Disconnect(&paho.Disconnect{ReasonCode: 0})
		m.client = nil
	}
	if m.conn != nil {
		_ = m.conn.Close()
		m.conn = nil
	}
}

func (m *MQTTTransmitter) EnsureConnected(ctx context.Context) error {
	if m.client != nil && m.conn != nil {
		return nil
	}
	m.Close()

	if m.resolvedAddr == m.brokerAddr {
		if tcpAddr, err := net.ResolveTCPAddr("tcp", m.brokerAddr); err == nil {
			m.resolvedAddr = tcpAddr.String()
		}
	}

	dialer := net.Dialer{Timeout: 300 * time.Millisecond}
	conn, err := dialer.DialContext(ctx, "tcp", m.resolvedAddr)
	if err != nil {
		return fmt.Errorf("mqtt dial failed: %w", err)
	}

	client := paho.NewClient(paho.ClientConfig{
		Conn: conn,
		OnClientError: func(err error) {
			// Handled on next publish call
		},
	})

	connCtx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel()

	cp := &paho.Connect{
		KeepAlive:  10,
		ClientID:   fmt.Sprintf("edge-daemon-mqtt-%d", time.Now().UnixNano()%100000),
		CleanStart: true,
	}
	ca, err := client.Connect(connCtx, cp)
	if err != nil {
		_ = conn.Close()
		return fmt.Errorf("mqtt v5 connect failed: %w", err)
	}
	if ca.ReasonCode != 0 {
		_ = conn.Close()
		return fmt.Errorf("mqtt v5 connect rejected with reason code: %d", ca.ReasonCode)
	}

	m.conn = conn
	m.client = client
	log.Printf("[edge-daemon][MQTT] Connected to broker via %s (MQTT v5, QoS 1)", m.brokerAddr)
	return nil
}

func (m *MQTTTransmitter) SendBatch(ctx context.Context, batchID string, rows []TelemetryRow) (int64, int64, float64, float64, error) {
	return m.SendBatchJSON(ctx, batchID, rows)
}

func (m *MQTTTransmitter) SendBatchJSON(ctx context.Context, batchID string, rows []TelemetryRow) (int64, int64, float64, float64, error) {
	tSer0 := time.Now()
	payloadStruct := MQTTBatchPayload{
		BatchID:      batchID,
		SentUnixNano: tSer0.UnixNano(),
		Records:      rows,
	}
	payloadBytes, err := json.Marshal(&payloadStruct)
	if err != nil {
		return 0, 0, 0, 0, err
	}
	serMs := float64(time.Since(tSer0).Microseconds()) / 1000.0

	tNet0 := time.Now()
	if err := m.EnsureConnected(ctx); err != nil {
		return 0, 0, serMs, 0, err
	}

	pubCtx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel()

	resp, err := m.client.Publish(pubCtx, &paho.Publish{
		QoS:     1,
		Retain:  false,
		Topic:   m.topic,
		Payload: payloadBytes,
	})
	netMs := float64(time.Since(tNet0).Microseconds()) / 1000.0
	if err != nil {
		m.Close()
		return 0, 0, serMs, netMs, fmt.Errorf("mqtt publish QoS 1 failed: %w", err)
	}
	if resp != nil && resp.ReasonCode >= 0x80 {
		m.Close()
		return 0, 0, serMs, netMs, fmt.Errorf("mqtt PUBACK reason code error: %d", resp.ReasonCode)
	}

	// Estimate MQTT v5 + TCP/IP wire overhead:
	// MQTT fixed+variable header (~7 bytes + topic length) + PUBACK (4 bytes) + TCP/IP headers (~66 bytes per segment)
	pLen := int64(len(payloadBytes))
	segments := (pLen + 1459) / 1460
	wireBytes := pLen + int64(len(m.topic)) + 15 + segments*66 + 70
	return pLen, wireBytes, serMs, netMs, nil
}

func (m *MQTTTransmitter) SendBatchProto(ctx context.Context, batchID string, rows []TelemetryRow) (int64, int64, float64, float64, error) {
	tSer0 := time.Now()
	pbRecords := make([]*pb.TelemetryRecord, len(rows))
	for i, r := range rows {
		pbRecords[i] = &pb.TelemetryRecord{
			Id:         r.ID,
			FrameId:    r.FrameID,
			TrackId:    r.TrackID,
			BboxX:      r.BboxX,
			BboxY:      r.BboxY,
			BboxW:      r.BboxW,
			BboxH:      r.BboxH,
			Confidence: r.Confidence,
			Timestamp:  r.Timestamp,
		}
	}
	batchMsg := &pb.TelemetryBatch{
		BatchId:      batchID,
		SentUnixNano: tSer0.UnixNano(),
		Records:      pbRecords,
	}
	payloadBytes, err := proto.Marshal(batchMsg)
	if err != nil {
		return 0, 0, 0, 0, err
	}
	serMs := float64(time.Since(tSer0).Microseconds()) / 1000.0

	tNet0 := time.Now()
	if err := m.EnsureConnected(ctx); err != nil {
		return 0, 0, serMs, 0, err
	}

	pubCtx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel()

	resp, err := m.client.Publish(pubCtx, &paho.Publish{
		QoS:     1,
		Retain:  false,
		Topic:   m.topic + "/proto",
		Payload: payloadBytes,
	})
	netMs := float64(time.Since(tNet0).Microseconds()) / 1000.0
	if err != nil {
		m.Close()
		return 0, 0, serMs, netMs, fmt.Errorf("mqtt publish proto QoS 1 failed: %w", err)
	}
	if resp != nil && resp.ReasonCode >= 0x80 {
		m.Close()
		return 0, 0, serMs, netMs, fmt.Errorf("mqtt PUBACK reason code error: %d", resp.ReasonCode)
	}

	pLen := int64(len(payloadBytes))
	segments := (pLen + 1459) / 1460
	wireBytes := pLen + int64(len(m.topic)+6) + 15 + segments*66 + 70
	return pLen, wireBytes, serMs, netMs, nil
}

type GRPCTransmitter struct {
	serverAddr   string
	resolvedAddr string
	conn         *grpc.ClientConn
	client       pb.TelemetryServiceClient
	stream       pb.TelemetryService_StreamBatchesClient
	streamCtx    context.Context
	streamStop   context.CancelFunc
}

func NewGRPCTransmitter(serverAddr string) *GRPCTransmitter {
	resolved := serverAddr
	if tcpAddr, err := net.ResolveTCPAddr("tcp", serverAddr); err == nil {
		resolved = tcpAddr.String()
	}
	return &GRPCTransmitter{
		serverAddr:   serverAddr,
		resolvedAddr: resolved,
	}
}

func (g *GRPCTransmitter) Close() {
	if g.streamStop != nil {
		g.streamStop()
		g.streamStop = nil
	}
	if g.stream != nil {
		_ = g.stream.CloseSend()
		g.stream = nil
	}
	if g.conn != nil {
		_ = g.conn.Close()
		g.conn = nil
		g.client = nil
	}
}

func (g *GRPCTransmitter) EnsureConnected(ctx context.Context) error {
	if g.client != nil && g.conn != nil && g.stream != nil {
		return nil
	}
	g.Close()

	if g.resolvedAddr == g.serverAddr {
		if tcpAddr, err := net.ResolveTCPAddr("tcp", g.serverAddr); err == nil {
			g.resolvedAddr = tcpAddr.String()
		}
	}

	conn, err := grpc.NewClient(
		"passthrough:///"+g.resolvedAddr,
		grpc.WithTransportCredentials(insecure.NewCredentials()),
		grpc.WithContextDialer(func(dialCtx context.Context, addr string) (net.Conn, error) {
			d := net.Dialer{Timeout: 300 * time.Millisecond}
			return d.DialContext(dialCtx, "tcp", addr)
		}),
		grpc.WithDefaultCallOptions(
			grpc.MaxCallSendMsgSize(64*1024*1024),
			grpc.MaxCallRecvMsgSize(64*1024*1024),
		),
	)
	if err != nil {
		return fmt.Errorf("grpc client init failed: %w", err)
	}
	client := pb.NewTelemetryServiceClient(conn)
	sCtx, sCancel := context.WithCancel(ctx)

	streamCh := make(chan struct {
		stream pb.TelemetryService_StreamBatchesClient
		err    error
	}, 1)
	go func() {
		st, sErr := client.StreamBatches(sCtx)
		streamCh <- struct {
			stream pb.TelemetryService_StreamBatchesClient
			err    error
		}{st, sErr}
	}()

	var stream pb.TelemetryService_StreamBatchesClient
	select {
	case <-ctx.Done():
		sCancel()
		_ = conn.Close()
		return ctx.Err()
	case <-time.After(1500 * time.Millisecond):
		sCancel()
		_ = conn.Close()
		return fmt.Errorf("grpc StreamBatches handshake timeout after 1.5s")
	case res := <-streamCh:
		if res.err != nil {
			sCancel()
			_ = conn.Close()
			return fmt.Errorf("grpc StreamBatches open failed: %w", res.err)
		}
		stream = res.stream
	}

	g.conn = conn
	g.client = client
	g.stream = stream
	g.streamCtx = sCtx
	g.streamStop = sCancel
	log.Printf("[edge-daemon][GRPC] Connected to cloud-grpc-server via %s (%s, HTTP/2 StreamBatches)", g.serverAddr, g.resolvedAddr)
	return nil
}

func (g *GRPCTransmitter) SendBatch(ctx context.Context, batchID string, rows []TelemetryRow) (int64, int64, float64, float64, error) {
	tSer0 := time.Now()
	pbRecords := make([]*pb.TelemetryRecord, len(rows))
	for i, r := range rows {
		pbRecords[i] = &pb.TelemetryRecord{
			Id:         r.ID,
			FrameId:    r.FrameID,
			TrackId:    r.TrackID,
			BboxX:      r.BboxX,
			BboxY:      r.BboxY,
			BboxW:      r.BboxW,
			BboxH:      r.BboxH,
			Confidence: r.Confidence,
			Timestamp:  r.Timestamp,
		}
	}
	batchMsg := &pb.TelemetryBatch{
		BatchId:      batchID,
		SentUnixNano: tSer0.UnixNano(),
		Records:      pbRecords,
	}
	pLen := int64(proto.Size(batchMsg))
	serMs := float64(time.Since(tSer0).Microseconds()) / 1000.0

	tNet0 := time.Now()
	if err := g.EnsureConnected(ctx); err != nil {
		return 0, 0, serMs, 0, err
	}

	errCh := make(chan error, 1)
	var ack *pb.TelemetryAck
	go func() {
		if err := g.stream.Send(batchMsg); err != nil {
			errCh <- err
			return
		}
		resp, err := g.stream.Recv()
		ack = resp
		errCh <- err
	}()

	select {
	case <-ctx.Done():
		g.Close()
		return 0, 0, serMs, 0, ctx.Err()
	case <-time.After(2 * time.Second):
		g.Close()
		return 0, 0, serMs, 2000.0, fmt.Errorf("grpc StreamBatches timeout after 2s")
	case err := <-errCh:
		netMs := float64(time.Since(tNet0).Microseconds()) / 1000.0
		if err != nil {
			g.Close()
			return 0, 0, serMs, netMs, fmt.Errorf("grpc StreamBatches failed: %w", err)
		}
		if !ack.GetSuccess() || ack.GetReceivedCount() != int32(len(rows)) {
			g.Close()
			return 0, 0, serMs, netMs, fmt.Errorf("grpc invalid ACK: success=%v count=%d", ack.GetSuccess(), ack.GetReceivedCount())
		}
		// Estimate gRPC over HTTP/2 + TCP/IP wire overhead:
		// 5-byte gRPC length-prefixed header + HTTP/2 DATA frame (9 bytes) + TelemetryAck (24 bytes) + TCP/IP headers
		segments := (pLen + 1459) / 1460
		wireBytes := pLen + 5 + 9 + 24 + segments*66 + 70
		return pLen, wireBytes, serMs, netMs, nil
	}
}

type RESTTransmitter struct {
	serverURL string
	client    *http.Client
}

func NewRESTTransmitter(serverURL string) *RESTTransmitter {
	transport := &http.Transport{
		Proxy: http.ProxyFromEnvironment,
		DialContext: (&net.Dialer{
			Timeout:   1000 * time.Millisecond,
			KeepAlive: 30 * time.Second,
		}).DialContext,
		MaxIdleConns:        100,
		MaxIdleConnsPerHost: 100,
		IdleConnTimeout:     90 * time.Second,
		DisableKeepAlives:   false, // Explicit HTTP Persistent Connections (Keep-Alive)
	}
	return &RESTTransmitter{
		serverURL: strings.TrimRight(serverURL, "/"),
		client: &http.Client{
			Transport: transport,
			Timeout:   2 * time.Second,
		},
	}
}

func (r *RESTTransmitter) Close() {
	if r.client != nil {
		r.client.CloseIdleConnections()
	}
}

func (r *RESTTransmitter) SendBatchJSON(ctx context.Context, batchID string, rows []TelemetryRow) (int64, int64, float64, float64, error) {
	tSer0 := time.Now()
	payloadStruct := MQTTBatchPayload{
		BatchID:      batchID,
		SentUnixNano: tSer0.UnixNano(),
		Records:      rows,
	}
	payloadBytes, err := json.Marshal(&payloadStruct)
	if err != nil {
		return 0, 0, 0, 0, err
	}
	serMs := float64(time.Since(tSer0).Microseconds()) / 1000.0

	tNet0 := time.Now()
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, r.serverURL+"/api/v1/telemetry", bytes.NewReader(payloadBytes))
	if err != nil {
		return 0, 0, serMs, 0, err
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := r.client.Do(req)
	netMs := float64(time.Since(tNet0).Microseconds()) / 1000.0
	if err != nil {
		return 0, 0, serMs, netMs, fmt.Errorf("http REST JSON POST failed: %w", err)
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, resp.Body)

	if resp.StatusCode != http.StatusOK {
		return 0, 0, serMs, netMs, fmt.Errorf("http REST JSON status code error: %d", resp.StatusCode)
	}

	pLen := int64(len(payloadBytes))
	segments := (pLen + 1459) / 1460
	// HTTP/1.1 POST header (~180 bytes) + 200 OK header (~120 bytes) + TCP/IP overhead
	wireBytes := pLen + 180 + 120 + segments*66 + 70
	return pLen, wireBytes, serMs, netMs, nil
}

func (r *RESTTransmitter) SendBatchProto(ctx context.Context, batchID string, rows []TelemetryRow) (int64, int64, float64, float64, error) {
	tSer0 := time.Now()
	pbRecords := make([]*pb.TelemetryRecord, len(rows))
	for i, r := range rows {
		pbRecords[i] = &pb.TelemetryRecord{
			Id:         r.ID,
			FrameId:    r.FrameID,
			TrackId:    r.TrackID,
			BboxX:      r.BboxX,
			BboxY:      r.BboxY,
			BboxW:      r.BboxW,
			BboxH:      r.BboxH,
			Confidence: r.Confidence,
			Timestamp:  r.Timestamp,
		}
	}
	batchMsg := &pb.TelemetryBatch{
		BatchId:      batchID,
		SentUnixNano: tSer0.UnixNano(),
		Records:      pbRecords,
	}
	payloadBytes, err := proto.Marshal(batchMsg)
	if err != nil {
		return 0, 0, 0, 0, err
	}
	serMs := float64(time.Since(tSer0).Microseconds()) / 1000.0

	tNet0 := time.Now()
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, r.serverURL+"/api/v1/telemetry/proto", bytes.NewReader(payloadBytes))
	if err != nil {
		return 0, 0, serMs, 0, err
	}
	req.Header.Set("Content-Type", "application/x-protobuf")

	resp, err := r.client.Do(req)
	netMs := float64(time.Since(tNet0).Microseconds()) / 1000.0
	if err != nil {
		return 0, 0, serMs, netMs, fmt.Errorf("http REST Protobuf POST failed: %w", err)
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, resp.Body)

	if resp.StatusCode != http.StatusOK {
		return 0, 0, serMs, netMs, fmt.Errorf("http REST Protobuf status code error: %d", resp.StatusCode)
	}

	pLen := int64(len(payloadBytes))
	segments := (pLen + 1459) / 1460
	wireBytes := pLen + 180 + 120 + segments*66 + 70
	return pLen, wireBytes, serMs, netMs, nil
}

func initSQLite(dbPath string) (*sql.DB, error) {
	db, err := sql.Open("sqlite", dbPath)
	if err != nil {
		return nil, err
	}
	// Single connection pool ensures PRAGMAs apply consistently and avoids internal lock contention
	db.SetMaxOpenConns(1)
	db.SetMaxIdleConns(1)

	pragmas := []string{
		"PRAGMA journal_mode=WAL;",
		"PRAGMA synchronous=NORMAL;",
		"PRAGMA busy_timeout=5000;",
		`CREATE TABLE IF NOT EXISTS telemetry_buffer (
			id INTEGER PRIMARY KEY AUTOINCREMENT,
			frame_id INT NOT NULL,
			track_id INT NOT NULL,
			bbox_x FLOAT NOT NULL,
			bbox_y FLOAT NOT NULL,
			bbox_w FLOAT NOT NULL,
			bbox_h FLOAT NOT NULL,
			confidence FLOAT NOT NULL,
			timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
			status TEXT DEFAULT 'PENDING'
		);`,
		"CREATE INDEX IF NOT EXISTS idx_telemetry_status ON telemetry_buffer(status, id);",
	}

	for _, q := range pragmas {
		if _, err := db.Exec(q); err != nil {
			_ = db.Close()
			return nil, fmt.Errorf("failed executing init query (%s): %w", q, err)
		}
	}
	return db, nil
}

func fetchPendingBatch(ctx context.Context, db *sql.DB, batchSize int) ([]TelemetryRow, float64, error) {
	t0 := time.Now()
	rows, err := db.QueryContext(ctx,
		`SELECT id, frame_id, track_id, bbox_x, bbox_y, bbox_w, bbox_h, confidence, timestamp
		 FROM telemetry_buffer
		 WHERE status = 'PENDING'
		 ORDER BY id ASC
		 LIMIT ?`, batchSize)
	if err != nil {
		return nil, 0, err
	}
	defer rows.Close()

	result := make([]TelemetryRow, 0, batchSize)
	for rows.Next() {
		var r TelemetryRow
		if err := rows.Scan(&r.ID, &r.FrameID, &r.TrackID, &r.BboxX, &r.BboxY, &r.BboxW, &r.BboxH, &r.Confidence, &r.Timestamp); err != nil {
			return nil, 0, err
		}
		result = append(result, r)
	}
	if err := rows.Err(); err != nil {
		return nil, 0, err
	}
	readMs := float64(time.Since(t0).Microseconds()) / 1000.0
	return result, readMs, nil
}

func markBatchSynced(ctx context.Context, db *sql.DB, rows []TelemetryRow) (float64, error) {
	if len(rows) == 0 {
		return 0, nil
	}
	t0 := time.Now()
	minID := rows[0].ID
	maxID := rows[len(rows)-1].ID

	// Fast path when IDs are contiguous
	if maxID-minID+1 == int64(len(rows)) {
		_, err := db.ExecContext(ctx,
			"UPDATE telemetry_buffer SET status = 'SYNCED' WHERE id BETWEEN ? AND ? AND status = 'PENDING'",
			minID, maxID)
		updMs := float64(time.Since(t0).Microseconds()) / 1000.0
		return updMs, err
	}

	// Fallback for non-contiguous IDs
	placeholders := make([]string, len(rows))
	args := make([]interface{}, len(rows))
	for i, r := range rows {
		placeholders[i] = "?"
		args[i] = r.ID
	}
	query := fmt.Sprintf("UPDATE telemetry_buffer SET status = 'SYNCED' WHERE id IN (%s)", strings.Join(placeholders, ","))
	_, err := db.ExecContext(ctx, query, args...)
	updMs := float64(time.Since(t0).Microseconds()) / 1000.0
	return updMs, err
}

func writeMetricsSnapshot(path string, m DaemonMetrics) {
	data, err := json.Marshal(m)
	if err != nil {
		return
	}
	tmpPath := path + ".tmp"
	if err := os.WriteFile(tmpPath, data, 0644); err == nil {
		_ = os.Rename(tmpPath, path)
	}
}

func main() {
	dbPath := os.Getenv("DB_PATH")
	if dbPath == "" {
		dbPath = "/data/edge_buffer.db"
	}
	metricsPath := os.Getenv("METRICS_PATH")
	if metricsPath == "" {
		metricsPath = "/data/daemon_metrics.json"
	}
	protocol := strings.ToUpper(strings.TrimSpace(os.Getenv("PROTOCOL")))
	if protocol == "" {
		protocol = "MQTT"
	}
	batchSize := 500
	if bsStr := os.Getenv("BATCH_SIZE"); bsStr != "" {
		if v, err := strconv.Atoi(bsStr); err == nil && v > 0 {
			batchSize = v
		}
	}
	mqttBrokerAddr := os.Getenv("MQTT_BROKER_ADDR")
	if mqttBrokerAddr == "" {
		mqttBrokerAddr = "toxiproxy:1884"
	}
	mqttTopic := os.Getenv("MQTT_TOPIC")
	if mqttTopic == "" {
		mqttTopic = "edge/mot20/telemetry"
	}
	grpcServerAddr := os.Getenv("GRPC_SERVER_ADDR")
	if grpcServerAddr == "" {
		grpcServerAddr = "toxiproxy:50052"
	}
	restServerAddr := os.Getenv("REST_SERVER_ADDR")
	if restServerAddr == "" {
		restServerAddr = "http://toxiproxy:8081"
	}

	log.Printf("[edge-daemon] Starting Decoupled Telemetry Daemon | PROTOCOL=%s | BATCH_SIZE=%d | DB=%s",
		protocol, batchSize, dbPath)

	db, err := initSQLite(dbPath)
	if err != nil {
		log.Fatalf("[edge-daemon] SQLite initialization failed: %v", err)
	}
	defer db.Close()

	mqttTx := NewMQTTTransmitter(mqttBrokerAddr, mqttTopic)
	defer mqttTx.Close()

	grpcTx := NewGRPCTransmitter(grpcServerAddr)
	defer grpcTx.Close()

	restTx := NewRESTTransmitter(restServerAddr)
	defer restTx.Close()

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	var (
		totalBatchesSynced  int64
		totalRowsSynced     int64
		totalPayloadBytes   int64
		totalWireBytes      int64
		totalFailedAttempts int64
		sumSqlReadMs        float64
		sumSerializeMs      float64
		sumNetworkRttMs     float64
		sumSqlUpdateMs      float64
		sumBatchTotalMs     float64
		internalRecoveryMs  float64
		inOutage            bool
		inRecoveryDrain     bool
		recoveryStartTime   time.Time
		isConnected         atomic.Bool
	)

	lastLog := time.Now()
	lastMetricsWrite := time.Now()

	for ctx.Err() == nil {
		batchStart := time.Now()
		rows, readMs, err := fetchPendingBatch(ctx, db, batchSize)
		if err != nil {
			if ctx.Err() != nil {
				break
			}
			log.Printf("[edge-daemon] SQLite fetch error: %v", err)
			time.Sleep(50 * time.Millisecond)
			continue
		}

		if len(rows) == 0 {
			if inRecoveryDrain {
				internalRecoveryMs = float64(time.Since(recoveryStartTime).Microseconds()) / 1000.0
				inRecoveryDrain = false
				log.Printf("[edge-daemon][%s] *** INTERNAL RECOVERY DRAIN COMPLETE in %.2f ms ***", protocol, internalRecoveryMs)
			}
			// Buffer is currently empty; sleep briefly to avoid busy-waiting CPU
			if time.Since(lastMetricsWrite) >= 100*time.Millisecond {
				bCount := float64(maxInt64(1, totalBatchesSynced))
				writeMetricsSnapshot(metricsPath, DaemonMetrics{
					Protocol:            protocol,
					BatchSize:           batchSize,
					Connected:           isConnected.Load(),
					TotalBatchesSynced:  totalBatchesSynced,
					TotalRowsSynced:     totalRowsSynced,
					TotalPayloadBytes:   totalPayloadBytes,
					TotalWireBytes:      totalWireBytes,
					TotalFailedAttempts: totalFailedAttempts,
					AvgSqlReadMs:        sumSqlReadMs / bCount,
					AvgSerializeMs:      sumSerializeMs / bCount,
					AvgNetworkRttMs:     sumNetworkRttMs / bCount,
					AvgSqlUpdateMs:      sumSqlUpdateMs / bCount,
					AvgBatchTotalMs:     sumBatchTotalMs / bCount,
					InternalRecoveryMs:  internalRecoveryMs,
					UpdatedAtUnixMs:     time.Now().UnixMilli(),
				})
				lastMetricsWrite = time.Now()
			}
			time.Sleep(10 * time.Millisecond)
			continue
		}

		batchID := fmt.Sprintf("%s-b%d-%d", protocol, totalBatchesSynced+1, rows[0].ID)
		var (
			pBytes int64
			wBytes int64
			serMs  float64
			netMs  float64
			txErr  error
		)

		switch protocol {
		case "GRPC", "GRPC_PROTO":
			pBytes, wBytes, serMs, netMs, txErr = grpcTx.SendBatch(ctx, batchID, rows)
		case "MQTT_PROTO":
			pBytes, wBytes, serMs, netMs, txErr = mqttTx.SendBatchProto(ctx, batchID, rows)
		case "REST", "REST_JSON":
			pBytes, wBytes, serMs, netMs, txErr = restTx.SendBatchJSON(ctx, batchID, rows)
		case "REST_PROTO":
			pBytes, wBytes, serMs, netMs, txErr = restTx.SendBatchProto(ctx, batchID, rows)
		case "MQTT", "MQTT_JSON":
			fallthrough
		default:
			pBytes, wBytes, serMs, netMs, txErr = mqttTx.SendBatchJSON(ctx, batchID, rows)
		}

		if txErr != nil {
			isConnected.Store(false)
			inOutage = true
			totalFailedAttempts++
			if totalFailedAttempts == 1 || totalFailedAttempts%50 == 0 {
				log.Printf("[edge-daemon][%s] Transmission failed (attempt #%d, keeping %d rows as PENDING): %v",
					protocol, totalFailedAttempts, len(rows), txErr)
			}
			bCount := float64(maxInt64(1, totalBatchesSynced))
			writeMetricsSnapshot(metricsPath, DaemonMetrics{
				Protocol:            protocol,
				BatchSize:           batchSize,
				Connected:           false,
				TotalBatchesSynced:  totalBatchesSynced,
				TotalRowsSynced:     totalRowsSynced,
				TotalPayloadBytes:   totalPayloadBytes,
				TotalWireBytes:      totalWireBytes,
				TotalFailedAttempts: totalFailedAttempts,
				AvgSqlReadMs:        sumSqlReadMs / bCount,
				AvgSerializeMs:      sumSerializeMs / bCount,
				AvgNetworkRttMs:     sumNetworkRttMs / bCount,
				AvgSqlUpdateMs:      sumSqlUpdateMs / bCount,
				AvgBatchTotalMs:     sumBatchTotalMs / bCount,
				InternalRecoveryMs:  internalRecoveryMs,
				UpdatedAtUnixMs:     time.Now().UnixMilli(),
			})
			lastMetricsWrite = time.Now()

			// Fast 50ms retry backoff during network outage for responsive recovery detection
			select {
			case <-ctx.Done():
				break
			case <-time.After(50 * time.Millisecond):
			}
			continue
		}

		if inOutage {
			inOutage = false
			inRecoveryDrain = true
			recoveryStartTime = batchStart
			log.Printf("[edge-daemon][%s] >>> Connection restored! Starting post-outage batch drain <<<", protocol)
		}

		// Transmission confirmed (PUBACK or gRPC ACK received) -> Update SQLite status to 'SYNCED'
		updMs, updErr := markBatchSynced(ctx, db, rows)
		if updErr != nil {
			log.Printf("[edge-daemon][%s] Warning: SQLite status update error: %v", protocol, updErr)
			time.Sleep(20 * time.Millisecond)
			continue
		}

		batchTotalMs := float64(time.Since(batchStart).Microseconds()) / 1000.0
		isConnected.Store(true)
		totalBatchesSynced++
		totalRowsSynced += int64(len(rows))
		totalPayloadBytes += pBytes
		totalWireBytes += wBytes
		sumSqlReadMs += readMs
		sumSerializeMs += serMs
		sumNetworkRttMs += netMs
		sumSqlUpdateMs += updMs
		sumBatchTotalMs += batchTotalMs

		if inRecoveryDrain && len(rows) < batchSize {
			internalRecoveryMs = float64(time.Since(recoveryStartTime).Microseconds()) / 1000.0
			inRecoveryDrain = false
			log.Printf("[edge-daemon][%s] *** INTERNAL RECOVERY DRAIN COMPLETE in %.2f ms (partial batch=%d) ***",
				protocol, internalRecoveryMs, len(rows))
		}

		if time.Since(lastMetricsWrite) >= 100*time.Millisecond || !inRecoveryDrain {
			bCount := float64(totalBatchesSynced)
			writeMetricsSnapshot(metricsPath, DaemonMetrics{
				Protocol:            protocol,
				BatchSize:           batchSize,
				Connected:           true,
				TotalBatchesSynced:  totalBatchesSynced,
				TotalRowsSynced:     totalRowsSynced,
				TotalPayloadBytes:   totalPayloadBytes,
				TotalWireBytes:      totalWireBytes,
				TotalFailedAttempts: totalFailedAttempts,
				AvgSqlReadMs:        sumSqlReadMs / bCount,
				AvgSerializeMs:      sumSerializeMs / bCount,
				AvgNetworkRttMs:     sumNetworkRttMs / bCount,
				AvgSqlUpdateMs:      sumSqlUpdateMs / bCount,
				AvgBatchTotalMs:     sumBatchTotalMs / bCount,
				InternalRecoveryMs:  internalRecoveryMs,
				UpdatedAtUnixMs:     time.Now().UnixMilli(),
			})
			lastMetricsWrite = time.Now()
		}

		if time.Since(lastLog) >= 5*time.Second {
			bCount := float64(totalBatchesSynced)
			log.Printf("[edge-daemon][%s] Synced batches=%d | rows=%d | payload=%.2f MB | avg_batch=%.2f ms (read=%.2f, ser=%.2f, net=%.2f, upd=%.2f)",
				protocol, totalBatchesSynced, totalRowsSynced, float64(totalPayloadBytes)/(1024*1024),
				sumBatchTotalMs/bCount, sumSqlReadMs/bCount, sumSerializeMs/bCount, sumNetworkRttMs/bCount, sumSqlUpdateMs/bCount)
			lastLog = time.Now()
		}
	}

	bCount := float64(maxInt64(1, totalBatchesSynced))
	writeMetricsSnapshot(metricsPath, DaemonMetrics{
		Protocol:            protocol,
		BatchSize:           batchSize,
		Connected:           isConnected.Load(),
		TotalBatchesSynced:  totalBatchesSynced,
		TotalRowsSynced:     totalRowsSynced,
		TotalPayloadBytes:   totalPayloadBytes,
		TotalWireBytes:      totalWireBytes,
		TotalFailedAttempts: totalFailedAttempts,
		AvgSqlReadMs:        sumSqlReadMs / bCount,
		AvgSerializeMs:      sumSerializeMs / bCount,
		AvgNetworkRttMs:     sumNetworkRttMs / bCount,
		AvgSqlUpdateMs:      sumSqlUpdateMs / bCount,
		AvgBatchTotalMs:     sumBatchTotalMs / bCount,
		InternalRecoveryMs:  internalRecoveryMs,
		UpdatedAtUnixMs:     time.Now().UnixMilli(),
	})
	log.Printf("[edge-daemon][%s] Shutdown complete. Total synced batches=%d, rows=%d", protocol, totalBatchesSynced, totalRowsSynced)
}

func maxInt64(a, b int64) int64 {
	if a > b {
		return a
	}
	return b
}
