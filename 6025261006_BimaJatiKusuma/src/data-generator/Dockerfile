FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    DB_PATH=/data/edge_buffer.db \
    DATASET_DIR=/dataset/train \
    ANNOTATION_SUBPATH=gt/gt.txt \
    TARGET_FPS=25 \
    SEQUENCE_ORDER=default \
    RANDOM_SEED=42

COPY main.py /app/main.py

CMD ["python3", "/app/main.py"]
