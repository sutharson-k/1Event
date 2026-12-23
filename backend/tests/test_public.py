import json

import pytest
from helpers_a import ADMIN1, ADMIN2, COORD, HOUR, OTHER_COORD, STUDENT, w  # noqa: F401

from app.services.audit import now_ms


def ids(result):
    return [e["id"] for e in result["items"]]


def test_departments_hide_inactive(w):
    gone = w.store.insert("Departments", {"code": "OLD", "name": "Old", "active": False})["id"]
    assert ids(w.call(None, "GET", "/departments")) == [w.d1, w.d2]
    assert w.call(None, "GET", f"/departments/{w.d1}")["code"] == "CSE"
    w.call(None, "GET", f"/departments/{gone}", 404)
    w.call(None, "GET", "/departments/abc", 422)


def test_only_published_events_in_active_departments_are_public(w):
    shown = w.event()
    old = w.store.insert("Departments", {"code": "OLD", "name": "Old", "active": False})["id"]
    hidden = [w.event(publication_status=s) for s in ("draft", "pending_approval", "rejected", "archived")] + [w.event(department_id=old)]
    assert ids(w.call(None, "GET", "/events")) == [shown]
    for event in hidden:
        for suffix in ("", "/gallery"):
            w.call(None, "GET", f"/events/{event}{suffix}", 404)


def test_detail_leaks_nothing_internal(w):
    event = w.event(meeting_link="https://meet.test/secret", review_note="internal", assigned=[COORD],
                    eligibility=json.dumps({"departmentIds": [w.d1], "years": [2]}))
    detail = w.call(None, "GET", f"/events/{event}")
    assert detail["meetingLink"] is None and detail["eligibility"] == {"departmentIds": [w.d1], "years": [2]}
    assert "secret" not in json.dumps(detail) and "internal" not in json.dumps(detail)
    assert not {"coordinatorIds", "reviewNote", "publicationStatus", "createdBy", "allowed"} & set(detail)


def test_timing_filters_and_cancelled_events(w):
    now = now_ms()
    later = w.event(starts_at=now + 9 * HOUR, ends_at=now + 10 * HOUR)
    soon, running = w.event(), w.event(starts_at=now - HOUR)
    cancelled, done = w.event(cancelled=True), w.past_event()
    assert ids(w.call(None, "GET", "/events?timing=upcoming")) == [running, soon, later]
    assert ids(w.call(None, "GET", "/events?timing=completed")) == [done]
    assert w.call(None, "GET", f"/events/{cancelled}")["timing"] == "cancelled"


def test_search_filters_and_paging(w):
    a = w.event(title="Women's AI & Robotics; Day", category="coding_competition")
    b = w.event(department_id=w.d2, title="Circuits")
    assert ids(w.call(None, "GET", "/events", params={"q": "women's robotics;"})) == [a]
    assert ids(w.call(None, "GET", "/events", params={"q": "coding competition"})) == [a]
    assert ids(w.call(None, "GET", f"/events?departmentId={w.d2}")) == [b]
    assert ids(w.call(None, "GET", "/events?category=workshop")) == [b]
    page = w.call(None, "GET", "/events?page=2&pageSize=1")
    assert len(page["items"]) == 1 and page["total"] == 2
    w.call(None, "GET", "/events?pageSize=101", 422)
    w.call(None, "GET", "/events?departmentId=x", 422)


def test_seats_are_counted_from_confirmed_registrations(w):
    event = w.event(capacity=2)
    w.register(event, 1), w.register(event, 2, status="cancelled")
    card = w.call(None, "GET", "/events")["items"][0]
    assert (card["seatsLeft"], card["registrationStatus"]) == (1, "open")
    w.register(event, 3)
    assert w.call(None, "GET", f"/events/{event}")["registrationStatus"] == "full"


def test_lists_do_not_query_per_row(w):
    for _ in range(30):
        w.photo(w.event())
    calls = []
    find = w.store.find
    w.store.find = lambda *a, **k: calls.append(a) or find(*a, **k)
    w.call(None, "GET", "/events?pageSize=100")
    public_calls = len(calls)
    calls.clear()
    w.call(ADMIN1, "GET", "/admin/events?pageSize=100")
    assert public_calls < 8 and len(calls) < 12


def test_gallery_shows_only_approved(w):
    event = w.past_event()
    second, first = w.photo(event), w.photo(event, is_cover=True)
    for status in ("pending", "rejected", "unpublished"):
        w.photo(event, status)
    result = w.call(None, "GET", f"/events/{event}/gallery")
    assert ids(result) == [first, second] and "signature" not in result["items"][0]["thumbUrl"]
    assert w.call(None, "GET", f"/events/{event}")["hasGallery"] is True


def test_unapproved_poster_is_not_listed(w):
    event = w.event()
    w.store.update("Events", event, {"poster_media_id": w.photo(event, "pending", "poster")})
    assert w.call(None, "GET", f"/events/{event}")["poster"] is None


