#!/usr/bin/env python3
"""
=============================================================================
BENCHMARK V1.4 (ANTI-HANG FIX): BASELINE PAPER ACUAN (PUTRA & TOHARI, IEEE GECOST 2024)
=============================================================================
Lokasi Simpan File Ini:
  ChessEnigma-main/experiments/script/benchmark_v1.4.py

Perbaikan Tanpa Mengubah Fungsi Baseline:
  1. Persistent Worker + Per-Run Timeout (default 10 detik):
     Menjalankan `safe_embed_baseline` (`chess_stegano.embedMsg`) di proses
     worker terpisah. Jika `chess_stegano.py` mengalami infinite loop / hang,
     worker otomatis di-terminate dan di-restart, lalu run dicatat sebagai
     `Gagal` ("Deadlock (Timeout >10s in chess_stegano.embedMsg)") tanpa
     membuat seluruh benchmark macet.
  2. Incremental CSV Checkpoint:
     Menyimpan progres CSV setiap 50 run agar data tidak hilang.
=============================================================================
"""

import os
import re
import sys
import time
import math
import json
import queue
import pickle
import random
import shutil
import argparse
import importlib
import multiprocessing as mp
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


def get_next_version_tag(reports_dir, major_ver=1, min_minor=4):
    """Mencari versi v1.X berikutnya agar file CSV, XLSX, dan LOG tidak tertimpa."""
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
os.chdir(REPO_ROOT)

import chess
from huffman import compress, decompress
from rc4 import generate_random_key, rc4_encrypt, rc4_decrypt
from lsb_multi import LSBSteg
import chess_stegano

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
# [TAHAP 1] VALIDASI FIDE PASCA-EMBEDDING (Untuk Audit Kelayakan Baseline)
# Catatan: chess_stegano.embedMsg() asli TIDAK memvalidasi penuh aturan ini
# ============================================================================
def validate_fide_rules(fen):
    try:
        board = chess.Board(fen)
    except Exception as e:
        return False, f"Invalid FEN ({str(e)})"
    if len(board.pieces(chess.KING, chess.WHITE)) != 1 or len(board.pieces(chess.KING, chess.BLACK)) != 1:
        return False, "King Count Invalid"
    wk_sq, bk_sq = board.king(chess.WHITE), board.king(chess.BLACK)
    if max(abs(chess.square_file(wk_sq) - chess.square_file(bk_sq)),
           abs(chess.square_rank(wk_sq) - chess.square_rank(bk_sq))) <= 1:
        return False, "Adjacent Kings Violation"
    for sq in chess.SQUARES:
        p = board.piece_at(sq)
        if p and p.piece_type == chess.PAWN and chess.square_rank(sq) in (0, 7):
            return False, "Illegal Pawn Rank"
    for color in (chess.WHITE, chess.BLACK):
        if len(board.pieces(chess.QUEEN, color)) > 1: return False, "Promoted Piece (Queen > 1)"
        if len(board.pieces(chess.ROOK, color)) > 2: return False, "Promoted Piece (Rook > 2)"
        bishops = list(board.pieces(chess.BISHOP, color))
        if len(bishops) > 2: return False, "Promoted Piece (Bishop > 2)"
        if len(bishops) == 2 and ((chess.square_file(bishops[0]) + chess.square_rank(bishops[0])) % 2) == ((chess.square_file(bishops[1]) + chess.square_rank(bishops[1])) % 2):
            return False, "Promoted Piece (Same-Color Bishops)"
        if len(board.pieces(chess.KNIGHT, color)) > 2: return False, "Promoted Piece (Knight > 2)"
        if len(board.pieces(chess.PAWN, color)) > 8: return False, "Invalid Pawn Count (> 8)"
    if board.is_check():
        return False, "King In Check Violation"
    b_opp = board.copy(); b_opp.turn = not board.turn
    if b_opp.is_check():
        return False, "Opponent King In Check Violation"
    return True, "Valid"


def generate_random_pawn_mapping():
    pm = list(range(1, 9))
    random.shuffle(pm)
    return "".join(map(str, pm))


