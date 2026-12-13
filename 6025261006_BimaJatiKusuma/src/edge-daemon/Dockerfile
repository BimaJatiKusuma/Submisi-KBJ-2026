FROM golang:1.23-bookworm AS builder

RUN apt-get update && apt-get install -y --no-install-recommends protobuf-compiler && rm -rf /var/lib/apt/lists/*
RUN go install google.golang.org/protobuf/cmd/protoc-gen-go@v1.34.2 && \
    go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@v1.5.1

WORKDIR /src
COPY proto/telemetry.proto /src/proto/telemetry.proto
COPY edge-daemon/go.mod /src/go.mod

RUN mkdir -p /src/pb && \
    protoc -I=/src/proto \
      --go_out=/src/pb --go_opt=paths=source_relative \
      --go-grpc_out=/src/pb --go-grpc_opt=paths=source_relative \
      /src/proto/telemetry.proto && \
    go mod download

COPY edge-daemon/main.go /src/main.go
RUN --mount=type=cache,target=/go/pkg/mod \
    --mount=type=cache,target=/root/.cache/go-build \
    go mod tidy && CGO_ENABLED=0 GOOS=linux go build -ldflags="-s -w" -o /out/edge-daemon .

FROM debian:bookworm-slim
WORKDIR /app
COPY --from=builder /out/edge-daemon /app/edge-daemon
CMD ["/app/edge-daemon"]
