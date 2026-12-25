#!/usr/bin/env python3
"""
=============================================================================
BENCHMARK V3.3: METODE 3 - COLOR-DECOUPLED 2D CSP (NATURAL & BALANCED)
=============================================================================
Lokasi Simpan File Ini:
  ChessEnigma-main/experiments/script/benchmark_v3.3.py

Fitur Baru di v3.3:
  1. Auto-Increment Output Versioning: Jika hasil_benchmark_v3.3.* sudah ada,
     digit terakhir otomatis bertambah (v3.4, v3.5, dst.) untuk CSV, XLSX, & LOG.
  2. Natural & Balanced Board Selection:
     - Preferensi Raja di baris belakang (rank 1 Putih, rank 8 Hitam).
     - Batas komposisi bidak FIDE yang wajar (maks 2N, 2B, 2R, 1Q per warna).
     - Penyeimbang warna netral-paritas (menambah 2 Putih sekolom / 2 Hitam
       sebaris agar selisih jumlah bidak Putih vs Hitam tetap seimbang).
     - Best-of-N candidate selection berdasarkan skor naturalness.
  3. Default Mode: FULL (300 Total Runs: 100 runs per kapasitas bit).
=============================================================================
"""

import os
import re
import sys
import time
import math
import pickle
import random
import argparse
import importlib
import numpy as np
import cv2

if sys.platform == "win32":
    for p in [r"C:\Program Files\GTK3-Runtime Win64\bin", r"C:\msys64\mingw64\bin"]:
        if os.path.exists(p):
            try:
                os.add_dll_directory(p)
            except Exception:
                pass

# =============================================================================
# KONFIGURASI PATH OTOMATIS & AUTO-INCREMENT VERSI OUTPUT
# =============================================================================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

if os.path.basename(SCRIPT_DIR).lower() in ("script", "scripts"):
    EXPERIMENTS_DIR = os.path.dirname(SCRIPT_DIR)
    REPO_ROOT = os.path.dirname(EXPERIMENTS_DIR)
elif os.path.basename(SCRIPT_DIR).lower() in ("experiments", "eksperimen"):
    EXPERIMENTS_DIR = SCRIPT_DIR
    REPO_ROOT = os.path.dirname(EXPERIMENTS_DIR)
elif os.path.isdir(os.path.join(SCRIPT_DIR, "experiments")):
    REPO_ROOT = SCRIPT_DIR
    EXPERIMENTS_DIR = os.path.join(SCRIPT_DIR, "experiments")
elif os.path.isdir(os.path.join(SCRIPT_DIR, "eksperimen")):
    REPO_ROOT = SCRIPT_DIR
    EXPERIMENTS_DIR = os.path.join(SCRIPT_DIR, "eksperimen")
else:
    REPO_ROOT = SCRIPT_DIR
    EXPERIMENTS_DIR = SCRIPT_DIR

REPORTS_DIR = os.path.join(EXPERIMENTS_DIR, "report")
os.makedirs(REPORTS_DIR, exist_ok=True)


def get_next_version_tag(reports_dir, major_ver=3, min_minor=3):
    """Mencari versi v3.X berikutnya agar file CSV, XLSX, dan LOG tidak tertimpa."""
    minor = min_minor
    existing_minors = []
    pattern = re.compile(rf"^(?:hasil_benchmark|log_hasil_benchmark)_v{major_ver}\.(\d+)\.(?:csv|xlsx|txt)$", re.IGNORECASE)
    if os.path.isdir(reports_dir):
        for fname in os.listdir(reports_dir):
            m = pattern.match(fname)
            if m:
                existing_minors.append(int(m.group(1)))
    if existing_minors:
        minor = max(min_minor, max(existing_minors) + 1)
    while any(
        os.path.exists(os.path.join(reports_dir, f))
        for f in (
            f"hasil_benchmark_v{major_ver}.{minor}.csv",
            f"hasil_benchmark_v{major_ver}.{minor}.xlsx",
            f"log_hasil_benchmark_v{major_ver}.{minor}.txt",
        )
    ):
        minor += 1
    return f"v{major_ver}.{minor}"


VERSION_TAG = get_next_version_tag(REPORTS_DIR, major_ver=3, min_minor=3)
TEMP_BOARDS_DIR = os.path.join(EXPERIMENTS_DIR, "temp_boards", VERSION_TAG)
os.makedirs(TEMP_BOARDS_DIR, exist_ok=True)


class TeeLogger:
    """Menyimpan seluruh output terminal secara real-time ke file log .txt."""
    def __init__(self, log_path):
        self.terminal = sys.stdout
        self.log = open(log_path, "w", encoding="utf-8")

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)
        self.log.flush()

    def flush(self):
        self.terminal.flush()
        self.log.flush()

    def close(self):
        self.log.close()


if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import chess
import chess.svg
from huffman import compress, decompress
from rc4 import generate_random_key, rc4_encrypt, rc4_decrypt
from lsb_multi import LSBSteg

try:
    from cairosvg import svg2png
    HAS_CAIRO = True
except Exception:
    HAS_CAIRO = False

HAS_OPENPYXL = False
try:
    openpyxl = importlib.import_module("openpyxl")
    styles_mod = importlib.import_module("openpyxl.styles")
    utils_mod = importlib.import_module("openpyxl.utils")
    Font = getattr(styles_mod, "Font")
    PatternFill = getattr(styles_mod, "PatternFill")
    Alignment = getattr(styles_mod, "Alignment")
    get_column_letter = getattr(utils_mod, "get_column_letter")
    HAS_OPENPYXL = True
except Exception:
    HAS_OPENPYXL = False

ORIGINAL_MAPPING = {1: 'R', 2: 'N', 3: 'B', 4: 'Q', 5: 'K', 6: 'B', 7: 'N', 8: 'R'}


