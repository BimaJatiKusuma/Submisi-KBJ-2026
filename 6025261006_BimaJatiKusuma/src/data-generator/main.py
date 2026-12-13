import csv
import json
import os
import random
import signal
import sqlite3
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone

DB_PATH = os.getenv("DB_PATH", "/data/edge_buffer.db")
DATASET_DIR = os.getenv("DATASET_DIR", "/dataset/train")
ANNOTATION_SUBPATH = os.getenv("ANNOTATION_SUBPATH", "gt/gt.txt")
TARGET_FPS = float(os.getenv("TARGET_FPS", "25"))
MAX_FRAMES = int(os.getenv("MAX_FRAMES", "0"))  # 0 = infinite loop until container stopped
SEQUENCE_ORDER = os.getenv("SEQUENCE_ORDER", "default").strip().lower()
RANDOM_SEED = int(os.getenv("RANDOM_SEED", os.getenv("TRIAL_SEED", "42")))

running = True


def handle_sigterm(signum, frame):
    global running
    print(f"[data-generator] Received signal {signum}, shutting down gracefully...", flush=True)
    running = False


signal.signal(signal.SIGTERM, handle_sigterm)
signal.signal(signal.SIGINT, handle_sigterm)


def init_db(db_path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS telemetry_buffer (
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
        );
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_telemetry_status ON telemetry_buffer(status, id);"
    )
    return conn


