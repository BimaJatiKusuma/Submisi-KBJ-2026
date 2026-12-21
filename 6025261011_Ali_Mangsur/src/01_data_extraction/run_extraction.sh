#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
LOG_DIR="${REPO_ROOT}/results/01_data_extraction/logs"
mkdir -p "${LOG_DIR}"

# Auto-activate venv if present
if [[ -z "${VIRTUAL_ENV:-}" ]]; then
    for venv_path in "${REPO_ROOT}/.venv" "${REPO_ROOT}/venv" "${SCRIPT_DIR}/../.venv" "${SCRIPT_DIR}/../venv"; do
        if [[ -f "${venv_path}/bin/activate" ]]; then
            # shellcheck source=/dev/null
            source "${venv_path}/bin/activate"
            break
        fi
    done
fi

PYTHON_BIN="$(command -v python3 || true)"
if [[ -z "${PYTHON_BIN}" ]]; then
    echo "ERROR: python3 not found in PATH." >&2
    exit 1
fi

if ! "${PYTHON_BIN}" -c "import numpy, pandas" 2>/dev/null; then
    echo "ERROR: Python dependencies missing (numpy / pandas)." >&2
    echo "Install via:" >&2
    echo "  pip install -r ${SCRIPT_DIR}/../requirements.txt" >&2
    exit 1
fi

TIMESTAMP="$(date +'%Y%m%d_%H%M%S')"
LOG_FILE="${LOG_DIR}/extraction_${TIMESTAMP}.log"
PID_FILE="${LOG_DIR}/extraction.pid"
WORKERS="${WORKERS:-4}"
GPU_CHUNK_SIZE="${GPU_CHUNK_SIZE:-250000}"
GPU_MEM_WARN_MIB="${GPU_MEM_WARN_MIB:-700}"
GPU_HEARTBEAT_S="${GPU_HEARTBEAT_S:-30}"
GPU_FILE_PROGRESS_MB="${GPU_FILE_PROGRESS_MB:-500}"
GPU_RESUME="${GPU_RESUME:-0}"
TASK="${1:-all}"

run_pipeline() {
    set -euo pipefail
    trap 'echo "[$(date "+%Y-%m-%d %H:%M:%S")] ERROR: Pipeline aborted on line $LINENO." >&2' ERR

    cd "${SCRIPT_DIR}"
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting task: ${TASK} (workers=${WORKERS}, python=${PYTHON_BIN})"

    case "${TASK}" in
        cpu)
            "${PYTHON_BIN}" -u extract_cpu.py --workers "${WORKERS}"
            ;;
        gpu)
            "${PYTHON_BIN}" -u extract_gpu.py --workers "${WORKERS}" \
                --chunk-size "${GPU_CHUNK_SIZE}" \
                --mem-warn-mib "${GPU_MEM_WARN_MIB}" \
                --heartbeat-s "${GPU_HEARTBEAT_S}" \
                --file-progress-mb "${GPU_FILE_PROGRESS_MB}" \
                ${GPU_RESUME:+--resume}
            ;;
        merge)
            "${PYTHON_BIN}" -u merge_telemetry.py
            "${PYTHON_BIN}" -u merge_final.py
            ;;
        all)
            "${PYTHON_BIN}" -u extract_cpu.py --workers "${WORKERS}"
            "${PYTHON_BIN}" -u extract_gpu.py --workers "${WORKERS}" \
                --chunk-size "${GPU_CHUNK_SIZE}" \
                --mem-warn-mib "${GPU_MEM_WARN_MIB}" \
                --heartbeat-s "${GPU_HEARTBEAT_S}" \
                --file-progress-mb "${GPU_FILE_PROGRESS_MB}" \
                ${GPU_RESUME:+--resume}
            "${PYTHON_BIN}" -u merge_telemetry.py
            "${PYTHON_BIN}" -u merge_final.py
            ;;
        *)
            echo "Unknown task: ${TASK}. Use cpu|gpu|merge|all" >&2
            exit 1
            ;;
    esac

    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Task ${TASK} completed successfully."
}

export -f run_pipeline
export SCRIPT_DIR TASK WORKERS PYTHON_BIN GPU_CHUNK_SIZE GPU_MEM_WARN_MIB \
       GPU_HEARTBEAT_S GPU_FILE_PROGRESS_MB GPU_RESUME

nohup bash -c run_pipeline > "${LOG_FILE}" 2>&1 &
PID=$!
echo "${PID}" > "${PID_FILE}"

echo "Extraction pipeline running in background."
echo "PID      : ${PID} (saved to ${PID_FILE})"
echo "Task     : ${TASK}"
echo "Workers  : ${WORKERS}"
echo "Log file : ${LOG_FILE}"
echo "Monitor  : tail -f ${LOG_FILE}"