def test_public_media_redirects_and_hidden_media_does_not(w):
    event, draft = w.event(assigned=[COORD]), w.event(publication_status="draft", assigned=[COORD])
    w.user = None
    response = w.client.get(f"/api/v1/media/{w.photo(event)}/thumb")
    assert response.status_code == 302 and response.headers["location"].startswith("https://storage.test/t0")
    for hidden in (w.photo(event, "pending"), w.photo(event, "rejected"), w.photo(event, "unpublished"), w.photo(draft)):
        for outsider in (None, STUDENT, ADMIN2, OTHER_COORD):
            w.call(outsider, "GET", f"/media/{hidden}/display", 404)
        for insider in (ADMIN1, COORD):
            w.user = insider
            response = w.client.get(f"/api/v1/media/{hidden}/display")
            assert response.status_code == 302 and "no-store" in response.headers["cache-control"]


def test_staff_preview_links_work_without_sign_in_and_cannot_be_forged(w, monkeypatch):
    event = w.event()
    mine, other = w.photo(event, "pending"), w.photo(event, "pending")
    link = next(m for m in w.call(ADMIN1, "GET", f"/admin/media?eventId={event}")["items"] if m["id"] == mine)["thumbUrl"]
    assert "secret" not in link
    w.user = None
    assert w.client.get(link).status_code == 302
    assert w.client.get(link.replace(f"/{mine}/", f"/{other}/")).status_code == 404
    assert w.client.get(link[:-1] + ("0" if link[-1] != "0" else "1")).status_code == 404
    assert w.client.get(link.split("&")[0] + "&signature=%C3%A9").status_code == 404
    real = now_ms()
    monkeypatch.setattr("app.services.audit.now_ms", lambda: real + HOUR)
    assert w.client.get(link).status_code == 404


def test_site_returns_public_settings_only(w):
    for key, public in (("name", True), ("internal", False)):
        w.store.insert("CollegeSettings", {"setting_key": key, "setting_value": "v", "is_public": public})
    assert w.call(None, "GET", "/site") == {"name": "v"}


def slide(w, name, event, media=None, **changes):
    w.store.insert("SlideshowItems", {"item_key": f"{name}:{event}:{media or 0}", "slideshow": name, "event_id": event, "media_id": media, **changes})


def test_home_falls_back_to_featured_events(w):
    now = now_ms()
    second = w.event(featured=True, starts_at=now + 6 * HOUR)
    first = w.event(featured=True)
    w.event(), w.event(featured=True, cancelled=True), w.event(featured=True, publication_status="draft"), w.past_event(featured=True)
    home = w.call(None, "GET", "/home")
    assert [s["event"]["id"] for s in home["hero"]["slides"]] == [first, second]
    assert home["hero"]["intervalMs"] == 5000 and home["past"]["slides"] == []


def test_home_hero_respects_order_window_and_status(w):
    now = now_ms()
    a, b = w.event(), w.event()
    w.event(featured=True)
    slide(w, "hero", a, display_order=2)
    slide(w, "hero", b, w.photo(b), display_order=1, caption="Hi", focal_x=0.2)
    slide(w, "hero", w.event(), visible_from=now + HOUR)
    slide(w, "hero", w.event(), visible_until=now - HOUR)
    slide(w, "hero", w.event(cancelled=True))
    slide(w, "hero", w.event(publication_status="archived"))
    slide(w, "hero", w.past_event())
    slides = w.call(None, "GET", "/home")["hero"]["slides"]
    assert [s["event"]["id"] for s in slides] == [b, a]
    assert slides[0]["poster"] and slides[0]["focalX"] == 0.2 and slides[1]["focalY"] == 0.5


def test_home_past_needs_approved_gallery_photos_of_completed_events(w):
    done, upcoming, archived = w.past_event(), w.event(), w.past_event(publication_status="archived")
    good = w.photo(done)
    slide(w, "past", done, good)
    slide(w, "past", done, w.photo(done, "pending"))
    slide(w, "past", done, w.photo(done, kind="poster"))
    slide(w, "past", upcoming, w.photo(upcoming))
    slide(w, "past", archived, w.photo(archived))
    assert [s["photo"]["id"] for s in w.call(None, "GET", "/home")["past"]["slides"]] == [good]


@pytest.mark.parametrize("user", [None, STUDENT])
@pytest.mark.parametrize("path", ["me", "events", "media", "staff", "settings", "audit", "slideshows/hero"])
def test_admin_routes_need_staff(w, user, path):
    w.call(user, "GET", f"/admin/{path}", 401 if user is None else 403)


def test_event_cards_for_student_routes(w):
    from app.services.events import event_cards
    event = w.event()
    assert event_cards(w.store, [w.store.get("Events", event)], now_ms())[event]["timing"] == "upcoming"
