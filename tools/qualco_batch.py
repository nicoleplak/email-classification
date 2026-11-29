"""Build the Qualco request file by hand (the job builds it after each run when QUALCO_BATCH_ENABLED=true).

    python tools/qualco_batch.py                     # new requests → gold/qualco/yyyy/mm/dd/ (LOCAL_BLOB_DIR or Azure)
    python tools/qualco_batch.py --out C:\\emclf-data\\qc   # to a folder; nothing is marked as sent

Reads LOCAL_STORE_DIR / CASE_STORE and LOCAL_BLOB_DIR from .env, like the classifier. Only --out leaves the requests
unmarked, so they still go in the next real batch.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "AI_email_classifier"))

if os.getenv("CI", "").strip().lower() not in {"1", "true", "yes"}:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", help="write the file and attachments to this folder; requests are not marked as sent")
    args = parser.parse_args()

    from core import qualco_batch
    from core.run_classifier import email_id, unwrap_run
    from data import blob_output
    from data.case_store import open_store

    runs: dict[str, dict] = {}

    def read_message(case: dict) -> dict | None:
        name = case["sourceRefs"]["runFile"]
        if name not in runs:
            messages, _ = unwrap_run(json.loads(blob_output.download(name)))
            runs[name] = {email_id(m): m for m in messages}
        return runs[name].get(case["id"])

    upload = blob_output.upload_bytes
    if args.out:
        folder = Path(args.out)

        def upload(name: str, data: bytes) -> None:  # noqa: F811
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    summary = qualco_batch.export(open_store(), read_message, blob_output.download, upload, keep_ledger=not args.out)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
