import io
from types import SimpleNamespace
from contextlib import contextmanager

import pytest
from helpers_a import ADMIN1, ADMIN2, COORD, OTHER_COORD, SUPER, image, w  # noqa: F401
from PIL import Image
from zcatalyst_sdk.exceptions import CatalystAPIError

from app.errors import ApiError
from app.repositories.storage import CatalystStorage
from app.services import media


def opened(data):
    return Image.open(io.BytesIO(data))


def test_images_are_resized_rotated_and_stripped():
    exif = Image.Exif()
    exif[0x0112], exif[0x010F] = 6, "SecretCamera"  # rotated 90 degrees; camera maker
    files, width, height = media.process(image((3000, 2000), exif=exif, icc_profile=b"SecretProfile", comment=b"SecretComment"))
    assert (width, height) == (1280, 1920)
    assert opened(files["display"]).size == (1280, 1920) and opened(files["thumb"]).size == (320, 480)
    for data in files.values():
        assert opened(data).format == "WEBP" and b"Secret" not in data and not opened(data).getexif()


@pytest.mark.parametrize("fmt,mode", [("PNG", "RGBA"), ("PNG", "P"), ("PNG", "L"), ("WEBP", "RGB"), ("JPEG", "CMYK")])
def test_other_formats_are_accepted(fmt, mode):
    assert media.process(image((50, 40), fmt, mode))[1:] == (50, 40)


@pytest.mark.parametrize("data", [b"<svg/>", b"\xff\xd8\xffnot a jpeg", image()[:400], image(fmt="GIF"), image(fmt="BMP"), b""])
def test_other_files_are_refused_whatever_they_claim(data):
    with pytest.raises(ApiError) as err:
        media.process(data)
    assert err.value.status == 422


def test_bombs_and_large_files_are_refused(w):
    for size in ((8000, 8000), (20000, 20000)):
        with pytest.raises(ApiError) as err:
            media.process(image(size, "PNG", "1"))
        assert err.value.status == 422
    w.upload(ADMIN1, w.event(), data=b"x" * (media.MAX_BYTES + 1), status=413)


def test_gallery_needs_alt_text_and_approval(w):
    event = w.past_event(assigned=[COORD])
    for user in (COORD, ADMIN1):
        assert w.upload(user, event)["approvalStatus"] == "pending"
    photo = w.upload(COORD, event)
    path = f"/admin/media/{photo['id']}"
    w.call(COORD, "POST", f"{path}/approve", 403)
    w.call(ADMIN2, "POST", f"{path}/approve", 404)
    w.call(ADMIN1, "POST", f"{path}/approve", 409)
    w.call(COORD, "PATCH", path, json={"altText": "Students at work"})
    assert w.call(ADMIN1, "POST", f"{path}/approve")["approvalStatus"] == "approved"
    assert [m["id"] for m in w.call(None, "GET", f"/events/{event}/gallery")["items"]] == [photo["id"]]
    w.call(COORD, "PATCH", path, 403, json={"caption": "changed after approval"})
    w.call(COORD, "DELETE", path, 403)
    w.call(ADMIN1, "PATCH", path, 422, json={"altText": ""})
    w.call(ADMIN1, "POST", f"{path}/unpublish")
    assert w.call(None, "GET", f"/events/{event}/gallery")["total"] == 0


@pytest.mark.parametrize("user", [ADMIN2, OTHER_COORD])
def test_outsiders_cannot_reach_media_by_id(w, user):
    event = w.event(assigned=[COORD])
    path = f"/admin/media/{w.photo(event, 'pending')}"
    w.call(user, "PATCH", path, 404, json={"caption": "x"})
    w.call(user, "DELETE", path, 404)
    for step in ("approve", "reject", "unpublish"):
        w.call(user, "POST", f"{path}/{step}", 404)
    w.call(user, "GET", f"/admin/media?eventId={event}", 404)
    w.call(user, "PUT", f"/admin/events/{event}/media/order", 404, json={"ids": []})
    assert w.call(user, "GET", "/admin/media")["total"] == 0


def test_media_list_by_role(w):
    w.photo(w.event(assigned=[COORD]), "pending"), w.photo(w.event(department_id=w.d2))
    assert [w.call(u, "GET", "/admin/media")["total"] for u in (SUPER, ADMIN1, ADMIN2, COORD)] == [2, 1, 1, 1]
    assert w.call(SUPER, "GET", "/admin/media?status=pending")["total"] == 1


def test_coordinator_poster_on_a_draft_is_approved_with_the_event(w):
    event = w.event(publication_status="draft", assigned=[COORD])
    poster = w.upload(COORD, event, "poster")
    assert poster["approvalStatus"] == "pending"
    w.call(None, "GET", f"/media/{poster['id']}/display", 404)
    w.call(ADMIN1, "POST", f"/admin/events/{event}/publish")
    assert w.call(None, "GET", f"/events/{event}")["poster"]["id"] == poster["id"]
    w.call(None, "GET", f"/media/{poster['id']}/display", 302)