# ============================================================================
# [TAHAP 2] EMBEDDING BASELINE (Memanggil chess_stegano.embedMsg)
# Mencoba menyisipkan tiap blok bit dengan maksimal 10x retry per papan
# ============================================================================
def safe_embed_baseline(compressed_message, key, capacity, batch_folder, pawn_mapping, max_board_retry=10):
    POS_MAPPING = {}
    order = ["000", "001", "010", "011", "100", "101", "110", "111"]
    for num in pawn_mapping:
        POS_MAPPING[int(num)] = order.pop(0)
    chess_stegano.POS_MAPPING = POS_MAPPING

    os.makedirs(batch_folder, exist_ok=True)
    for f in os.listdir(batch_folder):
        try:
            os.remove(os.path.join(batch_folder, f))
        except Exception:
            pass

    msg_parts = [compressed_message[i:i + capacity] for i in range(0, len(compressed_message), capacity)]
    img_path_list, fens = [], {}
    last_error = "Max Retry Limit Exceeded"

    # Iterasi setiap blok kapasitas (24/32/40 bit) dan panggil fungsi baseline asli
    for idx, part in enumerate(msg_parts):
        retries = max_board_retry
        success = False
        while retries > 0:
            retries -= 1
            try:
                # Titik rawan hang/pelanggaran: fungsi baseline tanpa guard FIDE lengkap
                fen = chess_stegano.embedMsg(part, key)
                ext = chess_stegano.readMessage(fen, key, capacity)
                if chess_stegano.validate(fen) and ext == part:
                    fens[f"board_{idx+1}"] = fen
                    success = True
                    break
                last_error = "FIDE Validation / Bit Mismatch"
            except Exception as e:
                last_error = str(e)
        if not success:
            return False, [], last_error

        src_png = os.path.join(REPO_ROOT, f"{capacity}bits.png")
        target_img = os.path.join(batch_folder, f"board_{idx+1}.png")
        shutil.copy(src_png, target_img)
        img_path_list.append(target_img)

    with open(os.path.join(batch_folder, "fen.json"), "w") as f:
        json.dump(fens, f)
    return True, img_path_list, "OK"


# =============================================================================
# PERSISTENT WORKER UNTUK MENANGANI HANG / INFINITE LOOP DI CHESS_STEGANO.PY
# =============================================================================
def _embed_worker_loop(task_q, res_q, repo_root):
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    os.chdir(repo_root)
    # Redam spam print internal chess_stegano agar proses & log tetap bersih
    devnull = open(os.devnull, "w", encoding="utf-8")
    sys.stdout = devnull
    while True:
        task = task_q.get()
        if task is None:
            break
        compressed_message, key, capacity, batch_folder, pawn_mapping, seed_val = task
        random.seed(seed_val)
        np.random.seed(seed_val % (2**32 - 1))
        try:
            ok, img_list, err_detail = safe_embed_baseline(
                compressed_message, key, capacity, batch_folder, pawn_mapping
            )
            res_q.put((ok, img_list, err_detail))
        except Exception as e:
            res_q.put((False, [], str(e)))


# ============================================================================
# [TAHAP 3] PENGAWAS TIMEOUT WORKER (Anti-Hang / Infinite Loop Guard)
# Jika chess_stegano.embedMsg macet >10 detik, worker di-restart & dicatat Gagal
# ============================================================================
class EmbedWorkerManager:
    def __init__(self, repo_root, timeout_sec=10.0):
        self.repo_root = repo_root
        self.timeout_sec = timeout_sec
        self.task_q = None
        self.res_q = None
        self.proc = None
        self._start_worker()

    def _start_worker(self):
        ctx = mp.get_context("spawn")
        self.task_q = ctx.Queue()
        self.res_q = ctx.Queue()
        self.proc = ctx.Process(
            target=_embed_worker_loop,
            args=(self.task_q, self.res_q, self.repo_root),
            daemon=True,
        )
        self.proc.start()

    def restart(self):
        if self.proc is not None and self.proc.is_alive():
            self.proc.terminate()
            self.proc.join(timeout=2.0)
        self._start_worker()

    def run_embed(self, compressed_message, key, capacity, batch_folder, pawn_mapping, seed_val):
        self.task_q.put((compressed_message, key, capacity, batch_folder, pawn_mapping, seed_val))
        try:
            return self.res_q.get(timeout=self.timeout_sec)
        except queue.Empty:
            self.restart()
            return False, [], f"Timeout >{int(self.timeout_sec)}s (Infinite Loop in chess_stegano)"

    def close(self):
        try:
            if self.proc is not None and self.proc.is_alive():
                self.task_q.put(None)
                self.proc.join(timeout=1.5)
                if self.proc.is_alive():
                    self.proc.terminate()
        except Exception:
            pass


