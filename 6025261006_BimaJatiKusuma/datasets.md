# Datasets Used in This Research

This research drives its deterministic 25 FPS edge-AI telemetry benchmark using real-world pedestrian multi-object tracking annotations from the **MOT20 (Multiple Object Tracking 20)** benchmark dataset.

---

## 1. MOT20 — Multiple Object Tracking Benchmark in Crowded Scenes

| Field | Details |
| :--- | :--- |
| **Dataset Name** | MOT20 (MOTChallenge 2020) — Ground-Truth Annotations (`MOT20Labels`) |
| **Official Portal URL** | https://motchallenge.net/data/MOT20/ |
| **Labels-Only Archive URL** | https://motchallenge.net/data/MOT20Labels.zip |
| **Full Dataset Archive URL** | https://motchallenge.net/data/MOT20.zip |
| **Benchmark Reference Paper** | https://arxiv.org/abs/2003.09003 |
| **License / Terms** | Creative Commons Attribution-NonCommercial-ShareAlike 3.0 License (MOTChallenge academic benchmark terms; see official portal) |

### Citation
> P. Dendorfer, H. Rezatofighi, A. Milan, J. Shi, D. Cremers, I. Reid, S. Roth, K. Schindler, and L. Leal-Taixé, "MOT20: A benchmark for multi object tracking in crowded scenes," *arXiv preprint arXiv:2003.09003*, Mar. 2020.

---

## 2. Subset and Schema Used in Experiments

Only the text-based ground-truth annotation files (`gt/gt.txt`) from the four training sequences are loaded into RAM by `src/data-generator/main.py` and replayed frame-synchronously at **25.0 FPS** (`40 ms/frame`) into SQLite WAL. Raw video frames (`img1/*.jpg`) are **not** required to reproduce the telemetry benchmark.

| Sequence | Resolution | Frame Rate | Total Frames | Detection Rows (`gt/gt.txt`) |
| :--- | :---: | :---: | :---: | :---: |
| `MOT20-01` | 1920 × 1080 | 25 FPS | 429 | 26,647 |
| `MOT20-02` | 1920 × 1080 | 25 FPS | 2,782 | 202,215 |
| `MOT20-03` | 1173 × 880 | 25 FPS | 2,405 | 356,728 |
| `MOT20-05` | 1654 × 1080 | 25 FPS | 3,315 | 751,330 |
| **Total** | — | **25 FPS** | **8,931** | **1,336,920** |

Each CSV row in `gt/gt.txt` is parsed into `(frame_id, track_id, bbox_x, bbox_y, bbox_w, bbox_h, confidence)` and appended to `/data/edge_buffer.db` (`telemetry_buffer`) with `status = 'PENDING'`. Sequence orderings evaluated across experiments:
- `default`: `MOT20-01 -> MOT20-02 -> MOT20-03 -> MOT20-05`
- `reverse`: `MOT20-05 -> MOT20-03 -> MOT20-02 -> MOT20-01` (opens at up to 246 targets/frame)
- `random`: Deterministic seeded permutation (`seed = 42, 43, 44`)

---

## 3. Setup Instructions for Replication

Download `MOT20Labels.zip` (recommended, ~19 MB compressed / ~76 MB extracted; does not include the ~5 GB raw video frames) and extract it inside `src/`:

```bash
cd src
curl -LO https://motchallenge.net/data/MOT20Labels.zip
unzip MOT20Labels.zip -d .
```

Verify the resulting directory layout expected by `src/docker-compose.yml` (`./MOT20Labels:/dataset:ro`):

```text
src/MOT20Labels/
└── train/
    ├── MOT20-01/gt/gt.txt
    ├── MOT20-02/gt/gt.txt
    ├── MOT20-03/gt/gt.txt
    └── MOT20-05/gt/gt.txt
```
