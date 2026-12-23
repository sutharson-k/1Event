"""Custom User Validation: decides who may sign up. Anything unexpected is refused."""
import json
import logging

from zcatalyst_sdk.authentication import Authentication

from college_email import normalize_college_email

log = logging.getLogger()
REFUSED = {"status": "failure"}
ROLE = "App User"  # never taken from the request; staff roles live in RoleAssignments


def decide(details) -> dict:
    """Answer for the `request_details` object of an add_user request."""
    user = details.get("user_details") if isinstance(details, dict) else None
    email = user.get("email_id") if isinstance(user, dict) else None
    if not isinstance(email, str) or normalize_college_email(email) is None:
        return REFUSED
    names = {k: user[k] for k in ("first_name", "last_name") if isinstance(user.get(k), str) and user[k].strip()}
    return {"status": "success", "user_details": {**names, "role_identifier": ROLE}}


def handler(context, basicio):
    answer = REFUSED
    try:
        answer = decide(Authentication.get_signup_validation_request(basicio))
    except Exception as err:
        log.error("signup validation failed: %s", type(err).__name__)
    log.info("signup validation: %s", answer["status"])
    basicio.write(json.dumps(answer))
    context.close()
