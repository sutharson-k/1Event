import re

COLLEGE_DOMAIN = "rmkcet.ac.in"
INVALID_DOMAIN_MESSAGE = (
    "Only college mail ID login is allowed. "
    "Please use your official @rmkcet.ac.in email address."
)
_PATTERN = re.compile(r"[a-z0-9](?:[a-z0-9._+-]*[a-z0-9])?@rmkcet\.ac\.in", re.ASCII)


def normalize_college_email(raw: str | None) -> str | None:
    """Return the normalized address, or None unless its domain is exactly the college's."""
    email = (raw or "").strip().lower()
    return email if len(email) <= 254 and _PATTERN.fullmatch(email) else None
