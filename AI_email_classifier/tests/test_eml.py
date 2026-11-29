"""An email rebuilt as .eml from what was stored: headers, both bodies, attachments, inline images."""

import email
from email import policy

from core.eml import build_eml

MESSAGE = {
    "subject": "Βεβαίωση οφειλής", "internetMessageId": "<m1@example.test>", "receivedDateTime": "2026-11-20T08:00:00Z",
    "from": {"emailAddress": {"name": "Πελάτης", "address": "c@example.test"}},
    "toRecipients": [{"emailAddress": {"name": "Info", "address": "info@example.test"}}],
    "ccRecipients": [{"emailAddress": {"name": "", "address": "lawyer@example.org"}}],
    "body": {"contentType": "html", "content": "<p>Καλημέρα <img src='cid:logo1'></p>"}, "body_clean": "Καλημέρα",
    "attachments": [
        {"name": "αίτηση.pdf", "contentType": "application/pdf", "blob_name": "att/1"},
        {"name": "logo.png", "contentType": "image/png", "blob_name": "att/2", "isInline": True, "contentId": "<logo1>"},
        {"name": "σημείωση.txt", "contentType": "text/plain", "blob_name": "att/3"},
    ],
}


def test_an_email_is_rebuilt_as_a_standard_eml():
    stored = {"att/1": b"%PDF-1.4", "att/2": b"\x89PNG", "att/3": "Σημείωση".encode()}
    parsed = email.message_from_bytes(build_eml(MESSAGE, stored.__getitem__), policy=policy.default)
    assert (parsed["Subject"], parsed["Message-ID"]) == ("Βεβαίωση οφειλής", "<m1@example.test>")
    assert parsed["From"].addresses[0].addr_spec == "c@example.test" and "lawyer@example.org" in parsed["Cc"]
    assert parsed.get_body(("plain",)).get_content().strip() == "Καλημέρα"
    assert "cid:logo1" in parsed.get_body(("html",)).get_content()
    parts = {p.get_filename(): p for p in parsed.walk() if p.get_filename()}
    assert parts["αίτηση.pdf"].get_payload(decode=True) == b"%PDF-1.4"
    assert parts["logo.png"]["Content-ID"] == "<logo1>" and parts["logo.png"].get_content_disposition() == "inline"
    assert parts["σημείωση.txt"].get_payload(decode=True) == "Σημείωση".encode()
