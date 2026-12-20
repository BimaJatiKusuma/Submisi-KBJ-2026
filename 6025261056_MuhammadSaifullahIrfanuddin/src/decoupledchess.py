"""
ChessEnigma — Color-Decoupled 2D CSP Steganography Demo (100% v3.4 Pipeline)
=============================================================================
Responsive desktop application (Tkinter + python-chess) implementing the exact
end-to-end pipeline of benchmark_v3.4.py completely in-memory (no temp files):
  1. Huffman Compression + Pickle Serialization of Huffman Tree
  2. RC4 Key Generation (32-char) & Encryption of Serialized Huffman Tree
  3. Color-Decoupled 2D CSP (24-bit, 32-bit White Col, 40-bit Black Row)
     - Smart Parity-Aware King & Pawn Placement (place_24bit_pawns_and_kings_smart)
     - Strict No-Promotion FIDE Limits (Q<=1, R<=2, N<=2, B_light<=1, B_dark<=1)
     - Parity-Neutral Color Balancing (balance_color_decoupled_board)
     - Naturalness Scoring (naturalness_score) & Multi-Mapping Retry
  4. In-Memory 400x400 Cover Board Rendering + LSB Embedding of (pad_byte + RC4 Tree)
  5. Real PSNR & SSIM Computation + Full LSB/RC4/CSP/Huffman Extraction Verification
  6. Responsive Layout (resizable from all corners/edges + F11 Fullscreen)

Requirements:
    pip install python-chess numpy pillow
Optional (for exact SVG chess piece rendering):
    pip install cairosvg

Run:
    python color_decoupled_gui.py
"""

import heapq
import io
import math
import pickle
import random
import string
import time
import tkinter as tk
from collections import Counter
import os
from tkinter import filedialog, messagebox, ttk

import chess
import numpy as np

try:
    from PIL import Image, ImageDraw, ImageTk
    HAS_PIL = True
except Exception:
    HAS_PIL = False

try:
    import chess.svg
    import cairosvg
    HAS_SVG_RENDER = HAS_PIL
except Exception:
    HAS_SVG_RENDER = False

try:
    import cv2
    HAS_CV2 = True
except Exception:
    HAS_CV2 = False


# =============================================================================
# 1. Huffman Compression & RC4 Encryption (Self-Contained, Identical to v3.4)
# =============================================================================
class HuffNode:
    def __init__(self, char=None, freq=0, left=None, right=None):
        self.char = char
        self.freq = freq
        self.left = left
        self.right = right

    def __lt__(self, other):
        return self.freq < other.freq


def huffman_compress(text: str):
    if not text:
        return "", None
    freq = Counter(text)
    heap = [HuffNode(ch, fr) for ch, fr in freq.items()]
    heapq.heapify(heap)
    if len(heap) == 1:
        only = heapq.heappop(heap)
        root = HuffNode(freq=only.freq, left=only)
    else:
        while len(heap) > 1:
            n1 = heapq.heappop(heap)
            n2 = heapq.heappop(heap)
            heapq.heappush(heap, HuffNode(freq=n1.freq + n2.freq, left=n1, right=n2))
        root = heap[0]

    codes = {}

    def build_codes(node, prefix=""):
        if node is None:
            return
        if node.char is not None:
            codes[node.char] = prefix or "0"
            return
        build_codes(node.left, prefix + "0")
        build_codes(node.right, prefix + "1")

    build_codes(root)
    bitstream = "".join(codes[ch] for ch in text)
    return bitstream, root


def huffman_decompress(bitstream: str, root: HuffNode) -> str:
    if not bitstream or root is None:
        return ""
    if root.char is not None:
        return root.char * len(bitstream)
    out, curr = [], root
    for bit in bitstream:
        curr = curr.left if bit == "0" else curr.right
        if curr is None:
            break
        if curr.char is not None:
            out.append(curr.char)
            curr = root
    return "".join(out)


def generate_random_key(length: int = 32) -> str:
    chars = string.ascii_letters + string.digits
    return "".join(random.choice(chars) for _ in range(length))


def _rc4_crypt(data: bytes, key: str) -> bytes:
    key_bytes = key.encode("utf-8")
    S = list(range(256))
    j = 0
    for i in range(256):
        j = (j + S[i] + key_bytes[i % len(key_bytes)]) % 256
        S[i], S[j] = S[j], S[i]
    i = j = 0
    out = bytearray(len(data))
    for idx, b in enumerate(data):
        i = (i + 1) % 256
        j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
        out[idx] = b ^ S[(S[i] + S[j]) % 256]
    return bytes(out)


def rc4_encrypt(data: bytes, key: str) -> bytes:
    return _rc4_crypt(data, key)


def rc4_decrypt(data: bytes, key: str) -> bytes:
    return _rc4_crypt(data, key)


# =============================================================================
# 2. In-Memory LSB Steganography + PSNR & SSIM Metrics (Identical to v3.4)
# =============================================================================
def lsb_encode_in_memory(cover_imgs: list, payload: bytes) -> list:
    """Concatenate 400x400 RGB/BGR arrays horizontally and embed 32-bit length + payload in LSB."""
    canvas = np.hstack(cover_imgs).copy()
    flat = canvas.reshape(-1)
    header = len(payload).to_bytes(4, "big")
    full_data = header + payload
    bits = np.unpackbits(np.frombuffer(full_data, dtype=np.uint8))
    if len(bits) > flat.size:
        raise ValueError(f"LSB capacity exceeded: need {len(bits)} bits, have {flat.size} bits.")
    flat[:len(bits)] = (flat[:len(bits)] & 0xFE) | bits
    stego_canvas = flat.reshape(canvas.shape)
    w = cover_imgs[0].shape[1]
    return [stego_canvas[:, i * w:(i + 1) * w].copy() for i in range(len(cover_imgs))]


