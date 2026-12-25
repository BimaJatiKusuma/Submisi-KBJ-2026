# Benchmark Results (8,100 Runs)

This directory contains the final raw benchmark outputs (2,700 runs per method across $K \in \{2,\dots,7\}$, capacities 24/32/40-bit, 5 payload sizes from 42 to 1,020 Huffman bits, and 30 trials per setting) and summary visualizations reported in the paper.

## Files
- `benchmark_baseline.csv` — 2,700 runs for **Baseline [1]** (ChessEnigma heuristic coupled parity).
- `benchmark_sudoku_csp.csv` — 2,700 runs for **Sudoku-CSP 2D** (empty-grid 2D CSP ablation with coupled parity).
- `benchmark_decoupledchess.csv` — 2,700 runs for **DecoupledChess (Proposed)** (empty-grid 2D CSP with color-decoupled white column / black row parity).
- `fig4_benchmark.png` — Valid-board rate by capacity and mean PSNR vs. embedding time comparison.
- `fig5_variations.png` — Four distinct valid 40-bit board variations encoding identical payload bits.

## Overall Summary (Mean ± SD, n = 2,700 per Method)

| Method | Valid (%) | Invalid (%) | Fail (%) | PSNR (dB) | SSIM | Embed Time (s) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline [1] | 4.81 | 28.78 | 66.41 | 26.40 ± 37.16 | 0.3359 ± 0.4724 | 2.909 ± 2.187 |
| Sudoku-CSP 2D (Ablation) | 66.67 | 0.00 | 33.33 | 52.49 ± 37.19 | 0.6667 ± 0.4715 | **0.498 ± 0.581** |
| **DecoupledChess (Proposed)** | **99.89** | **0.00** | **0.11** | **78.27 ± 3.65** | **0.9989 ± 0.0333** | 0.795 ± 0.688 |
