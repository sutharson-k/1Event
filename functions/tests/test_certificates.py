import re

import pytest
from conftest import DAY, HOUR, NOW, always, load

main = load("certificates")


def done(cloud, **values):
    return cloud.event(**{"starts_at": NOW - 2 * DAY, "ends_at": NOW - 2 * DAY + HOUR, "reg_closes_at": NOW - 3 * DAY, **values})


def attend(cloud, event, user, status="present", **values):
    cloud.registration(event, user, **values)
    cloud.add("Attendance", registration_code=f"R{event}-{user}", event_id=int(event), user_id=user, status=status)


def go(cloud, bucket="files", has_time=always):
    return main.work(cloud, NOW, bucket, has_time)


def test_issues_one_certificate_and_reruns_safely(cloud):
    event = done(cloud)
    attend(cloud, event, "u1")
    attend(cloud, event, "u2", "absent")
    assert go(cloud) and go(cloud)
    [row] = cloud.rows("Certificates")
    assert (row["user_id"], row["status"], row["issued_at"]) == ("u1", "issued", NOW)
    assert re.fullmatch(r"RMKCET-[0-9A-F]{32}", row["certificate_code"])
    assert row["object_key"] == f"certificates/{event}/{row['certificate_code']}.pdf"
    assert cloud.objects == {row["object_key"]: (b"%PDF-1.7 test", {"overwrite": "true", "content_type": "application/pdf"})}
    assert len(cloud.pdf_calls) == 1


@pytest.mark.parametrize("values", [
    {"certificate_enabled": False}, {"cancelled": True}, {"publication_status": "draft"}, {"ends_at": NOW + 1}, {"ends_at": NOW - 91 * DAY}])
def test_other_events_get_none(cloud, values):
    attend(cloud, done(cloud, **values), "u1")
    assert go(cloud) and cloud.rows("Certificates") == []


def test_cancelled_registration_gets_none(cloud):
    event = done(cloud)
    cloud.registration(event, "u1", status="cancelled")
    cloud.add("Attendance", registration_code=f"R{event}-u1", event_id=int(event), user_id="u1", status="present")
    assert go(cloud) and cloud.rows("Certificates") == []


def test_every_value_is_escaped():
    html = main.certificate_html('<script>"x"</script>', {"title": "A & B <b>'", "starts_at": NOW, "ends_at": NOW + 3 * DAY}, "C<1>")
    assert "<script>" not in html and "<b>" not in html and "C<1>" not in html
    assert "&lt;script&gt;&quot;x&quot;&lt;/script&gt;" in html and "A &amp; B &lt;b&gt;&#x27;" in html
    assert "15 January 2027 to 18 January 2027" in html


def test_a_failed_pdf_keeps_the_code_and_finishes_later(cloud):
    attend(cloud, done(cloud), "u1")
    cloud.pdf_content = b"<html>error"
    assert go(cloud) is False
    [before] = cloud.rows("Certificates")
    assert before["status"] == "pending" and before["object_key"] is None and cloud.objects == {}
    cloud.pdf_content = b"%PDF-1.7"
    assert go(cloud)
    [after] = cloud.rows("Certificates")
    assert after["status"] == "issued" and after["certificate_code"] == before["certificate_code"]


def test_stops_after_three_failures_in_a_row(cloud):
    event = done(cloud)
    for n in range(6):
        attend(cloud, event, f"u{n}")
    cloud.pdf_content = b""
    assert go(cloud) is False and len(cloud.pdf_calls) == 3


def test_waits_without_a_bucket_or_a_name(cloud):
    attend(cloud, done(cloud), "u1")
    assert go(cloud, bucket="") and cloud.rows("Certificates")[0]["status"] == "pending"
    cloud.db.execute("UPDATE UserProfiles SET full_name = NULL")
    assert go(cloud) and cloud.pdf_calls == []


def test_a_row_made_by_another_run_is_reused(cloud):
    attend(cloud, done(cloud), "u1")
    store = main.Store(cloud)
    [reg] = store.find("Registrations")
    first = main.ensure_row(store, reg, {})
    assert main.ensure_row(store, reg, {})["certificate_code"] == first["certificate_code"]
    assert len(cloud.rows("Certificates")) == 1


def test_running_out_of_time_asks_for_another_run(cloud):
    attend(cloud, done(cloud), "u1")
    assert go(cloud, has_time=lambda: False) is False and cloud.rows("Certificates") == []