def render_board_png(fen, out_path):
    board = chess.Board(fen)
    if HAS_CAIRO:
        svg = chess.svg.board(board=board, coordinates=False, size=400)
        svg2png(bytestring=svg, write_to=out_path)
    else:
        img = np.zeros((400, 400, 3), dtype=np.uint8)
        for r in range(8):
            for c in range(8):
                color = (240, 217, 181) if (r + c) % 2 == 0 else (181, 136, 99)
                img[r*50:(r+1)*50, c*50:(c+1)*50] = color[::-1]
                p = board.piece_at(chess.square(c, 7 - r))
                if p:
                    txt_col = (255, 255, 255) if p.color == chess.WHITE else (20, 20, 20)
                    cv2.putText(img, p.symbol(), (c*50+14, r*50+34), cv2.FONT_HERSHEY_SIMPLEX, 0.9, txt_col, 2)
        cv2.imwrite(out_path, img)


def analyze_character_composition(text):
    upper = sum(1 for c in text if c.isupper())
    lower = sum(1 for c in text if c.islower())
    digit = sum(1 for c in text if c.isdigit())
    space = sum(1 for c in text if c.isspace())
    punct = len(text) - (upper + lower + digit + space)
    unique_chars = len(set(text))
    parts = []
    if lower > 0: parts.append(f"Huruf kecil ({lower})")
    if upper > 0: parts.append(f"Huruf besar ({upper})")
    if digit > 0: parts.append(f"Angka ({digit})")
    if space > 0: parts.append(f"Spasi ({space})")
    if punct > 0: parts.append(f"Simbol ({punct})")
    return f"{', '.join(parts)} | Unik: {unique_chars}"


def calculate_psnr(img1, img2):
    mse = np.mean((img1.astype(np.float64) - img2.astype(np.float64)) ** 2)
    if mse == 0:
        return 100.0
    return 20 * math.log10(255.0 / math.sqrt(mse))


def calculate_ssim(img1, img2):
    g1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY).astype(np.float64)
    g2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY).astype(np.float64)
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu1, mu2 = cv2.GaussianBlur(g1, (11, 11), 1.5), cv2.GaussianBlur(g2, (11, 11), 1.5)
    mu1_sq, mu2_sq, mu1_mu2 = mu1 * mu1, mu2 * mu2, mu1 * mu2
    sigma1_sq = cv2.GaussianBlur(g1 * g1, (11, 11), 1.5) - mu1_sq
    sigma2_sq = cv2.GaussianBlur(g2 * g2, (11, 11), 1.5) - mu2_sq
    sigma12 = cv2.GaussianBlur(g1 * g2, (11, 11), 1.5) - mu1_mu2
    ssim_map = ((2 * mu1_mu2 + C1) * (2 * sigma12 + C2)) / ((mu1_sq + mu2_sq + C1) * (sigma1_sq + sigma2_sq + C2))
    return float(np.mean(ssim_map))


# ============================================================================
# [TAHAP 1] VALIDASI LEGALITAS CATUR FIDE (Subbab 3.4)
# Memastikan setiap kandidat papan memenuhi seluruh aturan resmi FIDE
# ============================================================================
def validate_fide(board):
    # 1. Pastikan tepat ada 1 Raja Putih dan 1 Raja Hitam di papan
    wk_sq, bk_sq = board.king(chess.WHITE), board.king(chess.BLACK)
    if wk_sq is None or bk_sq is None:
        return False, "Missing King"
    if len(board.pieces(chess.KING, chess.WHITE)) != 1 or len(board.pieces(chess.KING, chess.BLACK)) != 1:
        return False, "Invalid King Count"
    # 2. Jarak Chebyshev antar Raja harus > 1 (kedua Raja tidak boleh bersebelahan)
    if max(abs(chess.square_file(wk_sq) - chess.square_file(bk_sq)),
           abs(chess.square_rank(wk_sq) - chess.square_rank(bk_sq))) <= 1:
        return False, "Adjacent Kings"
    # 3. Tidak boleh ada Pion di baris 1 (rank 0) maupun baris 8 (rank 7)
    for sq in chess.SQUARES:
        p = board.piece_at(sq)
        if p and p.piece_type == chess.PAWN and chess.square_rank(sq) in (0, 7):
            return False, "Illegal Pawn Rank"
    # 4. Batas jumlah bidak alami tanpa promosi (Q<=1, R<=2, B<=2 beda warna petak, N<=2, P<=8)
    for color in (chess.WHITE, chess.BLACK):
        if len(board.pieces(chess.QUEEN, color)) > 1:
            return False, "Promoted Piece (Queen > 1)"
        if len(board.pieces(chess.ROOK, color)) > 2:
            return False, "Promoted Piece (Rook > 2)"
        bishops = list(board.pieces(chess.BISHOP, color))
        if len(bishops) > 2:
            return False, "Promoted Piece (Bishop > 2)"
        if len(bishops) == 2:
            if ((chess.square_file(bishops[0]) + chess.square_rank(bishops[0])) % 2) == ((chess.square_file(bishops[1]) + chess.square_rank(bishops[1])) % 2):
                return False, "Promoted Piece (Same-Color Bishops)"
        if len(board.pieces(chess.KNIGHT, color)) > 2:
            return False, "Promoted Piece (Knight > 2)"
        if len(board.pieces(chess.PAWN, color)) > 8:
            return False, "Invalid Pawn Count (> 8)"
    # 5. Raja yang sedang giliran jalan maupun Raja lawan tidak boleh dalam posisi skak
    if board.is_check():
        return False, "King In Check"
    b_opp = board.copy()
    b_opp.turn = not board.turn
    if b_opp.is_check():
        return False, "Opponent King In Check"
    return True, "Valid"


