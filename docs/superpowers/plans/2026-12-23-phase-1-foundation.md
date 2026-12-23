# Phase 1 Foundation Implementation Plan

> **For agentic workers:** execute inline with superpowers:executing-plans.

**Goal:** a live API and web shell on Catalyst Development with safe identity handling and the data model in place.
**Spec:** `docs/superpowers/specs/2026-12-23-event-hub-design.md`

## Global Constraints
Python 3.12 on AppSail; Development only; no secrets in the repo; exact domain `rmkcet.ac.in`.

## Review Focus
1. A signed-out request after a signed-in one on the same thread gets 401.
2. Repeated `X-ZC-*` headers get 400.
3. `a@rmkcet.ac.in.evil.com`, `a@x.rmkcet.ac.in` and non-ASCII lookalikes are rejected.
4. An unconfirmed college account gets 403.
5. A Catalyst outage gives 503, not 401.

## Tasks
- [ ] 1. `CatalystGateway(headers).app(scope)` in `backend/app/catalyst/gateway.py`; tests in `tests/test_gateway.py`
- [ ] 2. `normalize_college_email(raw) -> str | None` and `current_student`; tests in `tests/test_identity.py`
- [ ] 3. `GET /api/v1/health` and `GET /api/v1/me`, with request IDs and consistent errors
- [ ] 4. Sign-up validation function `signup_validation`
- [ ] 5. Tables from `catalyst/provisioning/schema.json`
- [ ] 6. React shell; deploy to AppSail and Slate; check live
