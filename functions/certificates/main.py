"""Job function, daily: a certificate for each registration marked present at a completed event.

The row is created first and the PDF second. A run that stops in between is finished by the next one.
"""
import os
import secrets
from datetime import datetime
from html import escape

from common import (
    DAY, IST, DuplicateValue, Store, confirmed_registrations, describe, log, now_ms, one_line, run,
)

LOOK_BACK = 90 * DAY  # attendance marked later than this gets no certificate
MAX_FAILURES_IN_A_ROW = 3

PAGE_HTML = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Certificate</title><style>
@page {{ size: A4 landscape; margin: 0 }}
body {{ margin: 0; font-family: Georgia, "Noto Serif", "Noto Serif Tamil", serif; color: #1c2433; text-align: center }}
main {{ box-sizing: border-box; width: 297mm; height: 209mm; padding: 30mm 28mm; border: 5mm solid #1f3a68 }}
h1 {{ font-size: 34pt; font-weight: normal; margin: 0 0 14mm }}
p {{ font-size: 14pt; margin: 0 0 6mm }}
.name {{ font-size: 28pt; margin: 4mm 0 8mm }}
.event {{ font-size: 20pt }}
.code {{ font-size: 10pt; margin-top: 18mm; color: #55607a }}
</style></head><body><main>
<h1>Certificate of Participation</h1>
<p>This certifies that</p>
<p class="name">{name}</p>
<p>took part in</p>
<p class="event">{title}</p>
<p>held on {date} at RMKCET</p>
<p class="code">Certificate code: {code}</p>
</main></body></html>"""


def new_code() -> str:
    return f"RMKCET-{secrets.token_hex(16).upper()}"  # 128 random bits


def certificate_html(name, event, code) -> str:
    start, end = (datetime.fromtimestamp(event[k] / 1000, IST).strftime("%d %B %Y") for k in ("starts_at", "ends_at"))
    values = {
        "name": one_line(name), "title": one_line(event["title"]), "code": code,
        "date": start if start == end else f"{start} to {end}",
    }
    return PAGE_HTML.format(**{k: escape(v, quote=True) for k, v in values.items()})


def make_pdf(app, html) -> bytes:
    response = app.smart_browz().convert_to_pdf(
        html,
        pdf_options={"format": "A4", "landscape": True, "print_background": True},
        page_options={"javascript_enabled": False},
    )
    if not response.content.startswith(b"%PDF"):
        raise ValueError("SmartBrowz did not return a PDF")
    return response.content


def ensure_row(store, reg, existing) -> dict:
    """The one certificate row for this registration. The unique registration_code settles any race."""
    row = existing.get(reg["registration_code"])
    if row:
        return row
    values = {
        "certificate_code": new_code(), "registration_code": reg["registration_code"], "user_id": reg["user_id"],
        "event_id": reg["event_id"], "status": "pending",
    }
    try:
        return {**values, "object_key": None, "id": store.insert("Certificates", values)}
    except DuplicateValue:
        row = store.one("Certificates", [("registration_code", "=", reg["registration_code"])])
        if row is None:
            raise
        return row


def work(app, now, bucket_name, has_time) -> bool:
    store = Store(app)
    issued = waiting = failures = in_a_row = 0
    if not bucket_name:
        log.warning("STRATUS_BUCKET is not set: certificates stay pending")
    events = store.find("Events", [
        ("publication_status", "in", ["published", "archived"]), ("cancelled", "=", False),
        ("certificate_enabled", "=", True), ("ends_at", "<=", now), ("ends_at", ">", now - LOOK_BACK),
    ])
    for event in events:
        by_event = [("event_id", "=", event["id"])]
        present = {r["registration_code"] for r in store.pages("Attendance", [*by_event, ("status", "=", "present")])}
        existing = {r["registration_code"]: r for r in store.pages("Certificates", by_event)}
        due = [
            r for r in confirmed_registrations(store, event["id"]) if r["registration_code"] in present
            and not (existing.get(r["registration_code"]) or {}).get("object_key")
        ]
        names = {p["user_id"]: p["full_name"] for p in store.find_in("UserProfiles", "user_id", {r["user_id"] for r in due})}
        for reg in due:
            if not has_time():
                log.info("certificates stopped for time issued=%s", issued)
                return False
            try:
                row = ensure_row(store, reg, existing)
                if row["object_key"]:
                    continue
                name = one_line(names.get(reg["user_id"]))
                if not bucket_name or not name:
                    waiting += 1
                    continue
                key = f"certificates/{event['id']}/{row['certificate_code']}.pdf"
                pdf = make_pdf(app, certificate_html(name, event, row["certificate_code"]))
                saved = app.stratus().bucket(bucket_name).put_object(
                    key, pdf, {"overwrite": "true", "content_type": "application/pdf"}
                )
                if saved is not True:
                    raise ValueError("Stratus did not confirm the upload")
                store.update("Certificates", row["id"], {"object_key": key, "status": "issued", "issued_at": now})
                issued, in_a_row = issued + 1, 0
            except Exception as err:
                failures, in_a_row = failures + 1, in_a_row + 1
                log.error("certificate failed event=%s %s", event["id"], describe(err))
                if in_a_row >= MAX_FAILURES_IN_A_ROW:
                    log.error("certificates stopped after %s failures in a row", in_a_row)
                    return False
    log.info("certificates issued=%s waiting=%s failures=%s", issued, waiting, failures)
    return failures == 0


def handler(job_request, context):
    run(context, lambda app, has_time: work(app, now_ms(), (os.getenv("STRATUS_BUCKET") or "").strip(), has_time))