def lsb_decode_in_memory(stego_imgs: list) -> bytes:
    """Extract 32-bit length + payload from LSB of horizontally concatenated stego images."""
    canvas = np.hstack(stego_imgs)
    flat = canvas.reshape(-1)
    len_bits = flat[:32] & 1
    payload_len = int.from_bytes(np.packbits(len_bits).tobytes(), "big")
    total_bits = 32 + payload_len * 8
    if total_bits > flat.size:
        raise ValueError("Corrupted LSB header length.")
    data_bits = flat[32:total_bits] & 1
    return np.packbits(data_bits).tobytes()


def calculate_psnr(img1: np.ndarray, img2: np.ndarray) -> float:
    mse = float(np.mean((img1.astype(np.float64) - img2.astype(np.float64)) ** 2))
    if mse == 0.0:
        return 100.0
    return 20.0 * math.log10(255.0 / math.sqrt(mse))


def calculate_ssim(img1: np.ndarray, img2: np.ndarray) -> float:
    if HAS_CV2:
        g1 = cv2.cvtColor(img1, cv2.COLOR_RGB2GRAY).astype(np.float64)
        g2 = cv2.cvtColor(img2, cv2.COLOR_RGB2GRAY).astype(np.float64)
        C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
        mu1, mu2 = cv2.GaussianBlur(g1, (11, 11), 1.5), cv2.GaussianBlur(g2, (11, 11), 1.5)
        mu1_sq, mu2_sq, mu1_mu2 = mu1 * mu1, mu2 * mu2, mu1 * mu2
        sigma1_sq = cv2.GaussianBlur(g1 * g1, (11, 11), 1.5) - mu1_sq
        sigma2_sq = cv2.GaussianBlur(g2 * g2, (11, 11), 1.5) - mu2_sq
        sigma12 = cv2.GaussianBlur(g1 * g2, (11, 11), 1.5) - mu1_mu2
        ssim_map = ((2 * mu1_mu2 + C1) * (2 * sigma12 + C2)) / ((mu1_sq + mu2_sq + C1) * (sigma1_sq + sigma2_sq + C2))
        return float(np.mean(ssim_map))
    # Pure NumPy global SSIM fallback if OpenCV is absent
    g1 = np.dot(img1[..., :3].astype(np.float64), [0.299, 0.587, 0.114])
    g2 = np.dot(img2[..., :3].astype(np.float64), [0.299, 0.587, 0.114])
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu1, mu2 = np.mean(g1), np.mean(g2)
    s1, s2 = np.var(g1), np.var(g2)
    s12 = np.mean((g1 - mu1) * (g2 - mu2))
    return float(((2 * mu1 * mu2 + C1) * (2 * s12 + C2)) / ((mu1 ** 2 + mu2 ** 2 + C1) * (s1 + s2 + C2)))


def render_cover_board_rgb(fen: str, size: int = 400) -> np.ndarray:
    """Render a 400x400 RGB numpy array in memory (SVG+Cairo if available, else crisp fallback)."""
    board = chess.Board(fen)
    if HAS_SVG_RENDER:
        try:
            svg_bytes = chess.svg.board(board, size=size, coordinates=False).encode("utf-8")
            png_bytes = cairosvg.svg2png(bytestring=svg_bytes)
            pil_img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
            return np.array(pil_img, dtype=np.uint8)
        except Exception:
            pass

    # Fallback 400x400 RGB board (#FFCE9E / #D18B47)
    img = np.zeros((size, size, 3), dtype=np.uint8)
    sq = size // 8
    light_rgb = np.array([255, 206, 158], dtype=np.uint8)
    dark_rgb = np.array([209, 139, 71], dtype=np.uint8)
    for r in range(8):
        for c in range(8):
            img[r * sq:(r + 1) * sq, c * sq:(c + 1) * sq] = light_rgb if (r + c) % 2 == 0 else dark_rgb

    if HAS_PIL:
        pil_img = Image.fromarray(img)
        draw = ImageDraw.Draw(pil_img)
        for r in range(8):
            for c in range(8):
                p = board.piece_at(chess.square(c, 7 - r))
                if p is not None:
                    cx, cy = c * sq + sq // 2, r * sq + sq // 2
                    fill = (255, 255, 255) if p.color == chess.WHITE else (20, 20, 20)
                    outline = (20, 20, 20) if p.color == chess.WHITE else (230, 230, 230)
                    draw.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=fill, outline=outline, width=2)
                    draw.text((cx - 4, cy - 6), p.symbol().upper(), fill=outline if p.color == chess.WHITE else (255, 255, 255))
        return np.array(pil_img, dtype=np.uint8)
    return img


# =============================================================================
# 3. Color-Decoupled 2D CSP Engine (Aligned 100% with benchmark_v3.4.py)
# =============================================================================
ORIGINAL_MAPPING = {1: "R", 2: "N", 3: "B", 4: "Q", 5: "K", 6: "B", 7: "N", 8: "R"}
MAX_LIMITS = {
    chess.QUEEN: 1,
    chess.ROOK: 2,
    chess.BISHOP: 2,
    chess.KNIGHT: 2,
    chess.PAWN: 8,
}


