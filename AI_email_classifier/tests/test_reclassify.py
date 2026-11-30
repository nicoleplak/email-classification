"""tools/reclassify.py: an email goes back to «not classified», keeping the email itself; reviews are kept unless asked."""

import importlib.util
from pathlib import Path

from data.case_store import LocalStore

spec = importlib.util.spec_from_file_location("reclassify", Path(__file__).resolve().parents[2] / "tools" / "reclassify.py")
reclassify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reclassify)


def test_requeue_clears_the_result_and_keeps_reviews_unless_asked(tmp_path):
    store = LocalStore(tmp_path)
    base = {"subject": "Θέμα", "sourceRefs": {"runFile": "bronze/r/emails.json"}, "route": "REVIEW", "modelCategory": "X",
            "payload": {"records": [{"attachment_records": [{"status": "EXTRACTION_FAILED"}]}]}}
    store.create("cases", {"id": "a", "status": "CLASSIFIED", **base})
    store.create("cases", {"id": "b", "status": "REVIEWED", "reviewedBy": {"name": "Ε"}, **base})
    assert reclassify.unread(store.get("cases", "a"))
    assert reclassify.requeue(store, store.get("cases", "a"), False, "2026-11-30T10:00:00Z")
    a = store.get("cases", "a")
    assert a["status"] == "RECEIVED" and "route" not in a and "payload" not in a and a["sourceRefs"] and a["subject"] == "Θέμα"
    assert not reclassify.requeue(store, store.get("cases", "b"), False, "t")  # reviewed: left alone
    assert reclassify.requeue(store, store.get("cases", "b"), True, "t") and "reviewedBy" not in store.get("cases", "b")
    assert [e["action"] for e in store.find("audit", "caseId", "a")] == ["rerouted"]
