"""Read public Vietnamese scam datasets, keeping BOTH labels (docs/ke-hoach-agent-B.md, mục 7).

Used by eval/b_risk_eval.py to measure how B's risk level separates scam messages
from ordinary ones. Nothing is written to the database.

Sources:
- Hugging Face `trannguyenthaituan/vietnamese_sms_dataset`, file `full_dataset.csv`:
  message_id, date, message, label. The label mixes scam with advertising spam,
  so rows are kept with their raw label and the caller decides how to group them.
- Kaggle `ngovanhh/vi-fraud-bench-vi`, file `vi_fraud_pool.jsonl`: id, source, text, y (1 = scam), group.

    python scripts/import_public_datasets.py --source huggingface --download
    python scripts/import_public_datasets.py --source kaggle --path ./vi_fraud_pool.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "imports"
sys.path.insert(0, str(ROOT))


def parse_huggingface_csv(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8", newline="") as handle:
        for record in csv.DictReader(handle):
            text = (record.get("message") or record.get("text") or "").strip()
            if not text:
                continue
            rows.append(
                {
                    "external_id": record.get("message_id") or record.get("id") or "",
                    "text": text,
                    "label": str(record.get("label", "")).strip().lower(),
                    "source": "huggingface:trannguyenthaituan/vietnamese_sms_dataset",
                    "group": "",
                }
            )
    return rows


def parse_kaggle_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            text = (record.get("text") or "").strip()
            if not text:
                continue
            rows.append(
                {
                    "external_id": str(record.get("id") or ""),
                    "text": text,
                    "label": "1" if int(record.get("y", 0)) == 1 else "0",
                    "source": f"kaggle:vi-fraud-bench-vi:{record.get('source') or 'pool'}",
                    "group": str(record.get("group") or ""),
                }
            )
    return rows


def download(source: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    if source == "huggingface":
        try:
            from huggingface_hub import hf_hub_download
        except ImportError as exc:
            raise SystemExit("Cài huggingface_hub rồi chạy lại: pip install huggingface_hub") from exc
        saved = hf_hub_download(
            repo_id="trannguyenthaituan/vietnamese_sms_dataset",
            filename="full_dataset.csv",
            repo_type="dataset",
            local_dir=CACHE / "hf",
        )
        return Path(saved)
    if source == "kaggle":
        raise SystemExit(
            "Tải Kaggle bằng tài khoản của bạn, không nhúng khóa vào repo:\n"
            "  pip install kaggle && kaggle datasets download -d ngovanhh/vi-fraud-bench-vi -p .cache/imports\n"
            "Giải nén và truyền --path tới vi_fraud_pool.jsonl."
        )
    raise SystemExit(f"Nguồn không hỗ trợ: {source}")


def main() -> None:
    from collections import Counter

    parser = argparse.ArgumentParser(description="Đọc bộ dữ liệu lừa đảo công khai, giữ cả hai nhãn.")
    parser.add_argument("--source", choices=("huggingface", "kaggle"), required=True)
    parser.add_argument("--path", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    path = args.path
    if args.download:
        path = download(args.source)
    if path is None:
        raise SystemExit("Cần --path hoặc --download.")
    rows = parse_huggingface_csv(path) if args.source == "huggingface" else parse_kaggle_jsonl(path)
    print(f"{len(rows)} dòng từ {path}. Nhãn: {dict(Counter(row['label'] for row in rows))}")


if __name__ == "__main__":
    main()