def validate_fide(board: chess.Board):
    wk_sq, bk_sq = board.king(chess.WHITE), board.king(chess.BLACK)
    if wk_sq is None or bk_sq is None:
        return False, "Missing King"
    if len(board.pieces(chess.KING, chess.WHITE)) != 1 or len(board.pieces(chess.KING, chess.BLACK)) != 1:
        return False, "Invalid King Count"
    if max(abs(chess.square_file(wk_sq) - chess.square_file(bk_sq)),
           abs(chess.square_rank(wk_sq) - chess.square_rank(bk_sq))) <= 1:
        return False, "Adjacent Kings"
    for sq in chess.SQUARES:
        p = board.piece_at(sq)
        if p and p.piece_type == chess.PAWN and chess.square_rank(sq) in (0, 7):
            return False, "Illegal Pawn Rank"
    for color in (chess.WHITE, chess.BLACK):
        if len(board.pieces(chess.QUEEN, color)) > 1:
            return False, "Promoted Piece (Queen > 1)"
        if len(board.pieces(chess.ROOK, color)) > 2:
            return False, "Promoted Piece (Rook > 2)"
        bishops = list(board.pieces(chess.BISHOP, color))
        if len(bishops) > 2:
            return False, "Promoted Piece (Bishop > 2)"
        if len(bishops) == 2:
            c0 = (chess.square_file(bishops[0]) + chess.square_rank(bishops[0])) % 2
            c1 = (chess.square_file(bishops[1]) + chess.square_rank(bishops[1])) % 2
            if c0 == c1:
                return False, "Promoted Piece (Same-Color Bishops)"
        if len(board.pieces(chess.KNIGHT, color)) > 2:
            return False, "Promoted Piece (Knight > 2)"
        if len(board.pieces(chess.PAWN, color)) > 8:
            return False, "Invalid Pawn Count (> 8)"
    if board.is_check():
        return False, "King In Check"
    b_opp = board.copy()
    b_opp.turn = not board.turn
    if b_opp.is_check():
        return False, "Opponent King In Check"
    return True, "Valid (FIDE-Legal, No-Promotion)"


def naturalness_score(board: chess.Board) -> float:
    """Evaluate how natural and balanced the board configuration is without promoted pieces."""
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
            if rk <= 2:
                score += 4.0
            elif rk == 3:
                score += 2.0
            elif rk >= 6:
                score -= 6.0
        else:
            if rk >= 5:
                score += 4.0
            elif rk == 4:
                score += 2.0
            elif rk <= 1:
                score -= 6.0

    return score


def generate_random_pawn_mapping() -> str:
    pm = list(range(1, 9))
    random.shuffle(pm)
    return "".join(map(str, pm))


def build_pos_mapping(pm_str: str) -> dict:
    order = ["000", "001", "010", "011", "100", "101", "110", "111"]
    return {int(num): order[i] for i, num in enumerate(pm_str)}


def _get_natural_piece_pool(board: chess.Board, color: bool, sq=None):
    """Select piece types strictly without promotion (Q<=1, R<=2, opposite-color B<=2, N<=2)."""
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


def find_safe_filler(board: chess.Board, sq: int, color: bool, col_idx: int) -> bool:
    piece_types = _get_natural_piece_pool(board, color, sq)
    orig_sym = ORIGINAL_MAPPING[col_idx + 1]
    for pt in piece_types:
        piece = chess.Piece(pt, color)
        if color == chess.WHITE and piece.symbol() == orig_sym:
            continue
        board.set_piece_at(sq, piece)
        if validate_fide(board)[0]:
            return True
        board.remove_piece_at(sq)
    return False


def balance_color_decoupled_board(board: chess.Board, capacity: int):
    """
    Balance White vs Black piece counts by adding parity-neutral pairs
    (2 White pieces in the same column, or 2 Black pieces on the same rank).
    """
    for _ in range(4):
        w_cnt = sum(1 for p in board.piece_map().values() if p.color == chess.WHITE)
        b_cnt = sum(1 for p in board.piece_map().values() if p.color == chess.BLACK)
        if abs(w_cnt - b_cnt) <= 2:
            break

        if w_cnt > b_cnt:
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


def extract_color_decoupled_bits(board: chess.Board, key: int, capacity: int, pos_mapping: dict) -> str:
    bits_24, bits_col_w = "", ""
    for col in range(8):
        w_sum, pawn_pos, has_og = 0, 1, False
        for row in reversed(range(8)):
            p = board.piece_at(chess.square(col, row))
            if p is not None:
                if p.color == chess.WHITE:
                    w_sum += 1
                if p.symbol() == "p" and row == 6:
                    pawn_pos = 7
                if p.symbol() == ORIGINAL_MAPPING[col + 1]:
                    has_og = True
                if p.symbol() == "P":
                    pawn_pos = row + 1
        bits_24 += pos_mapping[8] if (has_og and pawn_pos == key) else pos_mapping[pawn_pos]
        bits_col_w += "1" if w_sum % 2 == 1 else "0"

    if capacity == 24:
        return bits_24
    if capacity == 32:
        return bits_24 + bits_col_w

    bits_row_b = ""
    for row in reversed(range(8)):
        b_sum = sum(
            1 for col in range(8)
            if (p := board.piece_at(chess.square(col, row))) is not None and p.color == chess.BLACK
        )
        bits_row_b += "1" if b_sum % 2 == 1 else "0"
    return bits_24 + bits_col_w + bits_row_b


