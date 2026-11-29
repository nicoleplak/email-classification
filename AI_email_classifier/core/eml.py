"""An email as a standard .eml file, rebuilt from what was stored when it arrived (Graph-shaped message +
its attachments in blob storage). Used for emails whose original is an Outlook .msg (imported by hand), so
every email can leave the system as .eml. Standard library only.
"""

from __future__ import annotations

from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from typing import Any, Callable


def _addresses(people: list[dict] | None) -> str:
    out = []
    for person in people or []:
        address = (person or {}).get("emailAddress") or {}
        if address.get("address"):
            out.append(formataddr((address.get("name") or "", address["address"])))
    return ", ".join(out)


def _date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return format_datetime(datetime.fromisoformat(str(value).replace("Z", "+00:00")))
    except ValueError:
        return None


def build_eml(message: dict[str, Any], download: Callable[[str], bytes]) -> bytes:
    """Headers, the text and HTML body, and every stored attachment (inline images keep their Content-ID)."""
    eml = EmailMessage()
    sender = (message.get("from") or {}).get("emailAddress") or {}
    if sender.get("address"):
        eml["From"] = formataddr((sender.get("name") or "", sender["address"]))
    for header, field in (("To", "toRecipients"), ("Cc", "ccRecipients")):
        value = _addresses(message.get(field))
        if value:
            eml[header] = value
    eml["Subject"] = message.get("subject") or ""
    date = _date(message.get("sentDateTime") or message.get("receivedDateTime"))
    if date:
        eml["Date"] = date
    if message.get("internetMessageId"):
        eml["Message-ID"] = message["internetMessageId"]
    body = message.get("body") or {}
    html = body.get("content") if isinstance(body, dict) and (body.get("contentType") or "html").lower() == "html" else None
    text = message.get("body_clean") or (body.get("body_clean") if isinstance(body, dict) else None) or ""
    eml.set_content(text or " ")
    if html:
        eml.add_alternative(html, subtype="html")
    for item in message.get("attachments") or []:
        if not item.get("blob_name"):
            continue
        maintype, _, subtype = (item.get("contentType") or "application/octet-stream").partition("/")
        eml.add_attachment(download(item["blob_name"]), maintype=maintype or "application",
                           subtype=subtype or "octet-stream", filename=item.get("name") or "attachment",
                           disposition="inline" if item.get("isInline") else "attachment")
        if item.get("contentId"):
            part = eml.get_payload()[-1]
            part["Content-ID"] = f"<{str(item['contentId']).strip('<>')}>"
    return eml.as_bytes()