def naturalness_score(board):
    """Menilai seberapa alami dan seimbang susunan papan catur tanpa bidak promosi."""
    pieces = board.piece_map()
    white = [p for p in pieces.values() if p.color == chess.WHITE]
    black = [p for p in pieces.values() if p.color == chess.BLACK]
    w_cnt, b_cnt = len(white), len(black)
    total = w_cnt + b_cnt

    score = 0.0
    score -= abs(w_cnt - b_cnt) * 6.0
    if total > 24:
        score -= (total - 24) * 2.5
    elif total < 10:
        score -= (10 - total) * 2.0

    wk_sq = board.king(chess.WHITE)
    bk_sq = board.king(chess.BLACK)
    if wk_sq is not None:
        wr = chess.square_rank(wk_sq)
        score += 12.0 if wr == 0 else (4.0 if wr == 1 else -8.0)
    if bk_sq is not None:
        br = chess.square_rank(bk_sq)
        score += 12.0 if br == 7 else (4.0 if br == 6 else -8.0)

    for sq, p in pieces.items():
        if p.piece_type in (chess.PAWN, chess.KING):
            continue
        rk = chess.square_rank(sq)
        if p.color == chess.WHITE:
            if rk <= 2: score += 4.0
            elif rk == 3: score += 2.0
            elif rk >= 6: score -= 6.0
        else:
            if rk >= 5: score += 4.0
            elif rk == 4: score += 2.0
            elif rk <= 1: score -= 6.0

    return score


def generate_random_pawn_mapping():
    pm = list(range(1, 9))
    random.shuffle(pm)
    return "".join(map(str, pm))


def build_pos_mapping(pm_str):
    order = ["000", "001", "010", "011", "100", "101", "110", "111"]
    return {int(num): order[i] for i, num in enumerate(pm_str)}


def _rank_ordered_squares(squares, preferred_ranks):
    """Mengacak petak namun memprioritaskan baris yang alami terlebih dahulu."""
    buckets = {r: [] for r in preferred_ranks}
    others = []
    for sq in squares:
        rk = chess.square_rank(sq)
        if rk in buckets:
            buckets[rk].append(sq)
        else:
            others.append(sq)
    ordered = []
    for r in preferred_ranks:
        random.shuffle(buckets[r])
        ordered.extend(buckets[r])
    random.shuffle(others)
    ordered.extend(others)
    return ordered


def place_24bit_pawns_and_kings(bits_24, key, pos_mapping):
    board = chess.Board(None)
    chunks = [bits_24[i:i + 3] for i in range(0, 24, 3)]
    forbidden_cols_for_king = set()
    # Pindai 8 kolom (c=0..7) untuk membaca posisi pion (24-bit) & jumlah bidak Putih (32-bit)
    for col in range(8):
        blk = chunks[col]
        p_pos, og_state = 1, "dontcare"
        if blk == pos_mapping[8]:
            p_pos, og_state = key, "yes"
        else:
            for pos, code in pos_mapping.items():
                if code == blk:
                    p_pos = pos
                    if p_pos == key:
                        og_state = "no"
                    break
        # Rank 7 memakai Pion Hitam ('p') dan rank 2..6 memakai Pion Putih ('P')
        if p_pos == 7:
            board.set_piece_at(chess.square(col, 6), chess.Piece(chess.PAWN, chess.BLACK))
        elif p_pos != 1:
            board.set_piece_at(chess.square(col, p_pos - 1), chess.Piece(chess.PAWN, chess.WHITE))

        orig_sym = ORIGINAL_MAPPING[col + 1]
        if og_state == "yes":
            empty_rows = [r for r in range(8) if board.piece_at(chess.square(col, r)) is None]
            pref = [0, 1, 2, 3] if orig_sym != 'K' else [0, 1]
            ordered_r = sorted(empty_rows, key=lambda r: (pref.index(r) if r in pref else 99, random.random()))
            board.set_piece_at(chess.square(col, ordered_r[0]), chess.Piece.from_symbol(orig_sym))
        elif og_state == "no" and orig_sym == 'K':
            forbidden_cols_for_king.add(col)

    if board.king(chess.WHITE) is None:
        wk_cands = [chess.square(c, r) for c in range(8) if c not in forbidden_cols_for_king for r in range(8) if board.piece_at(chess.square(c, r)) is None]
        if not wk_cands:
            return None
        wk_ordered = _rank_ordered_squares(wk_cands, [0, 1, 2])
        board.set_piece_at(wk_ordered[0], chess.Piece(chess.KING, chess.WHITE))

    wk_sq = board.king(chess.WHITE)
    bk_cands = [
        sq for sq in chess.SQUARES
        if board.piece_at(sq) is None
        and max(abs(chess.square_file(sq) - chess.square_file(wk_sq)),
                abs(chess.square_rank(sq) - chess.square_rank(wk_sq))) > 1
    ]
    bk_ordered = _rank_ordered_squares(bk_cands, [7, 6, 5])
    for bk_sq in bk_ordered[:20]:
        board.set_piece_at(bk_sq, chess.Piece(chess.KING, chess.BLACK))
        if validate_fide(board)[0]:
            return board
        board.remove_piece_at(bk_sq)
    return None


