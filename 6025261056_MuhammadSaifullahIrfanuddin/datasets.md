# Datasets

This research does **not** rely on an external image or tabular dataset. Instead, DecoupledChess is a generative coverless chessboard steganography method evaluated using **synthetic plaintext payloads** of five standardized lengths (yielding 42 to 1,020 Huffman-compressed bits) across six key ranks ($K \in \{2,\dots,7\}$), three embedding capacities (24-bit, 32-bit, and 40-bit per board), and 30 randomized trials per configuration (8,100 total runs).

- **Payload Definitions & Generators:** Embedded directly inside `src/experiments/benchmark_baseline.py`, `benchmark_sudoku_csp.py`, and `benchmark_decoupledchess.py`.
- **Recorded Benchmark Logs (CSV):** Provided in `results/benchmark_baseline.csv`, `results/benchmark_sudoku_csp.csv`, and `results/benchmark_decoupledchess.csv`.
