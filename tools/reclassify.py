"""Send emails back to be classified again (status «Δεν έχει ταξινομηθεί»); the next `python -m main` classifies them
with the current code and rules. Nothing is deleted: the emails, their attachments and the data table's reviewer
rows stay; the history records the step.

    python tools/reclassify.py --case 20261119T101624Z_543dc023            # one email (repeat --case for more)
    python tools/reclassify.py --unread-attachments                        # every email with an attachment not read
    python tools/reclassify.py --all                                       # every classified email
    python tools/reclassify.py --all --dry-run                             # only list what would be sent back

Reviewed emails are left alone unless --include-reviewed is given (their review would be replaced).
Reads LOCAL_STORE_DIR / CASE_STORE from .env, like the classifier.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "AI_email_classifier"))

if os.getenv("CI", "").strip().lower() not in {"1", "true", "yes"}:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        pass

# What the classifier sets; cleared so the email looks as it did when it arrived.
RESULT_FIELDS = ("route", "routeReasons", "modelCategory", "confidence", "votes", "finalCategory", "autoCategories",
                 "otherCategories", "classifiedAt", "classifierRun", "classifiedBy", "error", "payload", "understanding",
                 "markers")
REVIEW_FIELDS = ("reviewedBy", "reviewedAt", "reviewComment", "finalActions", "noMatch", "reviewOutcome", "actionsOutcome")


def unread(case: dict) -> bool:
    records = (case.get("payload") or {}).get("records") or [{}]
    return any(r.get("status") not in (None, "ANALYZED") for r in records[0].get("attachment_records") or [])


def requeue(store, case: dict, include_reviewed: bool, now: str) -> bool:
    from data.case_store import Conflict

    if case.get("status") == "REVIEWED" and not include_reviewed:
        return False
    drop = RESULT_FIELDS + (REVIEW_FIELDS if include_reviewed else ())
    updated = {k: v for k, v in case.items() if k not in drop}
    updated.update(status="RECEIVED", updatedAt=now)
    try:
        store.replace("cases", updated)
    except Conflict:
        return False
    store.create("audit", {"id": uuid.uuid4().hex, "caseId": case["id"], "at": now, "by": "tool", "byName": "reclassify.py",
                           "action": "rerouted", "before": {"status": case.get("status"), "route": case.get("route"),
                                                            "category": case.get("modelCategory")},
                           "after": {"status": "RECEIVED", "reason": "sent back to be classified again"}})
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case", action="append", default=[], help="email id (repeat for more)")
    parser.add_argument("--unread-attachments", action="store_true", help="every email with an attachment that was not read")
    parser.add_argument("--all", action="store_true", help="every classified email")
    parser.add_argument("--include-reviewed", action="store_true", help="also reviewed emails (their review is replaced)")
    parser.add_argument("--dry-run", action="store_true", help="only list what would be sent back")
    args = parser.parse_args()
    if not (args.case or args.unread_attachments or args.all):
        parser.error("say which emails: --case <id>, --unread-attachments or --all")

    from data.case_store import open_store

    store = open_store()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.case:
        cases = [c for c in (store.get("cases", i) for i in args.case) if c]
        missing = set(args.case) - {c["id"] for c in cases}
        for case_id in sorted(missing):
            print(f"  not found: {case_id}")
    else:
        cases = [store.get("cases", c["id"]) for c in store.all("cases", ["id", "status"])
                 if c.get("status") in ("CLASSIFIED", "REVIEWED")]
        if args.unread_attachments:
            cases = [c for c in cases if c and unread(c)]
    sent = skipped = 0
    for case in cases:
        if args.dry_run:
            print(f"  would send back: {case['id']}  ({case.get('status')}, {case.get('modelCategory') or '—'})")
            continue
        if requeue(store, case, args.include_reviewed, now):
            sent += 1
        else:
            skipped += 1
            print(f"  left as is: {case['id']} ({'reviewed' if case.get('status') == 'REVIEWED' else 'changed meanwhile'})")
    if not args.dry_run:
        print(f"Sent back {sent} email(s){f', left {skipped}' if skipped else ''}. Now classify them: "
              "cd AI_email_classifier; python -m main; cd ..")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