def test_coordinator_poster_on_a_published_event_waits(w):
    event = w.event(assigned=[COORD])
    first = w.upload(ADMIN1, event, "poster")
    second = w.upload(COORD, event, "poster")
    shown = lambda: w.call(None, "GET", f"/events/{event}")["poster"]["id"]  # noqa: E731
    assert first["approvalStatus"] == "approved" and shown() == first["id"]
    w.call(ADMIN1, "POST", f"/admin/media/{second['id']}/approve")
    assert shown() == second["id"]
    w.call(None, "GET", f"/media/{first['id']}/thumb", 404)


def test_poster_added_during_review_is_not_approved_by_publishing(w):
    event = w.event(publication_status="pending_approval", assigned=[COORD])
    poster = w.upload(COORD, event, "poster")
    w.call(ADMIN1, "POST", f"/admin/events/{event}/publish")
    assert w.store.get("EventMedia", poster["id"])["approval_status"] == "pending"
    assert w.call(None, "GET", f"/events/{event}")["poster"] is None


def test_rejected_poster_is_dropped(w):
    event = w.event(publication_status="draft", assigned=[COORD])
    poster = w.upload(COORD, event, "poster")
    w.call(ADMIN1, "POST", f"/admin/media/{poster['id']}/reject")
    w.call(ADMIN1, "POST", f"/admin/events/{event}/publish")
    assert w.call(None, "GET", f"/events/{event}")["poster"] is None


def test_delete_removes_files_and_references(w):
    event = w.past_event()
    photo = w.upload(ADMIN1, event)
    assert len(w.storage.objects) == 2
    w.store.insert("SlideshowItems", {"item_key": "p", "slideshow": "past", "event_id": event, "media_id": photo["id"]})
    w.call(ADMIN1, "DELETE", f"/admin/media/{photo['id']}", 204)
    assert not w.storage.objects and not w.store.count("EventMedia") and not w.store.count("SlideshowItems")


def test_failed_upload_leaves_nothing_behind(w):
    event = w.event()
    put, calls = w.storage.put, []

    def flaky(key, data, content_type):
        calls.append(key)
        if len(calls) == 2:
            raise ApiError(503, "storage_unavailable", "x")
        put(key, data, content_type)

    w.storage.put = flaky
    w.upload(ADMIN1, event, status=503)
    assert not w.storage.objects and not w.store.count("EventMedia")


def test_order_and_cover(w):
    event = w.past_event(assigned=[COORD])
    a, b = w.photo(event), w.photo(event, is_cover=True)
    path = f"/admin/events/{event}/media/order"
    w.call(COORD, "PUT", path, 403, json={"ids": [b, a]})
    for bad in ([a], [a, a], [a, b, "999"]):
        w.call(ADMIN1, "PUT", path, 422, json={"ids": bad})
    assert [m["id"] for m in w.call(ADMIN1, "PUT", path, json={"ids": [b, a]})["items"]] == [b, a]
    assert w.call(ADMIN1, "PATCH", f"/admin/media/{a}", json={"isCover": True})["isCover"]
    assert not w.store.get("EventMedia", b)["is_cover"]


def test_catalyst_storage_uses_the_admin_scope_and_the_real_method_names():
    from zcatalyst_sdk.stratus.bucket import Bucket
    calls = []

    class FakeBucket:
        def __getattr__(self, name):
            assert hasattr(Bucket, name)
            return lambda *a, **k: calls.append((name, a, k)) or {"signature": "https://signed"}

    class Gateway:
        @contextmanager
        def app(self, scope):
            assert scope == "admin"
            yield SimpleNamespace(stratus=lambda: SimpleNamespace(bucket=lambda name: FakeBucket()))

    storage = CatalystStorage(Gateway(), "bucket")
    storage.put("k", b"d", "image/webp")
    assert storage.signed_url("k", 60) == "https://signed"
    storage.delete("k")
    assert calls == [("put_object", ("k", b"d", {"content_type": "image/webp"}), {}),
                     ("generate_presigned_url", ("k", "GET"), {"expiry_in_sec": "60"}), ("delete_object", ("k",), {})]
    with pytest.raises(ApiError) as err:
        CatalystStorage(Gateway(), None).signed_url("k")
    assert err.value.status == 503


def test_storage_failures_become_503():
    class Gateway:
        @contextmanager
        def app(self, scope):
            raise CatalystAPIError("X", "down", http_status_code=500)
            yield

    with pytest.raises(ApiError) as err:
        CatalystStorage(Gateway(), "bucket").delete("k")
    assert err.value.code == "storage_unavailable"
