import importlib.util
import json
from types import SimpleNamespace

import pytest
from conftest import FUNCTIONS, load

main = load("signup_validation")


class BasicIO:  # the SDK checks this class name
    def __init__(self, **arguments):
        self.arguments, self.written = arguments, []

    def get_argument(self, name):
        return self.arguments.get(name)

    def write(self, text):
        self.written.append(json.loads(text))


def ask(**arguments):
    basicio, closed = BasicIO(**arguments), []
    main.handler(SimpleNamespace(close=lambda: closed.append(1)), basicio)
    assert len(basicio.written) == 1 and closed == [1]
    return basicio.written[0]


def details(email="asha@rmkcet.ac.in", **extra):
    return {"user_details": {"email_id": email, "first_name": "Asha", "last_name": "R", "org_id": "1", **extra}, "auth_type": "web"}


@pytest.mark.parametrize("as_text", [False, True])
def test_college_address_gets_the_app_user_role(as_text):
    request = details(role_details={"role_name": "App Administrator", "role_id": "9"}, role_identifier="App Administrator")
    answer = ask(request_type="add_user", request_details=json.dumps(request) if as_text else request)
    assert answer == {"status": "success", "user_details": {"first_name": "Asha", "last_name": "R", "role_identifier": "App User"}}


ADDRESSES = [
    "a@rmkcet.ac.in", " A.B+1@RMKCET.AC.IN ", "a@x.rmkcet.ac.in", "a@rmkcet.ac.in.evil.com", "a@evilrmkcet.ac.in", "a@gmail.com",
    "a@rmkcet.ac.in\nb@evil.com", "a@b@rmkcet.ac.in", ".a@rmkcet.ac.in", "@rmkcet.ac.in", "a@rmkcet.ac.in.", "а@rmkcet.ac.in",
    "a@rmkcetXac.in", "", None, "x" * 250 + "@rmkcet.ac.in",
]


@pytest.mark.parametrize("email", ADDRESSES[2:])
def test_other_addresses_are_refused(email):
    assert ask(request_type="add_user", request_details=details(email)) == {"status": "failure"}


@pytest.mark.parametrize("arguments", [
    {}, {"request_type": "add_user"}, {"request_type": "delete_user", "request_details": details()},
    {"request_type": "add_user", "request_details": "{not json"}, {"request_type": "add_user", "request_details": "[]"},
    {"request_type": "add_user", "request_details": {"user_details": None}},
    {"request_type": "add_user", "request_details": {"user_details": {"email_id": ["a@rmkcet.ac.in"]}}}])
def test_malformed_requests_are_refused(arguments):
    assert ask(**arguments) == {"status": "failure"}


def test_an_unexpected_error_refuses(monkeypatch):
    monkeypatch.setattr(main, "normalize_college_email", lambda _: 1 / 0)
    assert ask(request_type="add_user", request_details=details()) == {"status": "failure"}


def test_same_rule_as_the_api():
    spec = importlib.util.spec_from_file_location("api_rule", FUNCTIONS.parent / "backend/app/auth/college_email.py")
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    for email in ADDRESSES:
        assert main.normalize_college_email(email) == api.normalize_college_email(email)
