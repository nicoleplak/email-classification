"""The Qualco request file (qc_file_template): the requests to file, as an Excel batch for Qualco.

One row per request, with its email attached as .eml:

    REQ_REFERENCE_NO         Y  LLM01<yyyymmdd><seq>, one per request (inputs/qualco_batch.json "reference")
    REQT_DESC                Y  the request type's description (inputs/qualco_requests.json)
    REQ_COMMENT              N  category and email id, for tracing back
    REQ_STATUS_DESC          Y  Καταχώρηση Αιτήματος, or Συλλογή Δικαιολογητικών when the reply asks for documents
    VEND_INTCODE             Y  the SPV code of the account (registry PRTFL_CD, else spvmapping.csv SPVCODE)
    CUST_CIF                 Y  the customer code, 8 digits (registry CST_UNQ_CD of the account's owner)
    CASE_ACCOUNT_FOR_SEARCH  C  the account the request is filed on
    ATCH_FILE_NAME           C  the email itself as a file: <subject>.eml (the original as received, attachments inside)
    ATCH_TYPE                C  Ασφαλιστήριο συμβόλαιο / Εξουσιοδότηση when one of its attachments is one, else N/A
    ATCH_STORED_FILE_NAME    C  the email's unique name in the batch: <reference>.eml

Which requests: emails handled automatically (route AUTO, the rules' requests) and reviewed emails (the
reviewer's final requests), with a customer, an account and no caveat. A request goes out once: the ledger
(runs collection, ``qc-<case id>``) remembers it by code and account, so a later change of the review sends
only what is new. A request missing a mandatory value is listed on the sheet «Εξαιρέσεις» instead, and tried
again next time.

Files: gold/qualco/<yyyy>/<mm>/<dd>/qc_requests_<stamp>.xlsx and gold/qualco/<yyyy>/<mm>/<dd>/attachments/<stored name>.
"""

from __future__ import annotations

import io
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from core.action_rules import code_name

log = logging.getLogger(__name__)
CONFIG = json.loads((Path(__file__).resolve().parents[1] / "inputs" / "qualco_batch.json").read_text(encoding="utf-8"))
PREFIX = "gold/qualco"


def _safe(name: str) -> str:
    stem = re.sub(r"[^\w.\-]+", "_", name or "attachment", flags=re.UNICODE).strip("._") or "attachment"
    return stem[-100:]


def requests_of(case: dict) -> list[dict]:
    """The requests of an email that can be filed: reviewed → the reviewer's; automatic → the rules'."""
    u = case.get("understanding") or {}
    if case.get("status") == "REVIEWED" and "REVIEWED" in CONFIG["routes"]:
        actions = case.get("finalActions") or []
    elif case.get("status") == "CLASSIFIED" and case.get("route") == "AUTO" and "AUTO" in CONFIG["routes"]:
        actions = u.get("actions") or []
    else:
        return []
    return [a for a in actions if a.get("do") == "request" and (a.get("code") or a.get("codes")) and not a.get("caveat")]


def _status(case: dict) -> str:
    actions = (case.get("finalActions") if case.get("status") == "REVIEWED" else None) or \
        (case.get("understanding") or {}).get("actions") or []
    collect = any(a.get("template") in CONFIG["collect_templates"] for a in actions)
    return CONFIG["statuses"]["collect" if collect else "default"]


def _spv_code(account: dict | None, spv: str | None) -> str:
    if account and str(account.get("spvCode") or "").strip():
        return str(account["spvCode"]).strip()
    if spv:
        from core.banks import _phrase, spv_rows

        for row in spv_rows():
            if row["code"] and _phrase(row["name"]) == _phrase(spv):
                return row["code"]
    return ""


def _cif(u: dict, tax_id: str | None) -> str:
    customer = next((c for c in u.get("customers") or [] if c.get("taxId") == tax_id and c.get("status") == "confirmed"), None)
    code = str(((customer or {}).get("customerCodes") or [""])[0]).strip()
    return code.zfill(CONFIG["cif_digits"]) if code.isdigit() else code


def _attachment_type(action: dict, summaries: dict) -> str:
    """One type for the email: of the types the template knows, the one found among its attachments, the one that
    goes with the request's category first (an authorization for Εξουσιοδοτήσεις); N/A when none was found."""
    found = [CONFIG["attachment_types"][s.get("document_type")] for s in summaries.values()
             if s.get("document_type") in CONFIG["attachment_types"] and s.get("relevance") != "irrelevant"]
    if not found:
        return CONFIG["attachment_type_other"]
    category = (action.get("category") or "").lower()
    for kind in found:
        if kind.lower()[:8] in category or category[:8] in kind.lower():
            return kind
    return found[0]


