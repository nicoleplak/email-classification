"""The Qualco request file: template layout, one row per request and attachment, each request once."""

import io

import openpyxl

from core import qualco_batch
from data.case_store import LocalStore

MESSAGE = {"subject": "Εξουσιοδότηση: δικηγόρος", "eml_blob_path": "messages/x/message.eml", "attachments": [
    {"name": "Εξουσιοδότηση δικηγόρου.pdf", "blob_name": "att/1.pdf"},
    {"name": "logo.png", "blob_name": "att/logo.png", "isInline": True},  # inline images are not attachments
    {"name": "ασφαλιστήριο.pdf", "blob_name": "att/2.pdf"},
]}


def auto_case(case_id, actions, **extra):
    return {
        "id": case_id, "status": "CLASSIFIED", "route": "AUTO", "modelCategory": "Εξουσιοδοτήσεις",
        "payload": {"records": [{"attachment_summaries": [
            {"filename": "Εξουσιοδότηση δικηγόρου.pdf", "document_type": "Εξουσιοδότηση / πληρεξούσιο"},
            {"filename": "ασφαλιστήριο.pdf", "document_type": "Ασφαλιστήριο"}]}]},
        "understanding": {
            "customers": [{"taxId": "094014298", "status": "confirmed", "customerCodes": ["123456"]}],
            "customerFacts": {"accounts": [{"account": "4000000000001", "spv": "SPV A", "spvCode": "F073", "taxId": "094014298"}]},
            "actions": actions},
        **extra,
    }


REQUEST = {"do": "request", "category": "Εξουσιοδοτήσεις", "code": "45", "account": "4000000000001", "spv": "SPV A"}


def run(store, when):
    from datetime import datetime, timezone

    files = {}
    summary = qualco_batch.export(store, lambda case: MESSAGE, lambda name: b"bytes of " + name.encode(), files.__setitem__,
                                  now_fn=lambda: datetime.fromisoformat(when).replace(tzinfo=timezone.utc))
    return summary, files


def test_requests_become_rows_in_the_template_layout_with_unique_attachment_names(tmp_path):
    store = LocalStore(tmp_path)
    store.create("cases", auto_case("a", [REQUEST, {"do": "activity", "code": "6377"}, {"do": "reply", "template": "received"}]))
    store.create("cases", auto_case("b", [{**REQUEST, "account": None, "caveat": "account_not_identified"}]))  # not fileable
    store.create("cases", auto_case("c", [{**REQUEST, "account": "9999"}], route="REVIEW"))  # not reviewed yet
    summary, files = run(store, "2026-11-29T10:00:00")
    assert (summary["requests"], summary["rows"]) == (1, 1)  # one row per request: the email is the attachment
    sheet = openpyxl.load_workbook(io.BytesIO(files[summary["file"]]))["Sheet1"]
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0] == ("Y", "Y", "N", "Y", "Y", "Y", "C", "C", "C", "C")
    assert rows[1][0] == "REQ_REFERENCE_NO" and rows[1][-1] == "ATCH_STORED_FILE_NAME"
    first = dict(zip(rows[1], rows[2]))
    assert first["REQ_REFERENCE_NO"] == "LLM202611290001"
    assert first["REQT_DESC"] == "Προσκόμιση Εξουσιοδότησης Πληρεξουσίου Δικηγόρου"
    assert (first["REQ_STATUS_DESC"], first["VEND_INTCODE"], first["CUST_CIF"]) == ("Καταχώρηση Αιτήματος", "F073", "00123456")
    assert (first["CASE_ACCOUNT_FOR_SEARCH"], first["ATCH_TYPE"]) == ("4000000000001", "Εξουσιοδότηση")
    assert (first["ATCH_FILE_NAME"], first["ATCH_STORED_FILE_NAME"]) == ("Εξουσιοδότηση_δικηγόρος.eml", "LLM202611290001.eml")
    assert files["gold/qualco/2026/11/29/attachments/LLM202611290001.eml"] == b"bytes of messages/x/message.eml"
    # Sent once: the next batch the same day has only the new request, with the next number.
    store.create("cases", auto_case("d", [{**REQUEST, "code": "62"}, {"do": "reply", "template": "need_more_info"}]))
    summary, files = run(store, "2026-11-29T14:00:00")
    rows = list(openpyxl.load_workbook(io.BytesIO(files[summary["file"]]))["Sheet1"].iter_rows(values_only=True))
    assert summary["requests"] == 1 and rows[2][0] == "LLM202611290002"
    assert rows[2][8] == "Εξουσιοδότηση"  # both types are attached: the one that goes with the category
    assert rows[2][3] == "Συλλογή Δικαιολογητικών"  # the reply asks the customer for documents


def test_a_request_missing_a_mandatory_value_goes_to_the_exceptions_sheet(tmp_path):
    store = LocalStore(tmp_path)
    case = auto_case("a", [REQUEST])
    case["understanding"]["customerFacts"]["accounts"][0]["spvCode"] = ""
    store.create("cases", case)
    summary, files = run(store, "2026-11-29T10:00:00")
    book = openpyxl.load_workbook(io.BytesIO(files[summary["file"]]))
    assert summary["requests"] == 0 and book["Sheet1"].max_row == 2
    assert list(book["Εξαιρέσεις"].iter_rows(values_only=True))[1] == ("a", "45", "4000000000001", "VEND_INTCODE")


def test_an_email_imported_from_outlook_is_attached_as_a_rebuilt_eml(tmp_path, monkeypatch):
    monkeypatch.setitem(MESSAGE, "eml_blob_path", None)
    monkeypatch.setitem(MESSAGE, "msg_blob_path", "messages/import/x/message.msg")
    store = LocalStore(tmp_path)
    store.create("cases", auto_case("a", [REQUEST]))
    summary, files = run(store, "2026-11-29T10:00:00")
    eml = files["gold/qualco/2026/11/29/attachments/LLM202611290001.eml"]
    import email
    from email import policy

    parsed = email.message_from_bytes(eml, policy=policy.default)
    files_inside = {p.get_filename(): p.get_payload(decode=True) for p in parsed.walk() if p.get_filename()}
    assert parsed["Subject"] == "Εξουσιοδότηση: δικηγόρος"
    assert files_inside["Εξουσιοδότηση δικηγόρου.pdf"] == b"bytes of att/1.pdf"