def _get_natural_piece_pool(board, color, sq=None):
    """Memilih jenis bidak secara ketat tanpa promosi (maks Q<=1, R<=2, B<=2 beda warna petak, N<=2)."""
    pool = []
    if len(board.pieces(chess.KNIGHT, color)) < 2:
        pool.append(chess.KNIGHT)
    if len(board.pieces(chess.BISHOP, color)) < 2:
        bishops = list(board.pieces(chess.BISHOP, color))
        if len(bishops) == 0 or sq is None:
            pool.append(chess.BISHOP)
        else:
            c0 = (chess.square_file(bishops[0]) + chess.square_rank(bishops[0])) % 2
            c_sq = (chess.square_file(sq) + chess.square_rank(sq)) % 2
            if c0 != c_sq:
                pool.append(chess.BISHOP)
    if len(board.pieces(chess.ROOK, color)) < 2:
        pool.append(chess.ROOK)
    if len(board.pieces(chess.QUEEN, color)) < 1:
        pool.append(chess.QUEEN)
    random.shuffle(pool)
    return pool


# ============================================================================
# [TAHAP 2] PENYISIPAN FILLER AMAN / SAFETY GUARD (Subbab 3.4)
# Menambah bidak pengisi untuk membalik paritas tanpa merusak bit 24-bit
# ============================================================================
def find_safe_filler(board, sq, color, col_idx):
    piece_types = _get_natural_piece_pool(board, color, sq)
    orig_sym = ORIGINAL_MAPPING[col_idx + 1]
    for pt in piece_types:
        piece = chess.Piece(pt, color)
        # Cegah filler Putih menyamai ORIGINAL_MAPPING[col+1] agar flag has_og tidak berubah
        if color == chess.WHITE and piece.symbol() == orig_sym:
            continue
        # Uji pasang bidak -> jika lolos validate_fide, pertahankan; jika tidak, lepas kembali
        board.set_piece_at(sq, piece)
        if validate_fide(board)[0]:
            return True
        board.remove_piece_at(sq)
    return False


def balance_color_decoupled_board(board, capacity):
    """
    Menyeimbangkan jumlah bidak Putih vs Hitam dengan menambahkan pasangan
    bidak netral-paritas (2 Putih sekolom atau 2 Hitam sebaris).
    """
    for _ in range(4):
        w_cnt = sum(1 for p in board.piece_map().values() if p.color == chess.WHITE)
        b_cnt = sum(1 for p in board.piece_map().values() if p.color == chess.BLACK)
        if abs(w_cnt - b_cnt) <= 2:
            break

        if w_cnt > b_cnt:
            # Tambah 2 Hitam di baris yang sama -> paritas baris Hitam & kolom Putih tetap terjaga
            rows = list(range(8))
            random.shuffle(rows)
            added = False
            for r in rows:
                empty_cols = [c for c in range(8) if board.piece_at(chess.square(c, r)) is None]
                if len(empty_cols) < 2:
                    continue
                random.shuffle(empty_cols)
                c1, c2 = empty_cols[0], empty_cols[1]
                sq1, sq2 = chess.square(c1, r), chess.square(c2, r)
                for pt in _get_natural_piece_pool(board, chess.BLACK):
                    p1, p2 = chess.Piece(pt, chess.BLACK), chess.Piece(pt, chess.BLACK)
                    board.set_piece_at(sq1, p1)
                    board.set_piece_at(sq2, p2)
                    if validate_fide(board)[0]:
                        added = True
                        break
                    board.remove_piece_at(sq1)
                    board.remove_piece_at(sq2)
                if added:
                    break
            if not added:
                break
        else:
            # Tambah 2 Putih di kolom yang sama -> paritas kolom Putih & baris Hitam (jika <=32 bit, baris Hitam tdk dipakai) tetap terjaga
            # Catatan: di 40-bit, menambah 2 Putih di kolom yang sama juga aman karena bit 32..40 hanya menghitung bidak Hitam!
            cols = list(range(8))
            random.shuffle(cols)
            added = False
            for c in cols:
                empty_rows = [r for r in range(8) if board.piece_at(chess.square(c, r)) is None]
                if len(empty_rows) < 2:
                    continue
                random.shuffle(empty_rows)
                r1, r2 = empty_rows[0], empty_rows[1]
                sq1, sq2 = chess.square(c, r1), chess.square(c, r2)
                orig_sym = ORIGINAL_MAPPING[c + 1]
                for pt in _get_natural_piece_pool(board, chess.WHITE):
                    p1, p2 = chess.Piece(pt, chess.WHITE), chess.Piece(pt, chess.WHITE)
                    if p1.symbol() == orig_sym:
                        continue
                    board.set_piece_at(sq1, p1)
                    board.set_piece_at(sq2, p2)
                    if validate_fide(board)[0]:
                        added = True
                        break
                    board.remove_piece_at(sq1)
                    board.remove_piece_at(sq2)
                if added:
                    break
            if not added:
                break


# ============================================================================
# [TAHAP 3] EKSTRAKSI BIT DETERMINISTIK O(64) (Subbab 3.5)
# Memulihkan 24-bit pion + 8-bit paritas kolom Putih + 8-bit paritas baris Hitam
# ============================================================================
def extract_color_decoupled_bits(board, key, capacity, pos_mapping):
    bits_24, bits_col_w = "", ""
    for col in range(8):
        w_sum, pawn_pos, has_og = 0, 1, False
        for row in reversed(range(8)):
            p = board.piece_at(chess.square(col, row))
            if p is not None:
                if p.color == chess.WHITE: w_sum += 1
                if p.symbol() == 'p' and row == 6: pawn_pos = 7
                if p.symbol() == ORIGINAL_MAPPING[col + 1]: has_og = True
                if p.symbol() == 'P': pawn_pos = row + 1
        bits_24 += pos_mapping[8] if (has_og and pawn_pos == key) else pos_mapping[pawn_pos]
        bits_col_w += '1' if w_sum % 2 == 1 else '0'
    if capacity == 24: return bits_24
    if capacity == 32: return bits_24 + bits_col_w

    # Khusus kapasitas 40-bit: pindai 8 baris dari atas (rank 8->1) untuk paritas bidak Hitam
    bits_row_b = ""
    for row in reversed(range(8)):
        b_sum = sum(1 for col in range(8) if (p := board.piece_at(chess.square(col, row))) is not None and p.color == chess.BLACK)
        bits_row_b += '1' if b_sum % 2 == 1 else '0'
    return bits_24 + bits_col_w + bits_row_b


