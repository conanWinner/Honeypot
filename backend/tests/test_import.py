from pathlib import Path

from scripts.import_public_datasets import parse_huggingface_csv, parse_kaggle_jsonl


def test_parsers_keep_both_labels(tmp_path: Path):
    csv_path = tmp_path / "full_dataset.csv"
    csv_path.write_text(
        "message_id,date,message,label\n1,2026-01-01,Tài khoản bị khóa bấm link,1\n2,2026-01-01,Mã OTP của bạn là 123456,0\n3,2026-01-01,,1\n",
        encoding="utf-8",
    )
    rows = parse_huggingface_csv(csv_path)
    assert [(r["external_id"], r["label"]) for r in rows] == [("1", "1"), ("2", "0")]
    jsonl = tmp_path / "pool.jsonl"
    jsonl.write_text('{"id": 1, "text": "Chuyển tiền gấp", "y": 1}\n{"id": 2, "text": "Hẹn họp lớp", "y": 0}\n', encoding="utf-8")
    assert [r["label"] for r in parse_kaggle_jsonl(jsonl)] == ["1", "0"]
