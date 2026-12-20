# DecoupledChess: Eliminating Deadlocks for Valid Multi-Capacity Image Steganography

- **Full Name:** Muhammad Saifullah Irfanuddin
- **NRP:** 6025261056
- **Institution:** Department of Informatics, Institut Teknologi Sepuluh Nopember (ITS), Surabaya, Indonesia
- **Course:** Komputasi Berbasis Jaringan (KBJ) — Master's Program (S2)

## Abstract
Generative board-game steganography encodes secret payloads into synthesized chessboard configurations rather than modifying pixels of an existing photograph. Prior schemes such as ChessEnigma embed up to 40 bits per board using pawn coordinates with column and row piece-count parities, but under strict static chess rules, random-game initialization and heuristic piece relocation leave a king in check or exceed standard piece quotas. Furthermore, coupling both parity vectors to the same set of pieces creates an unresolvable deadlock whenever aggregate column and row parities disagree. We propose DecoupledChess, a color-decoupled two-dimensional constraint satisfaction solver engineered to guarantee static chess-rule validity and maximize deadlock-free embedding success across 24-bit, 32-bit, and 40-bit capacities. Constructing each board from an empty grid, white pieces govern 8-bit column parity while black pieces independently govern 8-bit row parity, eliminating the 40-bit deadlock while enforcing king safety and per-color piece quotas. Deterministic grid parsing replaces supervised image classification at the receiver, and the RC4-encrypted Huffman tree is carried in pixel least significant bits. Across 8,100 benchmark runs, DecoupledChess raises valid-board yield from 4.81% to 99.89% with 0% rule violations, increases 40-bit validity from 0% to 99.89%, improves mean PSNR from 26.40 dB to 78.27 dB (SD 3.65 dB, SSIM 0.9989), and executes 3.66x faster than the baseline.

## Keywords
`chessboard steganography`, `color-decoupled parity`, `constraint satisfaction`, `coverless steganography`, `deterministic extraction`

## License Scope
See [`LICENSE`](./LICENSE) for full details:
- **Source Code (`src/`):** GNU General Public License v3.0 (`GPL-3.0-or-later`), compatible with `python-chess`.
- **Paper, Figures & Results (`paper/`, `results/`, `README.md`, `datasets.md`):** Creative Commons Attribution 4.0 International (`CC BY 4.0`).

## Directory Structure
```text
6025261056_MuhammadSaifullahIrfanuddin/
├── README.md
├── LICENSE
├── datasets.md
├── paper/
│   ├── DecoupledChess.pdf
│   ├── main.tex
│   ├── references.bib
│   ├── IEEEtran.cls
│   ├── IEEEtran.bst
│   └── fig1_overview.png ... fig5_variations.png
├── src/
│   ├── decoupledchess.py          # Desktop GUI & DecoupledChess solver
│   ├── chess_stegano.py           # Baseline ChessEnigma module
│   ├── huffman.py                 # Huffman compression module
│   ├── rc4.py                     # RC4 stream cipher module
│   ├── lsb_multi.py               # Multi-board LSB embedding/extraction
│   ├── lsb_distributed.py         # Distributed LSB helper
│   ├── requirements.txt           # Python package dependencies
│   └── experiments/
│       ├── benchmark_baseline.py      # Baseline [1] benchmark (2,700 runs)
│       ├── benchmark_sudoku_csp.py      # Sudoku-CSP 2D ablation benchmark (2,700 runs)
│       └── benchmark_decoupledchess.py      # DecoupledChess proposed benchmark (2,700 runs)
└── results/
    ├── README.md
    ├── benchmark_baseline.csv
    ├── benchmark_sudoku_csp.csv
    ├── benchmark_decoupledchess.csv
    ├── fig4_benchmark.png
    └── fig5_variations.png
```

## Environment & Reproducibility

### Software & Library Versions
- **Programming Language:** Python 3.10+ (tested on Python 3.10 / 3.11, Windows 11 & Linux)
- **GUI Toolkit:** Tkinter (bundled with standard Python)
- **Key Libraries (see `src/requirements.txt`):**
  - `chess >= 1.10.0` (`python-chess`, FIDE board state & legality validation)
  - `cairosvg >= 2.7.0` (SVG-to-PNG chessboard rendering; requires Cairo system library on Windows/Linux)
  - `opencv-python >= 4.8.0` (pixel-level LSB embedding & PSNR/SSIM computation)
  - `numpy >= 1.24.0`
  - `Pillow >= 10.0.0`
  - `openpyxl >= 3.1.0` (benchmark Excel report export)

### Setup Instructions
```bash
cd 6025261056_MuhammadSaifullahIrfanuddin/src
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux / macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### Running the Desktop Prototype (GUI)
```bash
python decoupledchess.py
```

### Quick Verification Run (~5 Seconds)
To verify the environment and solver pipeline quickly (15 runs for $K=2$, 1 trial per capacity/payload):
```bash
python experiments/benchmark_decoupledchess.py --mode quick --key 2 --trials 1
python experiments/benchmark_sudoku_csp.py --mode quick --key 2 --trials 1
python experiments/benchmark_baseline.py --mode quick --key 2 --trials 1
```

### Reproducing the Full 8,100-Run Benchmark
Run each benchmark script from the `src/` directory (each executes 2,700 runs across $K \in \{2,\dots,7\}$, 24/32/40-bit capacities, 5 payload lengths, and 30 trials):
```bash
python experiments/benchmark_baseline.py        # Baseline [1] (2,700 runs)
python experiments/benchmark_sudoku_csp.py      # Sudoku-CSP 2D Ablation (2,700 runs)
python experiments/benchmark_decoupledchess.py  # DecoupledChess Proposed (2,700 runs)
```
Generated CSV/XLSX reports are saved automatically to `src/experiments/report/` and intermediate board PNGs to `src/experiments/temp_boards/` (ignored by `.gitignore`; pre-computed benchmark CSVs matching the paper are archived in `results/`).