def build(store, read_message: Callable[[dict], dict | None], *, date: str, start_seq: int = 0
          ) -> tuple[list[dict], list[dict], list[tuple[str, str]], dict[str, list[dict]]]:
    """(rows, exceptions, emails to attach as (message, stored name), new ledger entries per case)."""
    summaries_of = lambda case: {a.get("filename"): a for a in  # noqa: E731
                                 (((case.get("payload") or {}).get("records") or [{}])[0].get("attachment_summaries") or [])}
    rows, exceptions, copies, ledger = [], [], [], {}
    seq = start_seq
    light = store.all("cases", ["id", "status", "route"])
    for item in light:
        if item.get("status") not in ("CLASSIFIED", "REVIEWED"):
            continue
        case = store.get("cases", item["id"])
        wanted = requests_of(case or {})
        if not wanted:
            continue
        done = {r["key"] for r in (store.get("runs", f"qc-{case['id']}") or {}).get("requests", [])}
        u = case.get("understanding") or {}
        accounts = {a["account"]: a for a in (u.get("customerFacts") or {}).get("accounts") or []}
        message = None
        for action in wanted:
            code = str(action.get("code") or action["codes"][0])
            account_no = str(action.get("account") or "")
            key = f"{code}|{account_no}"
            if key in done:
                continue
            account = accounts.get(account_no)
            values = {
                "REQT_DESC": action.get("codeName") or code_name(code),
                "REQ_COMMENT": f"{action.get('category') or case.get('finalCategory') or case.get('modelCategory') or ''} · email {case['id']}",
                "REQ_STATUS_DESC": _status(case),
                "VEND_INTCODE": _spv_code(account, action.get("spv")),
                "CUST_CIF": _cif(u, (account or {}).get("taxId")),
                "CASE_ACCOUNT_FOR_SEARCH": account_no,
            }
            missing = ([] if account_no else ["CASE_ACCOUNT_FOR_SEARCH"]) + [
                name for name, flag in CONFIG["columns"] if flag == "Y" and name != "REQ_REFERENCE_NO" and not values.get(name)]
            if missing:
                exceptions.append({"case_id": case["id"], "code": code, "account": account_no, "missing": ", ".join(missing)})
                continue
            seq += 1
            ref = CONFIG["reference"].format(date=date, seq=seq)
            if message is None:
                message = read_message(case) or {}
            # The attachment is the whole email as it arrived, as .eml with its own attachments inside. An email
            # imported from Outlook (.msg only) is rebuilt as .eml from what was stored (core.eml).
            if not message:
                rows.append({"REQ_REFERENCE_NO": ref, **values})
            else:
                name = f"{_safe(message.get('subject') or case.get('subject') or 'email')[:80]}.eml"
                stored = f"{ref}.eml"
                rows.append({"REQ_REFERENCE_NO": ref, **values, "ATCH_FILE_NAME": name,
                             "ATCH_TYPE": _attachment_type(action, summaries_of(case)), "ATCH_STORED_FILE_NAME": stored})
                copies.append((message, stored))
            ledger.setdefault(case["id"], []).append({"key": key, "ref": ref})
    return rows, exceptions, copies, ledger


def workbook(rows: list[dict], exceptions: list[dict]) -> bytes:
    """Row 1 the column names, then the requests; text cells only. The Y/C/N flags of the template are not written
    (they only decide which values are mandatory, see the sheet «Εξαιρέσεις»)."""
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "Sheet1"
    names = [name for name, _ in CONFIG["columns"]]
    sheet.append(names)
    for row in rows:
        sheet.append([str(row.get(name) or "") for name in names])
    for column in sheet.columns:
        for cell in column:
            cell.number_format = "@"  # keeps 00, 01 and 8-digit codes as written
        sheet.column_dimensions[column[0].column_letter].width = 26
    if exceptions:
        other = book.create_sheet("Εξαιρέσεις")
        other.append(["ID email", "Κωδικός αιτήματος", "Λογαριασμός", "Λείπει"])
        for e in exceptions:
            other.append([e["case_id"], e["code"], e["account"], e["missing"]])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def export(store, read_message: Callable[[dict], dict | None], download: Callable[[str], bytes],
           upload: Callable[[str, bytes], None], *, now_fn: Callable[[], datetime] | None = None,
           keep_ledger: bool = True) -> dict[str, Any]:
    """Write today's batch of new requests (and their attachments). Returns a summary."""
    now = (now_fn or (lambda: datetime.now(timezone.utc)))()
    date, stamp, folder = now.strftime("%Y%m%d"), now.strftime("%Y%m%dT%H%M%SZ"), f"{PREFIX}/{now:%Y/%m/%d}"
    counter_id = f"qc-seq-{date}"
    counter = store.get("runs", counter_id) or {"id": counter_id, "last": 0}
    rows, exceptions, copies, ledger = build(store, read_message, date=date, start_seq=int(counter.get("last") or 0))
    summary = {"at": stamp, "requests": sum(len(v) for v in ledger.values()), "rows": len(rows),
               "exceptions": len(exceptions), "file": None}
    # Emails classified but not reviewed yet: their requests go out once a reviewer saves them.
    light = store.all("cases", ["status", "route"])
    summary["waitingReview"] = sum(1 for c in light if c.get("status") == "CLASSIFIED" and c.get("route") != "AUTO")
    summary["automatic"] = sum(1 for c in light if c.get("status") == "CLASSIFIED" and c.get("route") == "AUTO")
    summary["reviewed"] = sum(1 for c in light if c.get("status") == "REVIEWED")
    # Every run leaves its summary, so an empty batch is visible too (no requests = no Excel file).
    upload(f"{PREFIX}/_runs/{stamp}.json", json.dumps(summary, ensure_ascii=False, indent=1).encode("utf-8"))
    if not rows and not exceptions:
        return summary
    from core.eml import build_eml

    for message, stored in copies:
        original = message.get("eml_blob_path")
        upload(f"{folder}/attachments/{stored}", download(original) if original else build_eml(message, download))
    summary["file"] = f"{folder}/qc_requests_{stamp}.xlsx"
    upload(summary["file"], workbook(rows, exceptions))
    if keep_ledger:
        for case_id, entries in ledger.items():
            doc = store.get("runs", f"qc-{case_id}") or {"id": f"qc-{case_id}", "requests": []}
            doc["requests"] = [*doc["requests"], *[{**e, "file": summary["file"], "at": stamp} for e in entries]]
            store.upsert("runs", doc)
        store.upsert("runs", {**counter, "last": int(counter.get("last") or 0) + summary["requests"]})
    log.info("Qualco batch: %s", summary)
    return summary
