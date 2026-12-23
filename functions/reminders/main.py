"""Job function, hourly: event reminders, registration-closing reminders and email retries.

Each reminder has a unique key, so running twice repeats nothing. A late run still catches up,
because it looks at everything due in the next 24 hours rather than at an exact time.
"""
import json

from common import (
    DAY, MAX_ATTEMPTS, MINUTE, Notifier, Store, add_time, confirmed_registrations, describe, format_time, log, mail_sender,
    now_ms, one_line, run, told_time, when_line,
)

REMINDER, CLOSING = "event_reminder", "registration_closing"
SETTLE = 10 * MINUTE  # leave newer notifications to the function that is sending them
RETRY_FOR = 2 * DAY  # older emails would only confuse


def upcoming(store, field, now):
    return store.find("Events", [
        ("publication_status", "=", "published"), ("cancelled", "=", False), (field, ">", now), (field, "<=", now + DAY),
    ])


def event_reminders(store, notifier, event) -> list[dict]:
    created = []
    venue = f"\nWhere: {one_line(event['venue'])}" if event["venue"] else ""
    for reg in confirmed_registrations(store, event["id"]):
        if reg["created_at"] > event["starts_at"] - DAY:
            continue  # registered within the last day: the confirmation just told them
        created.append(notifier.create(
            reg["user_id"], REMINDER, f"Reminder: {event['title']}",
            f"{one_line(event['title'])} starts soon.\n{when_line(event)}{venue}\n"
            f"Registration code: {reg['registration_code']}",
            event["id"], f"{REMINDER}:{event['id']}:{event['starts_at']}:{reg['user_id']}",
        ))
    return [row for row in created if row]


def eligible_filter(eligibility: str | None) -> list | None:
    """Turn the eligibility JSON into profile filters. Empty lists mean everyone. None means it can't be read."""
    try:
        rules = json.loads(eligibility) if eligibility else {}
        departments = [int(d) for d in rules.get("departmentIds") or []]
        years = [int(y) for y in rules.get("years") or []]
    except (ValueError, TypeError, AttributeError):
        return None
    return [(c, "in", v) for c, v in (("department_id", departments), ("study_year", years)) if v]


def closing_reminders(store, notifier, event) -> None:
    """In-app only: tell eligible students without a registration that it closes within a day."""
    if event["reg_closes_at"] - event["reg_opens_at"] < 2 * DAY or event["starts_at"] <= event["reg_opens_at"]:
        return  # a short window needs no second notice
    where = eligible_filter(event["eligibility"])
    if where is None:
        log.warning("eligibility unreadable event=%s", event["id"])
        return
    taken = {r["user_id"] for r in confirmed_registrations(store, event["id"])}
    if len(taken) >= event["capacity"]:
        return
    for profile in store.pages("UserProfiles", where):
        if profile["user_id"] not in taken:
            notifier.create(
                profile["user_id"], CLOSING, f"Closing soon: {event['title']}",
                f"Registration for {one_line(event['title'])} closes on {format_time(event['reg_closes_at'])}.",
                event["id"], f"{CLOSING}:{event['id']}:{event['reg_closes_at']}:{profile['user_id']}", False,
            )


def out_of_date(row, event, now) -> bool:
    if now - row["created_at"] > RETRY_FOR:
        return True
    if event is None:
        return row["event_id"] is not None
    kind = row["kind"]
    return (
        event["ends_at"] <= now
        or (event["cancelled"] and kind not in ("event_cancelled", "registration_cancelled"))
        or (told_time(row) or when_line(event)) != when_line(event)  # the time has changed since
        or (kind == REMINDER and event["starts_at"] <= now)
        or (kind == "event_submitted" and event["publication_status"] != "pending_approval")
    )


def fill_times(store, now) -> None:
    """Complete recent confirmations that never state the time, in case their signal was missed."""
    rows = [r for r in store.pages("Notifications", [("kind", "=", "registration_confirmed"), ("created_at", ">", now - DAY)])
            if told_time(r) is None and r["event_id"]]
    events = {e["id"]: e for e in store.find_in("Events", "id", {r["event_id"] for r in rows})}
    for row in rows:
        event = events.get(str(row["event_id"]))
        if event and not event["cancelled"]:
            add_time(store, row, event)


def retry_emails(store, notifier, now, has_time) -> int:
    if not notifier.sender:
        return 0
    rows = [
        r for r in store.pages("Notifications", [
            ("delivery_status", "in", ["pending", "failed"]), ("attempts", "<", MAX_ATTEMPTS),
        ]) if now - r["created_at"] > SETTLE
    ]
    events = {e["id"]: e for e in store.find_in("Events", "id", {r["event_id"] for r in rows if r["event_id"]})}
    current = []
    for row in rows:
        if out_of_date(row, events.get(str(row["event_id"])), now):
            store.update("Notifications", row["id"], {"delivery_status": "expired"})
        else:
            current.append(row)
    return notifier.deliver_all(current, has_time)


def work(app, now, sender, has_time) -> bool:
    store = Store(app)
    notifier = Notifier(app, store, sender, now)
    ok, sent = True, 0

    def step(name, call):
        nonlocal ok
        if not has_time():
            ok = False
            return None
        try:
            return call()
        except Exception as err:
            log.error("%s failed %s", name, describe(err))
            ok = False
            return None

    step("fill times", lambda: fill_times(store, now))
    for event in step("list upcoming", lambda: upcoming(store, "starts_at", now)) or []:
        rows = step(f"reminders event={event['id']}", lambda: event_reminders(store, notifier, event)) or []
        sent += step("reminder emails", lambda: notifier.deliver_all(rows, has_time)) or 0
    for event in step("list closing", lambda: upcoming(store, "reg_closes_at", now)) or []:
        step(f"closing event={event['id']}", lambda: closing_reminders(store, notifier, event))
    retried = step("retry", lambda: retry_emails(store, notifier, now, has_time)) or 0
    log.info("reminders emails=%s retried=%s ok=%s", sent, retried, ok)
    return ok


def handler(job_request, context):
    run(context, lambda app, has_time: work(app, now_ms(), mail_sender(), has_time))