# ============================================================================
# [TAHAP 4] EKSEKUSI 1 TRIAL END-TO-END (Huffman -> RC4 -> Embed -> LSB -> Audit)
# ============================================================================
def run_single(message_text, capacity, key, run_id, version_tag, temp_boards_dir, worker_mgr):
    batch_folder = os.path.join(temp_boards_dir, f"run_{capacity}_{run_id}")
    os.makedirs(batch_folder, exist_ok=True)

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

    pawn_mapping = generate_random_pawn_mapping()
    rc4_key = generate_random_key(32)
    with open(pkl_path, "rb") as f:
        encrypted_tree = rc4_encrypt(f.read(), rc4_key)

    seed_val = 2026 + run_id
    ok, img_list, err_detail = worker_mgr.run_embed(
        compressed_message, key, capacity, batch_folder, pawn_mapping, seed_val
    )
    t_embed = time.time() - t0

    if not ok or not img_list:
        return {
            "metode": f"Baseline {version_tag} (chess_stegano.py)",
            "key": key,
            "message_text": message_text,
            "char_composition": char_comp,
            "char_length": char_len,
            "message_bytes": msg_bytes,
            "huffman_bitstream_len": bitstream_len,
            "capacity": capacity,
            "status": "Gagal",
            "root_cause": f"Deadlock ({err_detail[:60]})",
            "huffman_tree_bytes": huff_bytes,
            "boards_count": 0,
            "psnr": 0.0,
            "ssim": 0.0,
            "accuracy": 0.0,
            "embed_time": round(t_embed, 3),
            "extract_time": 0.0
        }

    cover_imgs = [cv2.imread(p) for p in img_list]
    lsb_list = [f"{batch_folder}/board_{i+1}.png" for i in range(len(img_list))]
    lsb = LSBSteg(lsb_list)
    pad_byte = int(lsb.binary_value(pad_len, 8), 2).to_bytes(1, "big")
    stego_canvas = lsb.encode_binary(pad_byte + encrypted_tree)
    for i, p in enumerate(img_list):
        cv2.imwrite(p, stego_canvas[:, i * 400:(i + 1) * 400])

    psnr_vals, ssim_vals = [], []
    for i, p in enumerate(img_list):
        stego = cv2.imread(p)
        if cover_imgs[i] is not None and stego is not None:
            psnr_vals.append(calculate_psnr(cover_imgs[i], stego))
            ssim_vals.append(calculate_ssim(cover_imgs[i], stego))

    avg_psnr = round(float(np.mean(psnr_vals)), 4) if psnr_vals else 0.0
    avg_ssim = round(float(np.mean(ssim_vals)), 4) if ssim_vals else 0.0

    t1 = time.time()
    fide_valid, fide_reason = True, "Valid"
    with open(os.path.join(batch_folder, "fen.json"), "r") as f:
        fens_dict = json.load(f)
    for _, fen_str in fens_dict.items():
        ok_f, reason_f = validate_fide_rules(fen_str)
        if not ok_f:
            fide_valid, fide_reason = False, reason_f
            break

    extracted_text = ""
    try:
        lsb_ext = LSBSteg(lsb_list)
        raw_bin = lsb_ext.decode_binary()
        ext_pad = int.from_bytes(raw_bin[:1], "big")
        ext_tree = pickle.loads(rc4_decrypt(raw_bin[1:], rc4_key))
        bits_acc = "".join(
            chess_stegano.readMessage(fens_dict[f"board_{i+1}"], key, capacity, pawn_mapping=pawn_mapping)
            for i in range(len(img_list))
        )
        if ext_pad > 0:
            bits_acc = bits_acc[:-ext_pad]
        extracted_text = decompress(bits_acc, ext_tree)
    except Exception:
        extracted_text = ""

    t_ext = time.time() - t1
    acc = 100.0 if extracted_text == message_text else round(
        sum(1 for a, b in zip(extracted_text, message_text) if a == b) / max(len(message_text), 1) * 100.0, 2
    )

    # Klasifikasi hasil: Valid (100% akurat & FIDE), Invalid (akurat tapi ilegal FIDE), atau Gagal
    if acc == 100.0 and fide_valid:
        status, cause = "Valid", "Berhasil & Memenuhi Aturan FIDE"
    elif acc == 100.0 and not fide_valid:
        status, cause = "Invalid", f"Ekstraksi 100% tapi Ilegal Catur ({fide_reason})"
    else:
        status, cause = "Gagal", f"Extraction Mismatch (Akurasi {acc}%)"

    return {
        "metode": f"Baseline {version_tag} (chess_stegano.py)",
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


def export_excel(results, filepath, version_tag):
    if not HAS_OPENPYXL or not results:
        return
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ringkasan & Karakter Pesan"
    ws.views.sheetView[0].showGridLines = True
    ws["A1"] = f"BENCHMARK {version_tag.upper()}: BASELINE (CHESS_STEGANO.PY)"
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


def run_benchmark(mode="full", chosen_key="all", custom_trials=None, timeout_sec=10.0):
    import csv

    version_tag = get_next_version_tag(REPORTS_DIR, major_ver=1, min_minor=4)
    temp_boards_dir = os.path.join(EXPERIMENTS_DIR, "temp_boards", version_tag)
    os.makedirs(temp_boards_dir, exist_ok=True)

    log_path = os.path.join(REPORTS_DIR, f"log_hasil_benchmark_{version_tag}.txt")
    csv_path = os.path.join(REPORTS_DIR, f"hasil_benchmark_{version_tag}.csv")
    xlsx_path = os.path.join(REPORTS_DIR, f"hasil_benchmark_{version_tag}.xlsx")

    tee = TeeLogger(log_path)
    sys.stdout = tee
    t_total_start = time.perf_counter()
    random.seed(2026)
    np.random.seed(2026)

    keys_list = [2, 3, 4, 5, 6, 7] if str(chosen_key).lower() == "all" else [int(chosen_key)]

    test_messages = {
        "15B_lowercase": "meet me at noon",
        "61B_mixed_num": "The secret meeting is scheduled tonight at 10 pm near harbor.",
        "99B_natural":   "Chess steganography encodes sensitive data into piece positions while maintaining valid game rules.",
        "231B_academic": "Network computing research requires rigorous empirical validation. By embedding binary payloads into chessboard parity matrices, we evaluate extraction accuracy, image fidelity via PSNR, and algorithm feasibility across capacities.",
        "64B_high_entropy_symbol": "P@ssw0rd!#2026_XYz?99&%$QwErTyUiOp+=-*/[]{}<>1234567890AbCdEfGh"
    }
    trials = custom_trials if custom_trials is not None else (3 if mode == "quick" else (10 if mode == "standard" else 30))
    total_runs = len(keys_list) * len(test_messages) * 3 * trials

    print("=" * 75)
    print(f"MENJALANKAN BENCHMARK {version_tag.upper()} (BASELINE ANTI-HANG) | Mode: {mode.upper()} | Keys: {keys_list} ({total_runs} Total Runs)")
    print(f"  - Repo Root   : {REPO_ROOT}")
    print(f"  - Temp Boards : {temp_boards_dir}")
    print(f"  - Reports Dir : {REPORTS_DIR}")
    print(f"  - Timeout/Run : {timeout_sec}s")
    print("=" * 75)

    worker_mgr = EmbedWorkerManager(REPO_ROOT, timeout_sec=timeout_sec)
    results, run_id = [], 0
    try:
        for k in keys_list:
            for sc, txt in test_messages.items():
                for cap in [24, 32, 40]:
                    for t in range(1, trials + 1):
                        run_id += 1
                        res = run_single(txt, cap, k, run_id, version_tag, temp_boards_dir, worker_mgr)
                        res["scenario"] = sc
                        res["trial"] = t
                        results.append(res)
                        print(f"[{version_tag} | K{k} | {run_id:04d}/{total_runs:04d}] {sc} | {cap}b | T{t} -> {res['status']} (PSNR: {res['psnr']} dB)")

                        # Checkpoint CSV setiap 50 run
                        if run_id % 50 == 0 and results:
                            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                                w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
                                w.writeheader()
                                w.writerows(results)
    finally:
        worker_mgr.close()

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)
    export_excel(results, xlsx_path, version_tag)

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
    mp.freeze_support()
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["quick", "standard", "full"], default="full")
    parser.add_argument("--key", type=str, default="all", help="all (keys 2-7) atau angka 2-7")
    parser.add_argument("--trials", type=int, default=None, help="Jumlah trial per sel (default full=30)")
    parser.add_argument("--timeout", type=float, default=10.0, help="Batas waktu (detik) per run sebelum dianggap deadlock/hang")
    args = parser.parse_args()
    run_benchmark(mode=args.mode, chosen_key=args.key, custom_trials=args.trials, timeout_sec=args.timeout)