# ============================================================================
# [TAHAP 4] KERANGKA 24-BIT & PENEMPATAN RAJA CERDAS (Subbab 3.2)
# Menempatkan pion penyandi 24-bit, original piece, serta Raja Putih & Hitam
# ============================================================================
def place_24bit_pawns_and_kings_smart(bits, key, capacity, pos_mapping):
    board = chess.Board(None)
    # Pecah 24 bit pertama menjadi 8 potongan @ 3 bit (1 potongan per kolom c=0..7)
    chunks = [bits[i:i + 3] for i in range(0, 24, 3)]
    forbidden_cols_for_king = set()
    for col in range(8):
        blk = chunks[col]
        p_pos, og_state = 1, "dontcare"
        if blk == pos_mapping[8]:
            p_pos, og_state = key, "yes"
        else:
            for pos, code in pos_mapping.items():
                if code == blk:
                    p_pos = pos
                    if p_pos == key:
                        og_state = "no"
                    break
        if p_pos == 7:
            board.set_piece_at(chess.square(col, 6), chess.Piece(chess.PAWN, chess.BLACK))
        elif p_pos != 1:
            board.set_piece_at(chess.square(col, p_pos - 1), chess.Piece(chess.PAWN, chess.WHITE))

        orig_sym = ORIGINAL_MAPPING[col + 1]
        if og_state == "yes":
            empty_rows = [r for r in range(8) if board.piece_at(chess.square(col, r)) is None]
            pref = [0, 1, 2, 3] if orig_sym != 'K' else [0, 1]
            ordered_r = sorted(empty_rows, key=lambda r: (pref.index(r) if r in pref else 99, random.random()))
            board.set_piece_at(chess.square(col, ordered_r[0]), chess.Piece.from_symbol(orig_sym))
        elif og_state == "no" and orig_sym == 'K':
            forbidden_cols_for_king.add(col)

    # Cek kolom mana yang paritas Putihnya belum sesuai bit 24..31 (agar Raja Putih bisa ikut membantu)
    need_c = set()
    if capacity >= 32:
        # [Lapisan 32-Bit] Sesuaikan paritas kolom hanya memakai filler Putih (tidak ganggu baris Hitam)
        target_col_w = [int(b) for b in bits[24:32]]
        curr_col_w = [sum(1 for r in range(8) if (p := board.piece_at(chess.square(c, r))) and p.color == chess.WHITE) % 2 for c in range(8)]
        need_c = {c for c in range(8) if curr_col_w[c] != target_col_w[c]}

    if board.king(chess.WHITE) is None:
        wk_cands = []
        for c in range(8):
            if c in forbidden_cols_for_king:
                continue
            for r in range(8):
                sq = chess.square(c, r)
                if board.piece_at(sq) is None:
                    wk_cands.append((0 if c in need_c else 1, 0 if r == 0 else (1 if r == 1 else (2 + r)), random.random(), sq))
        if not wk_cands:
            return None
        wk_cands.sort()
        board.set_piece_at(wk_cands[0][3], chess.Piece(chess.KING, chess.WHITE))

    # Cek baris mana yang paritas Hitamnya belum sesuai bit 32..39 (agar Raja Hitam bisa ikut membantu)
    need_r = set()
    if capacity == 40:
        # [Lapisan 40-Bit] Sesuaikan paritas baris hanya memakai filler Hitam (tidak ganggu kolom Putih)
        target_row_b = [int(b) for b in bits[32:40]]
        curr_row_b = [sum(1 for c in range(8) if (p := board.piece_at(chess.square(c, r))) and p.color == chess.BLACK) % 2 for r in reversed(range(8))]
        need_r = {7 - i for i in range(8) if curr_row_b[i] != target_row_b[i]}

    wk_sq = board.king(chess.WHITE)
    bk_cands = []
    for sq in chess.SQUARES:
        if board.piece_at(sq) is None and max(abs(chess.square_file(sq) - chess.square_file(wk_sq)), abs(chess.square_rank(sq) - chess.square_rank(wk_sq))) > 1:
            r = chess.square_rank(sq)
            bk_cands.append((0 if r in need_r else 1, 0 if r == 7 else (1 if r == 6 else (9 - r)), random.random(), sq))
    bk_cands.sort()
    for _, _, _, bk_sq in bk_cands[:20]:
        board.set_piece_at(bk_sq, chess.Piece(chess.KING, chess.BLACK))
        if validate_fide(board)[0]:
            return board
        board.remove_piece_at(bk_sq)
    return None


