import json

import pytest
from conftest import DAY, HOUR, NOW, SENDER, always, load
from zcatalyst_sdk.exceptions import CatalystAPIError

main = load("reminders")


def go(cloud, now=NOW, sender=None, has_time=always):
    return main.work(cloud, now, sender, has_time)


def soon(cloud, **values):
    return cloud.event(starts_at=NOW + 20 * HOUR, ends_at=NOW + 22 * HOUR, reg_closes_at=NOW - HOUR, **values)


def closing(cloud, **values):
    return cloud.event(reg_closes_at=NOW + 10 * HOUR, **values)


def owed(cloud, event_id, **values):
    return cloud.add("Notifications", **{
        "dedupe_key": f"k{len(cloud.rows('Notifications'))}", "user_id": "u1", "event_id": int(event_id), "kind": "registration_confirmed", "title": "Hi",
        "body": "Body", "delivery_status": "failed", "attempts": 1, "created_at": NOW - HOUR, **values})["ROWID"]


def test_reminds_once_even_when_run_twice_or_late(cloud):
    event = soon(cloud)
    cloud.registration(event, "u1")
    cloud.registration(event, "u2", status="cancelled")
    cloud.registration(event, "u3", created_at=NOW - HOUR)  # registered today
    assert go(cloud) and go(cloud) and go(cloud, NOW + 10 * HOUR)
    assert [(r["user_id"], r["kind"]) for r in cloud.rows("Notifications")] == [("u1", "event_reminder")]


@pytest.mark.parametrize("values", [{"cancelled": True}, {"publication_status": "draft"}])
def test_no_reminder_for_events_that_are_off(cloud, values):
    cloud.registration(soon(cloud, **values), "u1")
    go(cloud)
    assert cloud.rows("Notifications") == []


def test_no_reminder_too_early_or_after_the_start(cloud):
    cloud.registration(cloud.event(), "u1")
    cloud.registration(cloud.event(starts_at=NOW - 1, ends_at=NOW + HOUR, reg_closes_at=NOW - DAY), "u2")
    go(cloud)
    assert cloud.rows("Notifications") == []


def test_closing_reminder_is_in_app_for_eligible_unregistered_students(cloud):
    event = closing(cloud, eligibility=json.dumps({"departmentIds": ["7"], "years": [2]}))
    cloud.registration(event, "u1")
    for user, department, year in [("u2", 7, 2), ("u3", 8, 2), ("u4", 7, 3)]:
        cloud.add("UserProfiles", user_id=user, email=f"{user}@rmkcet.ac.in", department_id=department, study_year=year)
    assert go(cloud, sender=SENDER) and go(cloud, sender=SENDER)
    assert [(r["user_id"], r["kind"], r["delivery_status"]) for r in cloud.rows("Notifications")] == [("u2", "registration_closing", "in_app")]
    assert cloud.mail == []


@pytest.mark.parametrize("values", [{"capacity": 0}, {"reg_opens_at": NOW - HOUR}, {"eligibility": "[oops"}])
def test_no_closing_reminder_when_full_short_or_unreadable(cloud, values):
    closing(cloud, **values)
    cloud.add("UserProfiles", user_id="u2", email="u2@rmkcet.ac.in", department_id=7, study_year=2)
    go(cloud)
    assert cloud.rows("Notifications") == []


@pytest.mark.parametrize("text,expected", [
    (None, []), ("{}", []), ('{"departmentIds": ["1", 2], "years": []}', [("department_id", "in", [1, 2])]), ('{"years": ["x"]}', None), ("[1]", None)])
def test_eligibility(text, expected):
    assert main.eligible_filter(text) == expected


def test_failed_emails_are_retried_up_to_five_times(cloud):
    event = cloud.event()
    cloud.registration(event, "u1")
    owed(cloud, event)
    cloud.mail_error = CatalystAPIError("MAIL_ERROR", "no")
    for hour in range(8):
        assert go(cloud, NOW + hour, SENDER)
    [row] = cloud.rows("Notifications")
    assert (row["delivery_status"], row["attempts"]) == ("failed", 5)
    cloud.mail_error = None
    go(cloud, sender=SENDER)
    assert cloud.mail == []


def test_a_retry_that_works_is_sent_once(cloud):
    event = cloud.event()
    cloud.registration(event, "u1")
    owed(cloud, event)
    owed(cloud, event, delivery_status="pending", attempts=0, created_at=NOW - 60_000)  # still being sent elsewhere
    go(cloud, sender=SENDER)
    go(cloud, sender=SENDER)
    assert len(cloud.mail) == 1 and cloud.mail[0]["from_email"] == SENDER
    assert [r["delivery_status"] for r in cloud.rows("Notifications")] == ["sent", "pending"]


def test_nothing_changes_while_email_is_off(cloud):
    row = owed(cloud, cloud.event(), body="When: x")
    go(cloud)
    assert cloud.rows("Notifications", rowid=row)[0]["delivery_status"] == "failed"


@pytest.mark.parametrize("event,row", [
    ({}, {"created_at": NOW - 3 * DAY}), ({"ends_at": NOW - 1}, {}), ({"cancelled": True}, {}), ({}, {"body": "x\nWhen: another time"}),
    ({"starts_at": NOW - 1}, {"kind": "event_reminder"}), ({}, {"kind": "event_submitted"})])
def test_out_of_date_emails_expire(cloud, event, row):
    owed(cloud, cloud.event(**event), **row)
    go(cloud, sender=SENDER)
    assert cloud.mail == [] and cloud.rows("Notifications")[0]["delivery_status"] == "expired"


def test_a_cancellation_email_is_still_retried(cloud):
    event = cloud.event(cancelled=True)
    cloud.registration(event, "u1")
    owed(cloud, event, kind="event_cancelled")
    go(cloud, sender=SENDER)
    assert len(cloud.mail) == 1


def test_confirmations_without_a_time_are_completed(cloud):
    owed(cloud, cloud.event(), delivery_status="in_app")
    go(cloud)
    go(cloud)
    assert cloud.rows("Notifications")[0]["body"] == "Body\nWhen: 20 Jan 2027, 01:30 PM IST to 20 Jan 2027, 02:30 PM IST"


def test_one_failure_does_not_stop_the_rest(cloud, monkeypatch):
    bad, good = soon(cloud), soon(cloud)
    cloud.registration(bad, "u1")
    cloud.registration(good, "u2")
    real = main.event_reminders
    monkeypatch.setattr(main, "event_reminders", lambda s, n, e: 1 / 0 if e["id"] == bad else real(s, n, e))
    assert go(cloud) is False
    assert [r["user_id"] for r in cloud.rows("Notifications")] == ["u2"]


def test_stops_when_time_runs_out(cloud):
    cloud.registration(soon(cloud), "u1")
    assert go(cloud, has_time=lambda: False) is False and cloud.rows("Notifications") == []
