"""Pre-deploy Schema Registry compatibility check for every v2 contract (CI-registration arm).

For each payload (dto, entity), compatibility mode (BACKWARD, FULL) and V1b change, registers the v1
schema in a temporary subject, asks SR whether the v2 schema is compatible with it, and deletes the
subject again. This is what a CI pipeline with `register_missing_schemas=false` would check before
deploying the v2 producer. The experiment subject `pegawai.events-value` is not touched.

Output: results/analysis/compat.csv (payload, change, mode, compatible, messages).
Usage:  ../.venv/bin/python compat_check.py
"""

from __future__ import annotations

import csv

from common import ROOT, load_config, log
from run import avro_schema_body, reset_sr, sr_check, sr_register

PAYLOADS = ("dto", "entity")
MODES = ("BACKWARD", "FULL")
CHANGES = ("rename-field", "drop-field", "add-required", "change-type", "change-meaning")


def main() -> None:
    url = load_config()["endpoints"]["schema_registry"]
    rows = []
    for payload in PAYLOADS:
        for mode in MODES:
            subject = f"compat-check-{payload}-{mode.lower()}"
            reset_sr(url, subject, mode)
            sr_register(url, subject, avro_schema_body(payload, "v1"))
            for change in CHANGES:
                res = sr_check(url, subject, avro_schema_body(payload, f"v2-{change}"))
                rows.append({"payload": payload, "change": f"b-{change}", "mode": mode,
                             "compatible": res["is_compatible"],
                             "messages": " | ".join(res.get("messages", []))})
                log("compat", **{k: rows[-1][k] for k in ("payload", "change", "mode", "compatible")})
            reset_sr(url, subject, None)
    out = ROOT / "results" / "analysis" / "compat.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {out} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