# ============================================================================
# [TAHAP 5] SOLVER CSP COLOR-DECOUPLED 2D (Subbab 3.3 & 3.4)
# Memecahkan lapisan 24-bit -> 32-bit (Putih) -> 40-bit (Hitam) hingga max 150x
# ============================================================================
def solve_color_decoupled_board(bits, key, capacity, pos_mapping, max_attempts=150, target_candidates=8):
    best_fen = None
    best_score = -1e9
    found_count = 0

    # Ulangi pencarian stokastik hingga 150 percobaan (berhenti lebih cepat jika cukup kandidat alami)
    for _ in range(max_attempts):
        board = place_24bit_pawns_and_kings_smart(bits, key, capacity, pos_mapping)
        if board is None:
            continue
        if capacity == 24:
            balance_color_decoupled_board(board, 24)
            if validate_fide(board)[0] and extract_color_decoupled_bits(board, key, 24, pos_mapping) == bits:
                sc = naturalness_score(board)
                found_count += 1
                if sc > best_score:
                    best_score, best_fen = sc, board.fen()
                if found_count >= target_candidates:
                    break
            continue

        target_col_w = [int(b) for b in bits[24:32]]
        curr_col_w = [sum(1 for r in range(8) if (p := board.piece_at(chess.square(c, r))) and p.color == chess.WHITE) % 2 for c in range(8)]
        need_col_w = [c for c in range(8) if curr_col_w[c] != target_col_w[c]]
        ok_w = True
        for c in need_col_w:
            rows = sorted([r for r in range(8) if board.piece_at(chess.square(c, r)) is None], key=lambda r: (0 if r <= 3 else 1, random.random()))
            if not any(find_safe_filler(board, chess.square(c, r), chess.WHITE, c) for r in rows):
                ok_w = False
                break
        if not ok_w:
            continue

        if capacity == 32:
            balance_color_decoupled_board(board, 32)
            if validate_fide(board)[0] and extract_color_decoupled_bits(board, key, 32, pos_mapping) == bits:
                sc = naturalness_score(board)
                found_count += 1
                if sc > best_score:
                    best_score, best_fen = sc, board.fen()
                if found_count >= target_candidates:
                    break
            continue

        target_row_b = [int(b) for b in bits[32:40]]
        curr_row_b = [sum(1 for c in range(8) if (p := board.piece_at(chess.square(c, r))) and p.color == chess.BLACK) % 2 for r in reversed(range(8))]
        need_row_b = [7 - i for i in range(8) if curr_row_b[i] != target_row_b[i]]
        ok_b = True
        for r in sorted(need_row_b, reverse=True):
            cols = [c for c in range(8) if board.piece_at(chess.square(c, r)) is None]
            random.shuffle(cols)
            if not any(find_safe_filler(board, chess.square(c, r), chess.BLACK, c) for c in cols):
                ok_b = False
                break
        # Seimbangkan jumlah bidak, verifikasi ulang FIDE + ekstraksi 100% cocok, lalu pilih skor paling alami
        if ok_b:
            balance_color_decoupled_board(board, 40)
            if validate_fide(board)[0] and extract_color_decoupled_bits(board, key, 40, pos_mapping) == bits:
                sc = naturalness_score(board)
                found_count += 1
                if sc > best_score:
                    best_score, best_fen = sc, board.fen()
                if found_count >= target_candidates:
                    break

    if best_fen is not None:
        return True, best_fen, "OK"
    return False, None, "Color-Decoupled Search Exhausted"


def run_single(message_text, capacity, key, run_id):
    batch_folder = os.path.join(TEMP_BOARDS_DIR, f"run_{capacity}_{run_id}")
    os.makedirs(batch_folder, exist_ok=True)
    for f in os.listdir(batch_folder):
        try: os.remove(os.path.join(batch_folder, f))
        except Exception: pass

    msg_bytes = len(message_text.encode("utf-8"))
    char_len = len(message_text)
    char_comp = analyze_character_composition(message_text)

    t0 = time.time()
    compressed_message, huffman_root = compress(message_text)
    bitstream_len = len(compressed_message)

    pkl_path = os.path.join(batch_folder, "huffman_tree.pkl")
    with open(pkl_path, "wb") as f:
        pickle.dump(huffman_root, f)
    huff_bytes = os.path.getsize(pkl_path)

    pad_len = (capacity - (len(compressed_message) % capacity)) % capacity
    compressed_message += "0" * pad_len

    rc4_key = generate_random_key(32)
    with open(pkl_path, "rb") as f:
        encrypted_tree = rc4_encrypt(f.read(), rc4_key)

    msg_parts = [compressed_message[i:i + capacity] for i in range(0, len(compressed_message), capacity)]
    img_list, fens_dict = [], {}
    pos_map, pawn_mapping = None, None
    last_err = "Color-Decoupled Search Exhausted"
    for _map_try in range(5):
        cand_pm = generate_random_pawn_mapping()
        cand_map = build_pos_mapping(cand_pm)
        temp_fens, all_ok = [], True
        for part in msg_parts:
            ok_b, fen_b, err_b = solve_color_decoupled_board(part, key, capacity, cand_map)
            if not ok_b:
                all_ok = False
                last_err = err_b
                break
            temp_fens.append(fen_b)
        if all_ok:
            pawn_mapping, pos_map = cand_pm, cand_map
            for idx, fen in enumerate(temp_fens):
                img_path = os.path.join(batch_folder, f"board_{idx+1}.png")
                render_board_png(fen, img_path)
                img_list.append(img_path)
                fens_dict[f"board_{idx+1}"] = fen
            break
    if not img_list:
        ok, fen, err = False, None, last_err
    else:
        ok, fen, err = True, fens_dict["board_1"], "OK"
    if not ok:
            return {
                "metode": f"Color-Decoupled 2D CSP {VERSION_TAG} (No-Promo Natural)",
        "key": key,
                "message_text": message_text,
                "char_composition": char_comp,
                "char_length": char_len,
                "message_bytes": msg_bytes,
                "huffman_bitstream_len": bitstream_len,
                "capacity": capacity,
                "status": "Gagal",
                "root_cause": err,
                "huffman_tree_bytes": huff_bytes,
                "boards_count": 0,
                "psnr": 0.0,
                "ssim": 0.0,
                "accuracy": 0.0,
                "embed_time": round(time.time() - t0, 3),
                "extract_time": 0.0
            }


    t_embed = time.time() - t0
    cover_imgs = [cv2.imread(p) for p in img_list]
    lsb_list = [f"{batch_folder}/board_{i+1}.png" for i in range(len(img_list))]
    lsb = LSBSteg(lsb_list)
    pad_byte = int(lsb.binary_value(pad_len, 8), 2).to_bytes(1, "big")
    stego_canvas = lsb.encode_binary(pad_byte + encrypted_tree)
    for i, p in enumerate(img_list):
        cv2.imwrite(p, stego_canvas[:, i * 400:(i + 1) * 400])

    psnr_vals = [calculate_psnr(cover_imgs[i], cv2.imread(p)) for i, p in enumerate(img_list)]
    ssim_vals = [calculate_ssim(cover_imgs[i], cv2.imread(p)) for i, p in enumerate(img_list)]
    avg_psnr = round(float(np.mean(psnr_vals)), 4)
    avg_ssim = round(float(np.mean(ssim_vals)), 4)

    t1 = time.time()
    fide_valid, fide_reason = True, "Valid"
    for fen_str in fens_dict.values():
        ok_f, reason_f = validate_fide(chess.Board(fen_str))
        if not ok_f:
            fide_valid, fide_reason = False, reason_f
            break

    lsb_ext = LSBSteg(lsb_list)
    raw_bin = lsb_ext.decode_binary()
    ext_pad = int.from_bytes(raw_bin[:1], "big")
    ext_tree = pickle.loads(rc4_decrypt(raw_bin[1:], rc4_key))
    bits_acc = "".join(
        extract_color_decoupled_bits(chess.Board(fens_dict[f"board_{i+1}"]), key, capacity, pos_map)
        for i in range(len(img_list))
    )
    if ext_pad > 0:
        bits_acc = bits_acc[:-ext_pad]
    extracted_text = decompress(bits_acc, ext_tree)
    t_ext = time.time() - t1

    acc = 100.0 if extracted_text == message_text else 0.0
    status = "Valid" if (acc == 100.0 and fide_valid) else ("Invalid" if acc == 100.0 else "Gagal")
    cause = "Berhasil & Memenuhi Aturan FIDE" if status == "Valid" else fide_reason

    return {
        "metode": f"Color-Decoupled 2D CSP {VERSION_TAG} (No-Promo Natural)",
        "key": key,
        "message_text": message_text,
        "char_composition": char_comp,
        "char_length": char_len,
        "message_bytes": msg_bytes,
        "huffman_bitstream_len": bitstream_len,
        "capacity": capacity,
        "status": status,
        "root_cause": cause,
        "huffman_tree_bytes": huff_bytes,
        "boards_count": len(img_list),
        "psnr": avg_psnr,
        "ssim": avg_ssim,
        "accuracy": acc,
        "embed_time": round(t_embed, 3),
        "extract_time": round(t_ext, 3)
    }


