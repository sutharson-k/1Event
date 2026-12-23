from dataclasses import dataclass

from fastapi import Depends
from zcatalyst_sdk.exceptions import CatalystAPIError, CatalystAppError, CatalystCredentialError

from app.auth.college_email import INVALID_DOMAIN_MESSAGE, normalize_college_email
from app.catalyst.gateway import CatalystGateway, get_gateway
from app.errors import ApiError


@dataclass(frozen=True)
class Identity:
    user_id: str
    email: str
    first_name: str
    last_name: str
    confirmed: bool


def current_identity(gateway: CatalystGateway = Depends(get_gateway)) -> Identity:
    """Ask Catalyst who is calling. Nothing the client says about itself is used."""
    signed_out = ApiError(401, "not_signed_in", "Please sign in to continue.")
    try:
        with gateway.app("user") as app:
            user = app.authentication().get_current_user()
    except (CatalystCredentialError, CatalystAppError):
        raise signed_out from None
    except CatalystAPIError as err:
        if err.status_code in (400, 401, 403, 404):
            raise signed_out from None
        raise ApiError(503, "identity_unavailable", "Sign-in is unavailable. Try again shortly.") from err
    if not user or not user.get("user_id"):
        raise signed_out
    return Identity(
        user_id=str(user["user_id"]),
        email=(user.get("email_id") or "").strip().lower(),
        first_name=user.get("first_name") or "",
        last_name=user.get("last_name") or "",
        confirmed=user.get("is_confirmed") is True,
    )


def current_student(identity: Identity = Depends(current_identity)) -> Identity:
    if normalize_college_email(identity.email) is None:
        raise ApiError(403, "college_email_required", INVALID_DOMAIN_MESSAGE)
    if not identity.confirmed:
        raise ApiError(403, "email_unverified", "Verify your college email to continue.")
    return identity
