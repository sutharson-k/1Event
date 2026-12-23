import json
import logging
from types import SimpleNamespace

import pytest
from conftest import DAY, HOUR, NOW, SENDER, always, load
from zcatalyst_sdk.exceptions import CatalystAPIError

main = load("notifications")


def signal(*rows):
    return {"rule_id": "1", "version": 1, "attempt": 1, "account": {"org_id": "1", "project": {"id": "2"}},
            "events": [{"data": row, "id": "x", "time_in_ms": NOW, "event_config": {"api_name": "row_updated", "id": "3"}} for row in rows]}


def reg_signal(row_id):
    return signal({"ROWID": row_id, "seat_key": "1:1", "registration_code": "R"})


def event_signal(row_id):
    return signal({"ROWID": row_id, "publication_status": "x"})


def send(cloud, payload, sender=None, now=NOW):
    return main.process_payload(cloud, payload, now, sender, always)


def move(cloud, event_id, days):
    cloud._update("Events", {"ROWID": event_id, "starts_at": NOW + days * DAY, "ends_at": NOW + days * DAY + HOUR})


def test_finds_rows_in_batches_text_and_nested_data():
    payload = signal({"ROWID": "5", "seat_key": "a"}, {"ROWID": 6, "starts_at": 1}, {"ROWID": "5", "active_key": "a"}, {"Events": {"ROWID": "8", "cancelled": True}})
    expected = [("Registrations", "5"), ("Events", "6"), ("Events", "8")]
    assert main.changed_rows(payload) == main.changed_rows(json.dumps(payload)) == expected


@pytest.mark.parametrize("payload", [
    {}, [], signal({"ROWID": "1", "dedupe_key": "k", "user_id": "u"}), signal({"ROWID": "1 OR 1=1", "seat_key": "a"}), signal({"seat_key": "a"})])
def test_other_rows_are_ignored(payload):
    assert main.changed_rows(payload) == []


def test_confirmation_is_written_once_and_without_email_by_default(cloud):
    reg = cloud.registration(cloud.event(), "u1")
    assert send(cloud, reg_signal(reg)) and send(cloud, reg_signal(reg))
    [row] = cloud.rows("Notifications")
    assert (row["user_id"], row["kind"], row["delivery_status"], row["attempts"]) == ("u1", "registration_confirmed", "in_app", 0)
    assert "When: 20 Jan 2027, 01:30 PM IST to 20 Jan 2027, 02:30 PM IST" in row["body"]
    assert cloud.mail == []


def test_the_api_confirmation_is_completed_and_emailed_not_repeated(cloud):
    event = cloud.event()
    reg = cloud.registration(event, "u1")
    cloud.add("Notifications", dedupe_key=f"registration_confirmed:R{event}-u1", user_id="u1", event_id=int(event), kind="registration_confirmed",
              title="You're registered", body="Confirmed.", delivery_status="pending", attempts=0, created_at=NOW)
    send(cloud, reg_signal(reg), SENDER)
    send(cloud, reg_signal(reg), SENDER)
    [row] = cloud.rows("Notifications")
    assert row["body"].startswith("Confirmed.\nWhen: ") and row["body"].count("When: ") == 1
    assert row["delivery_status"] == "sent" and [m["to_email"] for m in cloud.mail] == [["u1@rmkcet.ac.in"]]


@pytest.mark.parametrize("reg,event", [({"status": "cancelled"}, {}), ({"status": "pending"}, {}), ({}, {"cancelled": True})])
def test_no_confirmation_without_a_live_registration(cloud, reg, event):
    send(cloud, reg_signal(cloud.registration(cloud.event(**event), "u1", **reg)))
    assert cloud.rows("Notifications") == []