def export_excel(results, filepath):
    if not HAS_OPENPYXL:
        return
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ringkasan & Karakter Pesan"
    ws.views.sheetView[0].showGridLines = True
    ws["A1"] = f"BENCHMARK {VERSION_TAG.upper()}: METODE COLOR-DECOUPLED 2D CSP (NATURAL & BALANCED)"
    ws["A1"].font = Font(name="Calibri", size=13, bold=True, color="002B49")

    headers = [
        "Metode", "Skenario", "Pesan (Bytes)", "Teks Pesan yang Diuji", "Komposisi Karakter",
        "Huffman Bits", "Huffman Tree (B)", "Kapasitas", "Boards",
        "PSNR (dB)", "SSIM", "Akurasi (%)", "Valid Rate (%)"
    ]
    for col_i, h in enumerate(headers, 1):
        c = ws.cell(3, col_i, h)
        c.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="002B49")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    scenarios = list(dict.fromkeys(r["scenario"] for r in results))
    row_i = 4
    for sc in scenarios:
        for cap in [24, 32, 40]:
            sub = [r for r in results if r["scenario"] == sc and r["capacity"] == cap]
            if not sub:
                continue
            valid_pct = round(sum(1 for r in sub if r["status"] == "Valid") / len(sub) * 100.0, 1)
            psnr_vals = [r["psnr"] for r in sub if r["psnr"] > 0]
            ssim_vals = [r["ssim"] for r in sub if r["ssim"] > 0]
            avg_psnr = round(float(np.mean(psnr_vals)), 4) if psnr_vals else 0.0
            avg_ssim = round(float(np.mean(ssim_vals)), 4) if ssim_vals else 0.0
            avg_boards = round(float(np.mean([r["boards_count"] for r in sub if r["boards_count"] > 0] or [0])), 1)
            avg_acc = round(float(np.mean([r["accuracy"] for r in sub])), 1)

            vals = [
                sub[0]["metode"], sc, sub[0]["message_bytes"], sub[0]["message_text"],
                sub[0]["char_composition"], sub[0]["huffman_bitstream_len"], sub[0]["huffman_tree_bytes"],
                f"{cap} bits", avg_boards, avg_psnr, avg_ssim, avg_acc, f"{valid_pct}%"
            ]
            for c_i, v in enumerate(vals, 1):
                cell = ws.cell(row_i, c_i, v)
                cell.alignment = Alignment(horizontal="left" if c_i in (4, 5) else "center", vertical="center", wrap_text=True)
                if c_i == 13:
                    cell.fill = PatternFill("solid", fgColor="E2EFDA" if valid_pct == 100.0 else ("FFF2CC" if valid_pct > 0 else "FCE4D6"))
            row_i += 1

    ws_raw = wb.create_sheet("Raw Trial Dataset")
    raw_headers = list(results[0].keys())
    for c_i, h in enumerate(raw_headers, 1):
        c = ws_raw.cell(1, c_i, h)
        c.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F497D")
    for r_i, r in enumerate(results, 2):
        for c_i, k in enumerate(raw_headers, 1):
            ws_raw.cell(r_i, c_i, r[k])

    for s in [ws, ws_raw]:
        for col in s.columns:
            max_l = max(len(str(c.value or "")) for c in col)
            s.column_dimensions[get_column_letter(col[0].column)].width = min(max(max_l + 3, 12), 50)
    add_key_summary_sheet(wb, results)
    wb.save(filepath)


