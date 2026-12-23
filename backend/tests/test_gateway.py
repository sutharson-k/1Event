import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
import zcatalyst_sdk
from zcatalyst_sdk.exceptions import CatalystCredentialError

from app.catalyst.gateway import CatalystGateway

BASE = {
    "x-zc-projectid": "1", "x-zc-project-key": "k", "x-zc-project-domain": "https://example.test",
    "x-zc-environment": "Development", "x-zc-admin-cred-type": "token", "x-zc-admin-cred-token": "admin",
}


def signed_in(token):
    return CatalystGateway({**BASE, "x-zc-user-cred-type": "token", "x-zc-user-cred-token": token})


def token_of(gateway):
    with gateway.app("user") as app:
        return app.credential.token()[1]


def test_sdk_leaks_without_the_gateway():
    """Documents the SDK behaviour the gateway exists for."""
    from types import SimpleNamespace

    def run():
        zcatalyst_sdk.initialize(req=SimpleNamespace(headers=signed_in("alice")._headers))
        return zcatalyst_sdk.initialize(scope="user", req=SimpleNamespace(headers=BASE)).credential.token()[1]

    with ThreadPoolExecutor(1) as pool:
        assert pool.submit(run).result() == "alice"


def test_signed_out_request_does_not_inherit_the_previous_user():
    def run():
        assert token_of(signed_in("alice")) == "alice"
        with pytest.raises(CatalystCredentialError):
            token_of(CatalystGateway(BASE))

    with ThreadPoolExecutor(1) as pool:
        pool.submit(run).result()


def test_store_is_cleared_even_after_an_error():
    def run():
        with pytest.raises(RuntimeError):
            with signed_in("alice").app("user"):
                raise RuntimeError
        return hasattr(threading.current_thread(), "__zc_local")

    with ThreadPoolExecutor(1) as pool:
        assert pool.submit(run).result() is False


def test_many_users_on_few_threads_keep_their_own_identity():
    users = [f"user-{i}" for i in range(400)]
    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(lambda u: token_of(signed_in(u)), users)) == users


def test_admin_scope_works_signed_out_and_never_uses_the_caller():
    for gateway in (CatalystGateway(BASE), signed_in("alice")):
        with gateway.app("admin") as app:
            assert app.credential.token()[1] == "admin"
            assert app.credential._user_token == "unused"