def test_submission_goes_to_the_right_approvers_once_per_submission(cloud):
    for user, role, department, active in [("super", "super_admin", None, True), ("mine", "department_admin", 7, True),
                                           ("other", "department_admin", 8, True), ("gone", "department_admin", 7, False), ("coord", "coordinator", 7, True)]:
        cloud.add("RoleAssignments", assignment_key=user, user_id=user, email=f"{user}@rmkcet.ac.in", role_name=role, department_id=department, active=active)
    event = cloud.event(publication_status="pending_approval")
    send(cloud, event_signal(event))
    cloud._update("Events", {"ROWID": event, "updated_at": NOW + 1})  # an edit while it waits
    send(cloud, event_signal(event))
    assert sorted(r["user_id"] for r in cloud.rows("Notifications")) == ["mine", "super"]
    cloud.db.execute("UPDATE Notifications SET read_at = 1")
    cloud._update("Events", {"ROWID": event, "updated_at": NOW + 2})  # rejected, then submitted again
    send(cloud, event_signal(event))
    assert len(cloud.rows("Notifications")) == 4


def test_cancellation_reaches_confirmed_students_once(cloud):
    event = cloud.event(cancelled=True)
    cloud.registration(event, "u1")
    cloud.registration(event, "u2", status="cancelled")
    send(cloud, event_signal(event))
    send(cloud, event_signal(event))
    assert [(r["user_id"], r["kind"]) for r in cloud.rows("Notifications")] == [("u1", "event_cancelled")]


@pytest.mark.parametrize("values", [{"publication_status": "draft"}, {"publication_status": "archived"}, {"ends_at": NOW - 1}])
def test_unpublished_or_finished_events_notify_nobody(cloud, values):
    event = cloud.event(cancelled=True, **values)
    cloud.registration(event, "u1")
    send(cloud, event_signal(event))
    assert cloud.rows("Notifications") == []


def test_only_a_changed_time_counts_as_rescheduled(cloud):
    event = cloud.event()
    send(cloud, reg_signal(cloud.registration(event, "u1")))
    cloud._update("Events", {"ROWID": event, "title": "Robotics Day 2"})
    send(cloud, event_signal(event))
    assert len(cloud.rows("Notifications")) == 1
    for days in (6, 6, 5):  # moved, repeated signal, moved back
        move(cloud, event, days)
        send(cloud, event_signal(event))
    moved = cloud.rows("Notifications", kind="event_rescheduled")
    assert [r["body"].splitlines()[1][6:17] for r in moved] == ["21 Jan 2027", "20 Jan 2027"]
    assert "Earlier: 21 Jan 2027" in moved[1]["body"]


def test_a_failed_email_is_recorded_without_the_address(cloud, caplog):
    caplog.set_level(logging.DEBUG)
    cloud.mail_error = CatalystAPIError("MAIL_ERROR", "u1@rmkcet.ac.in rejected")
    assert send(cloud, reg_signal(cloud.registration(cloud.event(), "u1")), SENDER)
    [row] = cloud.rows("Notifications")
    assert (row["delivery_status"], row["attempts"]) == ("failed", 1)
    assert "MAIL_ERROR" in caplog.text and "@" not in caplog.text


def test_a_bad_row_asks_for_redelivery_but_the_rest_go_out(cloud, monkeypatch):
    event = cloud.event()
    first, second = cloud.registration(event, "u1"), cloud.registration(event, "u2")
    real = main.Handler.registration
    monkeypatch.setattr(main.Handler, "registration", lambda self, reg: 1 / 0 if reg["user_id"] == "u1" else real(self, reg))
    assert send(cloud, signal({"ROWID": first, "seat_key": "a"}, {"ROWID": second, "seat_key": "b"})) is False
    assert [r["user_id"] for r in cloud.rows("Notifications")] == ["u2"]


@pytest.mark.parametrize("payload,outcome", [(signal(), "success"), ("{broken", "failure")])
def test_handler_reports_the_outcome(cloud, monkeypatch, payload, outcome):
    monkeypatch.setattr(main.run.__globals__["zcatalyst_sdk"], "initialize", lambda scope: cloud)
    ended = []
    context = SimpleNamespace(get_remaining_execution_time_ms=lambda: 900_000, close_with_success=lambda: ended.append("success"),
                              close_with_failure=lambda: ended.append("failure"))
    main.handler(SimpleNamespace(get_raw_data=lambda: payload), context)
    main.handler(SimpleNamespace(get_data=lambda: payload), context)
    assert ended == [outcome, outcome]
