from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from zcatalyst_sdk.exceptions import CatalystAPIError

from app.auth.college_email import INVALID_DOMAIN_MESSAGE, normalize_college_email
from app.catalyst.gateway import get_gateway
from app.main import app

client = TestClient(app)


@pytest.mark.parametrize("raw", ["24450.cy@rmkcet.ac.in", "  24450.CY@RMKCET.ac.in "])
def test_college_address_is_normalized(raw):
    assert normalize_college_email(raw) == "24450.cy@rmkcet.ac.in"


@pytest.mark.parametrize("raw", [
    None, "", "@rmkcet.ac.in", "a@gmail.com", "a@yahoo.com", "a@rmkcet.ac.in.evil.com",
    "a@x.rmkcet.ac.in", "a@rmkcet-ac.in", "a@rmkcetXac.in", "a@evil.com@rmkcet.ac.in",
    "a@rmkcet.ac.in\nb@gmail.com", "a@rmkсet.ac.in", "a b@rmkcet.ac.in",
])
def test_other_addresses_are_rejected(raw):
    assert normalize_college_email(raw) is None


@pytest.fixture
def sign_in():
    def use(user=None, error=None):
        def current():
            if error:
                raise error
            return user

        @contextmanager
        def fake_app(scope):
            assert scope == "user"
            yield SimpleNamespace(authentication=lambda: SimpleNamespace(get_current_user=current))

        app.dependency_overrides[get_gateway] = lambda: SimpleNamespace(app=fake_app)

    yield use
    app.dependency_overrides.clear()


def user(**changes):
    return {"user_id": "7", "email_id": "24450.cy@rmkcet.ac.in", "is_confirmed": True, "first_name": "Test", **changes}


def test_verified_student_is_allowed(sign_in):
    sign_in(user())
    assert client.get("/api/v1/me").json()["email"] == "24450.cy@rmkcet.ac.in"


def test_unverified_student_is_refused(sign_in):
    sign_in(user(is_confirmed=False))
    r = client.get("/api/v1/me")
    assert (r.status_code, r.json()["error"]["code"]) == (403, "email_unverified")


def test_outside_address_gets_the_required_message(sign_in):
    sign_in(user(email_id="a@gmail.com"))
    r = client.get("/api/v1/me")
    assert (r.status_code, r.json()["error"]["message"]) == (403, INVALID_DOMAIN_MESSAGE)


def test_outage_is_not_reported_as_signed_out(sign_in):
    sign_in(error=CatalystAPIError("X", "down", http_status_code=500))
    assert client.get("/api/v1/me").status_code == 503


def test_no_credentials_is_401():
    r = client.get("/api/v1/me")
    assert r.status_code == 401
    assert r.json()["error"]["requestId"] == r.headers["x-request-id"]


def test_repeated_platform_headers_are_refused():
    r = client.get("/api/v1/me", headers=[("X-ZC-User-Cred-Token", "a"), ("x-zc-user-cred-token", "b")])
    assert r.status_code == 400


def test_health_and_diagnostics_default():
    assert client.get("/api/v1/health").json()["status"] == "ok"
    assert client.get("/api/v1/diagnostics/headers").status_code == 404


def test_headers_catalyst_does_not_set_are_dropped():
    from starlette.requests import Request

    raw = [(b"x-zc-cookie", b"stolen"), (b"cookie", b"a=b"), (b"x-zc-environment", b"Development")]
    gateway = get_gateway(Request({"type": "http", "headers": raw}))
    assert gateway._headers == {"x-zc-environment": "Development"}