def place_24bit_pawns_and_kings_smart(bits: str, key: int, capacity: int, pos_mapping: dict):
    board = chess.Board(None)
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
            piece = chess.Piece.from_symbol(orig_sym)
            if len(board.pieces(piece.piece_type, piece.color)) >= MAX_LIMITS.get(piece.piece_type, 1):
                return None
            empty_rows = [r for r in range(8) if board.piece_at(chess.square(col, r)) is None]
            pref = [0, 1, 2, 3] if orig_sym != "K" else [0, 1]
            ordered_r = sorted(empty_rows, key=lambda r: (pref.index(r) if r in pref else 99, random.random()))
            placed = False
            for r in ordered_r:
                sq = chess.square(col, r)
                if piece.piece_type == chess.BISHOP:
                    bishops = list(board.pieces(chess.BISHOP, chess.WHITE))
                    if len(bishops) == 1:
                        c0 = (chess.square_file(bishops[0]) + chess.square_rank(bishops[0])) % 2
                        c1 = (col + r) % 2
                        if c0 == c1:
                            continue
                board.set_piece_at(sq, piece)
                placed = True
                break
            if not placed:
                return None
        elif og_state == "no" and orig_sym == "K":
            forbidden_cols_for_king.add(col)

    need_c = set()
    if capacity >= 32:
        target_col_w = [int(b) for b in bits[24:32]]
        curr_col_w = [
            sum(1 for r in range(8) if (p := board.piece_at(chess.square(c, r))) and p.color == chess.WHITE) % 2
            for c in range(8)
        ]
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

    need_r = set()
    if capacity == 40:
        target_row_b = [int(b) for b in bits[32:40]]
        curr_row_b = [
            sum(1 for c in range(8) if (p := board.piece_at(chess.square(c, r))) and p.color == chess.BLACK) % 2
            for r in reversed(range(8))
        ]
        need_r = {7 - i for i in range(8) if curr_row_b[i] != target_row_b[i]}

    wk_sq = board.king(chess.WHITE)
    bk_cands = []
    for sq in chess.SQUARES:
        if (board.piece_at(sq) is None and
                max(abs(chess.square_file(sq) - chess.square_file(wk_sq)),
                    abs(chess.square_rank(sq) - chess.square_rank(wk_sq))) > 1):
            r = chess.square_rank(sq)
            bk_cands.append((0 if r in need_r else 1, 0 if r == 7 else (1 if r == 6 else (9 - r)), random.random(), sq))
    bk_cands.sort()
    for _, _, _, bk_sq in bk_cands[:20]:
        board.set_piece_at(bk_sq, chess.Piece(chess.KING, chess.BLACK))
        if validate_fide(board)[0]:
            return board
        board.remove_piece_at(bk_sq)
    return None


def solve_color_decoupled_board(
    bits: str,
    key: int,
    capacity: int,
    pos_mapping: dict,
    max_attempts: int = 150,
    target_candidates: int = 8,
):
    best_fen = None
    best_score = -1e9
    found_count = 0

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
        curr_col_w = [
            sum(1 for r in range(8) if (p := board.piece_at(chess.square(c, r))) and p.color == chess.WHITE) % 2
            for c in range(8)
        ]
        need_col_w = [c for c in range(8) if curr_col_w[c] != target_col_w[c]]
        ok_w = True
        for c in need_col_w:
            rows = sorted(
                [r for r in range(8) if board.piece_at(chess.square(c, r)) is None],
                key=lambda r: (0 if r <= 3 else 1, random.random()),
            )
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
        curr_row_b = [
            sum(1 for c in range(8) if (p := board.piece_at(chess.square(c, r))) and p.color == chess.BLACK) % 2
            for r in reversed(range(8))
        ]
        need_row_b = [7 - i for i in range(8) if curr_row_b[i] != target_row_b[i]]
        ok_b = True
        for r in sorted(need_row_b, reverse=True):
            cols = [c for c in range(8) if board.piece_at(chess.square(c, r)) is None]
            random.shuffle(cols)
            if not any(find_safe_filler(board, chess.square(c, r), chess.BLACK, c) for c in cols):
                ok_b = False
                break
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


def count_colors(board: chess.Board):
    w = sum(1 for p in board.piece_map().values() if p.color == chess.WHITE)
    b = sum(1 for p in board.piece_map().values() if p.color == chess.BLACK)
    return w, b