def format_duration(seconds):
    jam = int(seconds // 3600)
    sisa = seconds % 3600
    menit = int(sisa // 60)
    detik = int(sisa % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    return f"{jam} jam {menit} menit {detik} detik {ms} ms ({seconds:.3f} detik)"


def add_key_summary_sheet(wb, results):
    ws_k = wb.create_sheet("Rekap per Key (2-7)")
    headers = ["Key", "Kapasitas", "Total Run", "Valid", "Valid Rate (%)", "PSNR Rata-rata (dB)", "Akurasi (%)", "Embed Rata-rata (s)"]
    for c_i, h in enumerate(headers, 1):
        c = ws_k.cell(1, c_i, h)
        c.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="002B49")
        c.alignment = Alignment(horizontal="center", vertical="center")
    keys_used = sorted(set(r["key"] for r in results))
    row_i = 2
    for k in keys_used:
        for cap in [24, 32, 40]:
            sub = [r for r in results if r["key"] == k and r["capacity"] == cap]
            if not sub:
                continue
            v_cnt = sum(1 for r in sub if r["status"] == "Valid")
            v_pct = round(v_cnt / len(sub) * 100.0, 1)
            psnrs = [r["psnr"] for r in sub if r["psnr"] > 0]
            avg_p = round(float(np.mean(psnrs)), 4) if psnrs else 0.0
            avg_a = round(float(np.mean([r["accuracy"] for r in sub])), 1)
            avg_e = round(float(np.mean([r["embed_time"] for r in sub])), 3)
            for c_i, v in enumerate([k, f"{cap} bits", len(sub), v_cnt, f"{v_pct}%", avg_p, avg_a, avg_e], 1):
                ws_k.cell(row_i, c_i, v).alignment = Alignment(horizontal="center", vertical="center")
            row_i += 1


def run_benchmark(mode="full", chosen_key="all", custom_trials=None):
    log_path = os.path.join(REPORTS_DIR, f"log_hasil_benchmark_{VERSION_TAG}.txt")
    tee = TeeLogger(log_path)
    sys.stdout = tee
    t_total_start = time.perf_counter()
    random.seed(2026)
    np.random.seed(2026)

    test_messages = {
        "15B_lowercase": "meet me at noon",
        "61B_mixed_num": "The secret meeting is scheduled tonight at 10 pm near harbor.",
        "99B_natural":   "Chess steganography encodes sensitive data into piece positions while maintaining valid game rules.",
        "231B_academic": "Network computing research requires rigorous empirical validation. By embedding binary payloads into chessboard parity matrices, we evaluate extraction accuracy, image fidelity via PSNR, and algorithm feasibility across capacities.",
        "64B_high_entropy_symbol": "P@ssw0rd!#2026_XYz?99&%$QwErTyUiOp+=-*/[]{}<>1234567890AbCdEfGh"
    }
    keys_list = [2, 3, 4, 5, 6, 7] if str(chosen_key).lower() == "all" else [int(chosen_key)]
    trials = custom_trials if custom_trials is not None else (3 if mode == "quick" else (10 if mode == "standard" else 30))
    total_runs = len(keys_list) * len(test_messages) * 3 * trials
    print("=" * 75)
    print(f"MENJALANKAN BENCHMARK {VERSION_TAG.upper()} (PROPOSED NATURAL & BALANCED) | Mode: {mode.upper()} ({total_runs} Total Runs)")
    print(f"  - Repo Root   : {REPO_ROOT}")
    print(f"  - Temp Boards : {TEMP_BOARDS_DIR}")
    print(f"  - Reports Dir : {REPORTS_DIR}")
    print("=" * 75)

    results, run_id = [], 0
    for k in keys_list:
        for sc, txt in test_messages.items():
            for cap in [24, 32, 40]:
                for t in range(1, trials + 1):
                    run_id += 1
                    res = run_single(txt, cap, k, run_id)
                    res["scenario"] = sc
                    res["trial"] = t
                    results.append(res)
                    print(f"[{VERSION_TAG} | K{k} | {run_id:04d}/{total_runs:04d}] {sc} | {cap}b | T{t} -> {res['status']} (PSNR: {res['psnr']} dB)")

    csv_path = os.path.join(REPORTS_DIR, f"hasil_benchmark_{VERSION_TAG}.csv")
    xlsx_path = os.path.join(REPORTS_DIR, f"hasil_benchmark_{VERSION_TAG}.xlsx")

    import csv
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)
    export_excel(results, xlsx_path)
    total_elapsed = time.perf_counter() - t_total_start
    print("\n" + "=" * 75)
    print(f"SELESAI! Total Waktu Eksekusi: {format_duration(total_elapsed)}")
    print("Hasil tersimpan di folder report:")
    print(f"  1. {xlsx_path}")
    print(f"  2. {csv_path}")
    print(f"  3. {log_path}")
    print("=" * 75)
    sys.stdout = tee.terminal
    tee.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["quick", "standard", "full"], default="full")
    parser.add_argument("--key", type=str, default="all", help="all (keys 2-7) atau angka 2-7")
    parser.add_argument("--trials", type=int, default=None, help="Jumlah trial per sel (default full=30)")
    args = parser.parse_args()
    run_benchmark(mode=args.mode, chosen_key=args.key, custom_trials=args.trials)