def load_sequence_frames(seq_dir: str, annotation_subpath: str):
    """
    Loads a MOT20 annotation file and groups all detected objects by frame_id
    in deterministic ascending order of (frame_id, track_id).
    Returns a list of (frame_id, list_of_tuples) for single-stream frame-sync injection.
    """
    file_path = os.path.join(seq_dir, annotation_subpath)
    if not os.path.exists(file_path):
        alt_path = os.path.join(seq_dir, "det/det.txt")
        if os.path.exists(alt_path):
            file_path = alt_path
        else:
            return []

    frames_dict = defaultdict(list)
    with open(file_path, mode="r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) < 7:
                continue
            frame_id = int(float(row[0].strip()))
            track_id = int(float(row[1].strip()))
            bbox_x = float(row[2].strip())
            bbox_y = float(row[3].strip())
            bbox_w = float(row[4].strip())
            bbox_h = float(row[5].strip())
            confidence = float(row[6].strip())
            frames_dict[frame_id].append(
                (frame_id, track_id, bbox_x, bbox_y, bbox_w, bbox_h, confidence)
            )

    sorted_frames = []
    for fid in sorted(frames_dict.keys()):
        # Sort by track_id for 100% deterministic ordering
        records = sorted(frames_dict[fid], key=lambda r: (r[1], r[2], r[3]))
        sorted_frames.append((fid, records))
    return sorted_frames


def discover_sequences(
    dataset_dir: str,
    annotation_subpath: str,
    sequence_order: str = "default",
    random_seed: int = 42,
):
    if not os.path.exists(dataset_dir):
        raise FileNotFoundError(f"Dataset directory not found: {dataset_dir}")

    seq_names = sorted(
        [
            d
            for d in os.listdir(dataset_dir)
            if os.path.isdir(os.path.join(dataset_dir, d)) and d.startswith("MOT20-")
        ]
    )
    if not seq_names:
        raise RuntimeError(f"No MOT20-* directories found in {dataset_dir}")

    order_mode = sequence_order.strip().lower()
    if order_mode == "default":
        # Default ascending: MOT20-01 -> MOT20-02 -> MOT20-03 -> MOT20-05
        pass
    elif order_mode == "reverse":
        # Worst-case heavy load first: MOT20-05 -> MOT20-03 -> MOT20-02 -> MOT20-01
        seq_names = list(reversed(seq_names))
    elif order_mode == "random":
        # Deterministic per-trial shuffle using explicit seed for reproducibility
        rng = random.Random(random_seed)
        rng.shuffle(seq_names)
    else:
        raise ValueError(
            f"Unsupported SEQUENCE_ORDER='{sequence_order}'. Valid choices: 'default', 'reverse', 'random'."
        )

    print(
        f"[data-generator] SEQUENCE_ORDER={order_mode} | RANDOM_SEED={random_seed} | "
        f"Active sequence schedule: {' -> '.join(seq_names)}",
        flush=True,
    )

    sequences = []
    for seq_name in seq_names:
        seq_path = os.path.join(dataset_dir, seq_name)
        frames = load_sequence_frames(seq_path, annotation_subpath)
        if frames:
            total_objs = sum(len(recs) for _, recs in frames)
            print(
                f"[data-generator] Loaded sequence {seq_name}: {len(frames)} frames, {total_objs} objects",
                flush=True,
            )
            sequences.append((seq_name, frames))
    if not sequences:
        raise RuntimeError(f"No valid MOT20 sequences found in {dataset_dir}")
    return sequences


def main():
    print(
        f"[data-generator] Starting Single-Stream Frame-Sync Generator | DB={DB_PATH} | "
        f"TARGET_FPS={TARGET_FPS} | SEQUENCE_ORDER={SEQUENCE_ORDER} | RANDOM_SEED={RANDOM_SEED}",
        flush=True,
    )
    conn = init_db(DB_PATH)
    sequences = discover_sequences(
        DATASET_DIR,
        ANNOTATION_SUBPATH,
        sequence_order=SEQUENCE_ORDER,
        random_seed=RANDOM_SEED,
    )
    active_order_names = [seq_name for seq_name, _ in sequences]

    meta_path = os.path.join(os.path.dirname(DB_PATH), "generator_meta.json")
    with open(meta_path, "w", encoding="utf-8") as mf:
        json.dump(
            {
                "sequence_order_mode": SEQUENCE_ORDER,
                "random_seed": RANDOM_SEED,
                "active_sequence_schedule": active_order_names,
                "target_fps": TARGET_FPS,
                "max_frames": MAX_FRAMES,
            },
            mf,
            indent=2,
        )

    ready_path = os.path.join(os.path.dirname(DB_PATH), "generator_ready")
    with open(ready_path, "w", encoding="utf-8") as rf:
        rf.write("ready\n")
    print("[data-generator] All sequences loaded in memory. Ready signal written.", flush=True)

    frame_interval = 1.0 / TARGET_FPS
    total_frames_injected = 0
    total_rows_injected = 0
    loop_count = 0

    start_monotonic = time.monotonic()
    next_frame_deadline = start_monotonic
    last_log_time = start_monotonic

    insert_sql = """
        INSERT INTO telemetry_buffer
        (frame_id, track_id, bbox_x, bbox_y, bbox_w, bbox_h, confidence, timestamp, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDING')
    """

    while running:
        loop_count += 1
        for seq_name, frames in sequences:
            if not running:
                break
            print(
                f"[data-generator] Streaming sequence {seq_name} (loop #{loop_count})...",
                flush=True,
            )
            for frame_id, records in frames:
                if not running:
                    break
                if MAX_FRAMES > 0 and total_frames_injected >= MAX_FRAMES:
                    print(
                        f"[data-generator] Reached MAX_FRAMES={MAX_FRAMES} ({total_rows_injected} rows). Holding container alive.",
                        flush=True,
                    )
                    while running:
                        time.sleep(1.0)
                    break

                now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                batch_rows = [
                    (r[0], r[1], r[2], r[3], r[4], r[5], r[6], now_iso)
                    for r in records
                ]

                # Write all detected objects in the same frame_id within a single SQLite transaction
                retries = 0
                while running:
                    try:
                        conn.execute("BEGIN IMMEDIATE TRANSACTION;")
                        conn.executemany(insert_sql, batch_rows)
                        conn.execute("COMMIT;")
                        break
                    except sqlite3.OperationalError as e:
                        try:
                            conn.execute("ROLLBACK;")
                        except Exception:
                            pass
                        retries += 1
                        if retries > 10:
                            print(f"[data-generator] SQLite error after retries: {e}", flush=True)
                            break
                        time.sleep(0.005 * retries)

                total_frames_injected += 1
                total_rows_injected += len(batch_rows)

                # Deterministic frame pacing using monotonic clock
                next_frame_deadline += frame_interval
                now_mono = time.monotonic()
                sleep_dur = next_frame_deadline - now_mono
                if sleep_dur > 0:
                    time.sleep(sleep_dur)
                elif sleep_dur < -2.0:
                    # Guard against extreme lag without losing deterministic rate
                    pass

                if now_mono - last_log_time >= 10.0:
                    elapsed = now_mono - start_monotonic
                    actual_fps = total_frames_injected / elapsed if elapsed > 0 else 0.0
                    print(
                        f"[data-generator] Progress: {total_frames_injected} frames | "
                        f"{total_rows_injected} rows | Actual FPS: {actual_fps:.2f} | Seq: {seq_name} (frame {frame_id})",
                        flush=True,
                    )
                    last_log_time = now_mono

    conn.close()
    print(
        f"[data-generator] Stopped cleanly. Total frames={total_frames_injected}, Total rows={total_rows_injected}",
        flush=True,
    )


if __name__ == "__main__":
    main()