def run_v34_encode_pipeline(msg: str, cap: int, key: int, max_map_tries: int = 10):
    """
    Execute the exact benchmark_v3.4.py encoding pipeline in-memory:
      Huffman Compress -> Pickle -> RC4 Encrypt -> Color-Decoupled 2D CSP
      -> 400x400 Cover Render -> LSB Embed -> PSNR & SSIM.
    """
    t0 = time.perf_counter()
    bits, huff_root = huffman_compress(msg)
    orig_bit_len = len(bits)
    tree_bytes = pickle.dumps(huff_root)
    huff_tree_bytes = len(tree_bytes)

    pad_len = (cap - (len(bits) % cap)) % cap
    padded = bits + "0" * pad_len
    blocks = [padded[i:i + cap] for i in range(0, len(padded), cap)]

    rc4_key = generate_random_key(32)
    encrypted_tree = rc4_encrypt(tree_bytes, rc4_key)

    last_err = "Color-Decoupled Search Exhausted"
    failed_idx = 1
    chosen_fens = None
    chosen_pm = None
    chosen_map = None
    map_attempts = 0

    for map_attempt in range(1, max_map_tries + 1):
        cand_pm = generate_random_pawn_mapping()
        cand_map = build_pos_mapping(cand_pm)
        temp_fens = []
        all_ok = True
        for idx, blk in enumerate(blocks):
            ok_b, fen_b, err_b = solve_color_decoupled_board(blk, key, cap, cand_map)
            if not ok_b:
                all_ok = False
                last_err = err_b
                failed_idx = idx + 1
                break
            temp_fens.append(fen_b)
        if all_ok:
            chosen_fens = temp_fens
            chosen_pm = cand_pm
            chosen_map = cand_map
            map_attempts = map_attempt
            break

    if chosen_fens is None:
        return {
            "ok": False,
            "error": f"Encoding failed at Board {failed_idx} after {max_map_tries} mapping attempts ({last_err}).",
        }

    cover_imgs = [render_cover_board_rgb(fen, size=400) for fen in chosen_fens]
    pad_byte = pad_len.to_bytes(1, "big")
    stego_imgs = lsb_encode_in_memory(cover_imgs, pad_byte + encrypted_tree)

    psnr_vals = [calculate_psnr(cover_imgs[i], stego_imgs[i]) for i in range(len(stego_imgs))]
    ssim_vals = [calculate_ssim(cover_imgs[i], stego_imgs[i]) for i in range(len(stego_imgs))]
    avg_psnr = round(float(np.mean(psnr_vals)), 4)
    avg_ssim = round(float(np.mean(ssim_vals)), 4)
    embed_time = round(time.perf_counter() - t0, 3)

    return {
        "ok": True,
        "fens": chosen_fens,
        "stego_imgs": stego_imgs,
        "blocks": blocks,
        "orig_bit_len": orig_bit_len,
        "padded_len": len(padded),
        "huff_tree_bytes": huff_tree_bytes,
        "rc4_key": rc4_key,
        "pawn_mapping": chosen_pm,
        "pos_map": chosen_map,
        "map_attempts": map_attempts,
        "psnr": avg_psnr,
        "ssim": avg_ssim,
        "embed_time": embed_time,
    }


def run_v34_decode_pipeline(fens: list, stego_imgs: list, key: int, cap: int, pos_map: dict, rc4_key: str):
    """
    Execute the exact benchmark_v3.4.py extraction pipeline in-memory:
      FIDE Check -> LSB Extract -> RC4 Decrypt -> Pickle Load
      -> Color-Decoupled Bit Extract -> Trim Padding -> Huffman Decompress.
    """
    t0 = time.perf_counter()
    fide_valid = True
    fide_reason = "Valid"
    for fen in fens:
        ok_f, reason_f = validate_fide(chess.Board(fen))
        if not ok_f:
            fide_valid, fide_reason = False, reason_f
            break

    raw_bin = lsb_decode_in_memory(stego_imgs)
    ext_pad = int.from_bytes(raw_bin[:1], "big")
    ext_tree = pickle.loads(rc4_decrypt(raw_bin[1:], rc4_key))

    bits_acc = "".join(
        extract_color_decoupled_bits(chess.Board(fen), key, cap, pos_map)
        for fen in fens
    )
    if ext_pad > 0:
        bits_acc = bits_acc[:-ext_pad]
    decoded_msg = huffman_decompress(bits_acc, ext_tree)
    extract_time = round(time.perf_counter() - t0, 3)

    return {
        "fide_valid": fide_valid,
        "fide_reason": fide_reason,
        "extracted_bits_len": len(bits_acc),
        "ext_pad": ext_pad,
        "decoded_msg": decoded_msg,
        "extract_time": extract_time,
    }


# =============================================================================
# 4. Responsive Desktop GUI Application (Tkinter)
# =============================================================================
class ColorDecoupledDemoApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ChessEnigma — Color-Decoupled 2D CSP Steganography (v3.4)")
        self.geometry("1100x700")
        self.minsize(880, 580)
        self.configure(bg="#F1F5F9")
        self.resizable(True, True)

        self.is_fullscreen = False
        self.bind("<F11>", self._toggle_fullscreen)
        self.bind("<Escape>", self._exit_fullscreen)

        self.fens = []
        self.stego_imgs = []
        self.current_idx = 0
        self.pos_map = None
        self.pawn_mapping_str = ""
        self.rc4_key = ""
        self._tk_board_img = None
        self._board_size = 400
        self._resize_after_id = None

        self._build_ui()
        self._draw_empty_board(self._board_size)

    def _toggle_fullscreen(self, _event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.attributes("-fullscreen", self.is_fullscreen)

    def _exit_fullscreen(self, _event=None):
        if self.is_fullscreen:
            self.is_fullscreen = False
            self.attributes("-fullscreen", False)

    def _build_ui(self):
        # Responsive Main Container (2-column Grid)
        main = tk.Frame(self, bg="#F1F5F9", padx=18, pady=16)
        main.pack(fill=tk.BOTH, expand=True)
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=2, minsize=350)
        main.grid_columnconfigure(1, weight=3, minsize=420)

        # Left Panel: Payload, Parameters & Telemetry
        left = tk.Frame(main, bg="white", bd=1, relief=tk.SOLID, padx=16, pady=14)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        left.grid_rowconfigure(1, weight=1)
        left.grid_rowconfigure(5, weight=2)
        left.grid_columnconfigure(0, weight=1)

        tk.Label(
            left, text="1. Plaintext Payload", bg="white", fg="#0F172A",
            font=("Segoe UI", 10, "bold"),
        ).grid(row=0, column=0, sticky="w")

        self.txt_input = tk.Text(
            left, height=5, font=("Consolas", 10), bd=1, relief=tk.SOLID, wrap=tk.WORD, padx=8, pady=6,
        )
        self.txt_input.insert("1.0", "Chess steganography encodes secret data safely!")
        self.txt_input.grid(row=1, column=0, sticky="nsew", pady=(6, 12))

        opts = tk.Frame(left, bg="white")
        opts.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        opts.grid_columnconfigure(1, weight=1)
        opts.grid_columnconfigure(3, weight=1)

        tk.Label(opts, text="Capacity (bits/board):", bg="white", fg="#334155", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
        self.cap_var = tk.IntVar(value=40)
        ttk.Combobox(opts, textvariable=self.cap_var, values=[24, 32, 40], width=7, state="readonly").grid(row=0, column=1, sticky="w", padx=(6, 12))

        tk.Label(opts, text="Stego Key (K):", bg="white", fg="#334155", font=("Segoe UI", 9, "bold")).grid(row=0, column=2, sticky="w")
        self.key_var = tk.IntVar(value=5)
        ttk.Combobox(opts, textvariable=self.key_var, values=[2, 3, 4, 5, 6, 7], width=6, state="readonly").grid(row=0, column=3, sticky="w", padx=(6, 0))

        btns = tk.Frame(left, bg="white")
        btns.grid(row=3, column=0, sticky="ew", pady=(0, 14))
        btns.grid_columnconfigure(0, weight=1)
        btns.grid_columnconfigure(1, weight=1)

        tk.Button(
            btns, text="Encode & Generate Boards", bg="#1D4ED8", fg="white",
            activebackground="#1E40AF", activeforeground="white",
            font=("Segoe UI", 10, "bold"), relief=tk.FLAT, padx=12, pady=8,
            cursor="hand2", command=self.on_embed,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        tk.Button(
            btns, text="Decode & Verify", bg="#15803D", fg="white",
            activebackground="#166534", activeforeground="white",
            font=("Segoe UI", 10, "bold"), relief=tk.FLAT, padx=12, pady=8,
            cursor="hand2", command=self.on_extract,
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0))

        status_hdr = tk.Frame(left, bg="white")
        status_hdr.grid(row=4, column=0, sticky="ew")
        status_hdr.grid_columnconfigure(0, weight=1)

        tk.Label(
            status_hdr, text="2. Encoding Telemetry & Integrity Verification",
            bg="white", fg="#0F172A", font=("Segoe UI", 10, "bold"),
        ).grid(row=0, column=0, sticky="w")

        self.lbl_status = tk.Label(
            status_hdr, text="Status: Ready — enter a payload and click Encode & Generate Boards.",
            bg="#EFF6FF", fg="#1E3A8A", font=("Segoe UI", 9, "bold"),
            anchor="w", padx=10, pady=7, wraplength=340, justify="left",
        )
        self.lbl_status.grid(row=1, column=0, sticky="ew", pady=(6, 8))

        self.txt_log = tk.Text(
            left, height=11, font=("Consolas", 9), bg="#F8FAFC", fg="#1E293B",
            bd=1, relief=tk.SOLID, state=tk.DISABLED, wrap=tk.WORD, padx=8, pady=8,
        )
        self.txt_log.grid(row=5, column=0, sticky="nsew")

        # Right Panel: Responsive Chessboard Viewer
        right = tk.Frame(main, bg="white", bd=1, relief=tk.SOLID, padx=16, pady=14)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        nav = tk.Frame(right, bg="white")
        nav.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        nav.grid_columnconfigure(1, weight=1)

        tk.Button(
            nav, text="< Previous", command=self.prev_board, width=10,
            font=("Segoe UI", 9), relief=tk.GROOVE, cursor="hand2",
        ).grid(row=0, column=0, sticky="w")

        self.lbl_board_nav = tk.Label(
            nav, text="Board 0 of 0", bg="white", fg="#0F172A", font=("Segoe UI", 10, "bold"),
        )
        self.lbl_board_nav.grid(row=0, column=1)

        tk.Button(
            nav, text="Next >", command=self.next_board, width=10,
            font=("Segoe UI", 9), relief=tk.GROOVE, cursor="hand2",
        ).grid(row=0, column=2, sticky="e")

        self.board_container = tk.Frame(right, bg="white")
        self.board_container.grid(row=1, column=0, sticky="nsew")
        self.board_container.bind("<Configure>", self._on_board_container_resize)

        self.canvas = tk.Canvas(
            self.board_container, width=self._board_size, height=self._board_size,
            bg="white", highlightthickness=1, highlightbackground="#94A3B8",
        )
        self.canvas.place(relx=0.5, rely=0.5, anchor="center")

        # Right-click context menu on board canvas (no UI layout change)
        self.board_menu = tk.Menu(self, tearoff=0)
        self.board_menu.add_command(label="Save Current Board Image...", command=self.save_current_board)
        self.board_menu.add_command(label="Save All Boards to Folder...", command=self.save_all_boards)
        self.canvas.bind("<Button-3>", self._show_board_context_menu)
        self.canvas.bind("<Button-2>", self._show_board_context_menu)

        self.lbl_fen = tk.Label(
            right,
            text="FEN: —\nValidation: Waiting for board generation.",
            bg="#F8FAFC", fg="#334155", font=("Consolas", 9),
            wraplength=480, justify="left", padx=10, pady=8, anchor="w",
        )
        self.lbl_fen.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        right.bind("<Configure>", self._on_right_panel_resize)

    def _on_right_panel_resize(self, event):
        if event.width > 80:
            self.lbl_fen.config(wraplength=max(240, event.width - 48))

    def _on_board_container_resize(self, event):
        avail = min(event.width - 12, event.height - 12)
        if avail < 200:
            return
        new_size = max(240, (avail // 8) * 8)
        if new_size == self._board_size:
            return
        self._board_size = new_size
        self.canvas.config(width=new_size, height=new_size)
        if self._resize_after_id is not None:
            self.after_cancel(self._resize_after_id)
        self._resize_after_id = self.after(35, self._redraw_current_board)

    def _redraw_current_board(self):
        self._resize_after_id = None
        if self.fens:
            self._draw_board(self.fens[self.current_idx], self.current_idx)
        else:
            self._draw_empty_board(self._board_size)

    def _log(self, text: str):
        self.txt_log.config(state=tk.NORMAL)
        self.txt_log.delete("1.0", tk.END)
        self.txt_log.insert("1.0", text)
        self.txt_log.config(state=tk.DISABLED)

    def _draw_empty_board(self, size: int = None):
        if size is None:
            size = self._board_size
        self.canvas.delete("all")
        self._tk_board_img = None
        sq = size // 8
        for r in range(8):
            for c in range(8):
                color = "#FFCE9E" if (r + c) % 2 == 0 else "#D18B47"
                self.canvas.create_rectangle(c * sq, r * sq, (c + 1) * sq, (r + 1) * sq, fill=color, outline="")

    def _draw_board(self, fen: str, idx: int = 0):
        size = self._board_size
        self._draw_empty_board(size)
        board = chess.Board(fen)

        # Prefer rendering the actual stego image if PIL + SVG are available
        rendered = False
        if HAS_SVG_RENDER and idx < len(self.stego_imgs):
            try:
                pil_img = Image.fromarray(self.stego_imgs[idx])
                if size != 400:
                    pil_img = pil_img.resize((size, size), Image.Resampling.LANCZOS)
                self._tk_board_img = ImageTk.PhotoImage(pil_img)
                self.canvas.create_image(0, 0, anchor="nw", image=self._tk_board_img)
                rendered = True
            except Exception:
                rendered = False

        if not rendered:
            sq = size // 8
            font_sz = max(14, int(sq * 0.56))
            SOLID_PIECES = {
                "K": "\u265A", "Q": "\u265B", "R": "\u265C", "B": "\u265D", "N": "\u265E", "P": "\u265F",
                "k": "\u265A", "q": "\u265B", "r": "\u265C", "b": "\u265D", "n": "\u265E", "p": "\u265F",
            }
            OUTLINE_PIECES = {
                "K": "\u2654", "Q": "\u2655", "R": "\u2656", "B": "\u2657", "N": "\u2658", "P": "\u2659",
            }
            for r in range(8):
                for c in range(8):
                    p = board.piece_at(chess.square(c, 7 - r))
                    if p is not None:
                        cx, cy = c * sq + sq // 2, r * sq + sq // 2
                        if p.color == chess.WHITE:
                            self.canvas.create_text(cx, cy, text=SOLID_PIECES[p.symbol()], font=("Segoe UI Symbol", font_sz), fill="#FFFFFF")
                            self.canvas.create_text(cx, cy, text=OUTLINE_PIECES[p.symbol()], font=("Segoe UI Symbol", font_sz), fill="#111111")
                        else:
                            self.canvas.create_text(cx, cy, text=SOLID_PIECES[p.symbol()], font=("Segoe UI Symbol", font_sz), fill="#111111")

        _, msg = validate_fide(board)
        w_cnt, b_cnt = count_colors(board)
        sc = naturalness_score(board)
        self.lbl_fen.config(
            text=(
                f"FEN: {fen}\n"
                f"Validation: {msg}  |  Balance: White {w_cnt} vs. Black {b_cnt} (Diff: {abs(w_cnt - b_cnt)})  |  Naturalness: {sc:.1f}"
            )
        )

    def on_embed(self):
        msg = self.txt_input.get("1.0", tk.END).strip()
        if not msg:
            messagebox.showwarning("Empty Payload", "Please enter a plaintext secret message before encoding.")
            return
        cap = self.cap_var.get()
        key = self.key_var.get()

        self.fens = []
        self.stego_imgs = []
        self.current_idx = 0
        self.lbl_board_nav.config(text="Board 0 of 0")
        self.lbl_fen.config(text="FEN: —\nValidation: Generating boards & embedding LSB...")
        self._draw_empty_board(self._board_size)
        self.lbl_status.config(
            text=f"Status: Encoding {cap}-bit boards (Key K={key})...",
            bg="#EFF6FF", fg="#1E3A8A",
        )
        self.update_idletasks()

        res = run_v34_encode_pipeline(msg, cap, key, max_map_tries=10)
        if not res["ok"]:
            self.lbl_status.config(text=f"Status: {res['error']}", bg="#FEF2F2", fg="#B91C1C")
            self.lbl_fen.config(text="FEN: —\nValidation: Generation failed.")
            self._log(f"Encoding Error\n--------------\n{res['error']}")
            return

        self.fens = res["fens"]
        self.stego_imgs = res["stego_imgs"]
        self.pawn_mapping_str = res["pawn_mapping"]
        self.pos_map = res["pos_map"]
        self.rc4_key = res["rc4_key"]
        self.current_idx = 0

        self._update_view()
        self.lbl_status.config(
            text=f"Status: Encoding Complete — {len(self.fens)} Stego-Boards ({cap}-bit, K={key})",
            bg="#ECFDF5", fg="#166534",
        )
        self._log(
            f"v3.4 Encoding Summary\n"
            f"---------------------\n"
            f"Payload Length   : {len(msg)} chars ({len(msg.encode('utf-8'))} bytes)\n"
            f"Huffman Bitstream: {res['orig_bit_len']} bits (padded to {res['padded_len']})\n"
            f"Huffman Tree Size: {res['huff_tree_bytes']} bytes (RC4-encrypted -> LSB)\n"
            f"RC4 Session Key  : {self.rc4_key[:8]}...{self.rc4_key[-4:]} (32 chars)\n"
            f"Capacity / Key   : {cap} bits/board | K = {key}\n"
            f"Pawn Mapping     : {self.pawn_mapping_str} (attempt #{res['map_attempts']})\n"
            f"Boards Generated : {len(self.fens)}\n"
            f"Image Quality    : PSNR = {res['psnr']} dB | SSIM = {res['ssim']}\n"
            f"Embed Time       : {res['embed_time']} s"
        )

    def on_extract(self):
        if not self.fens or not self.stego_imgs:
            messagebox.showinfo("No Boards Available", "Please run 'Encode & Generate Boards' first.")
            return
        cap = self.cap_var.get()
        key = self.key_var.get()

        dec = run_v34_decode_pipeline(
            self.fens, self.stego_imgs, key, cap, self.pos_map, self.rc4_key
        )
        orig = self.txt_input.get("1.0", tk.END).strip()
        match = (dec["decoded_msg"] == orig) and dec["fide_valid"]

        self.lbl_status.config(
            text=f"Status: Verification {'Passed — 100% Exact Match & FIDE-Legal' if match else 'Failed'}",
            bg="#ECFDF5" if match else "#FEF2F2",
            fg="#166534" if match else "#B91C1C",
        )
        self._log(
            f"v3.4 Extraction & Verification\n"
            f"------------------------------\n"
            f"LSB + RC4 Decrypt: OK (pad trimmed: {dec['ext_pad']} bits)\n"
            f"Extracted Bits   : {dec['extracted_bits_len']} bits\n"
            f"FIDE Check       : {dec['fide_reason']}\n"
            f"Exact Match      : {'100% EXACT MATCH' if dec['decoded_msg'] == orig else 'MISMATCH'}\n"
            f"Extract Time     : {dec['extract_time']} s\n"
            f"Recovered Payload:\n{dec['decoded_msg']}"
        )

    def _update_view(self):
        if not self.fens:
            return
        self.lbl_board_nav.config(text=f"Board {self.current_idx + 1} of {len(self.fens)}")
        self._draw_board(self.fens[self.current_idx], self.current_idx)

    def prev_board(self):
        if self.fens and self.current_idx > 0:
            self.current_idx -= 1
            self._update_view()

    def next_board(self):
        if self.fens and self.current_idx < len(self.fens) - 1:
            self.current_idx += 1
            self._update_view()


    def _show_board_context_menu(self, event):
        state = tk.NORMAL if (self.fens and self.stego_imgs) else tk.DISABLED
        self.board_menu.entryconfig(0, state=state)
        self.board_menu.entryconfig(1, state=state)
        try:
            self.board_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.board_menu.grab_release()

    def _save_board_png(self, idx: int, out_path: str):
        arr = self.stego_imgs[idx]
        if HAS_PIL:
            Image.fromarray(arr).save(out_path, format="PNG")
        elif HAS_CV2:
            cv2.imwrite(out_path, cv2.cvtColor(arr, cv2.COLOR_RGB2BGR))
        else:
            raise RuntimeError("Pillow or OpenCV is required to save PNG images.")

    def save_current_board(self):
        if not self.stego_imgs:
            return
        idx = self.current_idx
        out_path = filedialog.asksaveasfilename(
            title=f"Save Board {idx + 1} Image",
            defaultextension=".png",
            initialfile=f"board_{idx + 1}.png",
            filetypes=[("PNG Image", "*.png")],
        )
        if not out_path:
            return
        try:
            self._save_board_png(idx, out_path)
            messagebox.showinfo("Saved", f"Board {idx + 1} saved to:\n{out_path}")
        except Exception as e:
            messagebox.showerror("Save Error", str(e))

    def save_all_boards(self):
        if not self.stego_imgs:
            return
        folder = filedialog.askdirectory(title="Select Folder to Save All Boards")
        if not folder:
            return
        try:
            for i in range(len(self.stego_imgs)):
                self._save_board_png(i, os.path.join(folder, f"board_{i + 1}.png"))
            messagebox.showinfo("Saved", f"Saved {len(self.stego_imgs)} boards (board_1.png .. board_{len(self.stego_imgs)}.png) to:\n{folder}")
        except Exception as e:
            messagebox.showerror("Save Error", str(e))


if __name__ == "__main__":
    app = ColorDecoupledDemoApp()
    app.mainloop()