"""Email codes, password reset and creating admins."""

from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.models.auth import OTPVerification

EMAIL = "new.student@stu.upes.ac.in"
PASSWORD = "StrongPassword!123"


def _post(api, path, expect, headers=None, **body):
    response = api.client.post(f"/api/v1/auth/{path}", json=body, headers=headers)
    assert response.status_code == expect, response.text
    return response.json()


def _register(api, email=EMAIL):
    return _post(
        api,
        "register",
        201,
        email=email,
        phone="+919876543210",
        password=PASSWORD,
        full_name="New Student",
        sap_id="500111222",
        department="SOCS",
        campus="KANDOLI",
        gender="FEMALE",
        graduation_year=2028,
    )


def _login(api, expect=200, password=PASSWORD):
    return _post(api, "login", expect, email=EMAIL, password=password)


def _headers(api):
    return {"Authorization": f"Bearer {_login(api)['access_token']}"}


def _wait(api, minutes=2):
    """Make every code look older, instead of waiting."""
    with api.session() as db:
        for row in db.scalars(select(OTPVerification)):
            row.created_at -= timedelta(minutes=minutes)
        db.commit()


def _broken_mail(*_):
    raise OSError("mail server is down")


def test_registration_emails_a_code_that_confirms_the_address(api):
    assert _register(api)["otp_sent"] is True
    [(to, _, _)] = api.outbox
    assert to == EMAIL
    _post(api, "verify-otp", 200, email=EMAIL, otp_code=api.code_sent_to(EMAIL))
    me = api.client.get("/api/v1/auth/me", headers=_headers(api)).json()
    assert me["is_email_verified"] is True
    assert me["is_verified_student"] is False


def test_registration_says_so_when_the_email_fails(api, monkeypatch):
    with monkeypatch.context() as broken:
        broken.setattr("app.core.email.send_email", _broken_mail)
        assert _register(api)["otp_sent"] is False
    # The account exists, so the student can ask again straight away.
    _post(api, "resend-otp", 200, _headers(api))
    _post(api, "verify-otp", 200, email=EMAIL, otp_code=api.code_sent_to(EMAIL))


def test_resending_replaces_the_code_and_is_limited(api):
    _register(api)
    first, headers = api.code_sent_to(EMAIL), _headers(api)
    _post(api, "resend-otp", 429, headers)
    _wait(api)
    _post(api, "resend-otp", 200, headers)
    second = api.code_sent_to(EMAIL)
    if first != second:
        _post(api, "verify-otp", 400, email=EMAIL, otp_code=first)
    _post(api, "verify-otp", 200, email=EMAIL, otp_code=second)
    _post(api, "resend-otp", 409, headers)


def test_only_a_few_codes_are_sent_each_hour(api):
    _register(api)
    headers = _headers(api)
    for _ in range(4):
        _wait(api)
        _post(api, "resend-otp", 200, headers)
    _wait(api)
    _post(api, "resend-otp", 429, headers)
    _wait(api, 60)
    _post(api, "resend-otp", 200, headers)


def test_resend_reports_a_mail_failure(api, monkeypatch):
    _register(api)
    _wait(api)
    monkeypatch.setattr("app.core.email.send_email", _broken_mail)
    _post(api, "resend-otp", 503, _headers(api))


def test_password_reset_signs_out_every_device(api):
    _register(api)
    old = _login(api)
    _post(api, "forgot-password", 202, email=EMAIL)
    code = api.code_sent_to(EMAIL)
    _post(api, "reset-password", 200, email=EMAIL, otp_code=code, new_password="AnotherPassword!456")

    _login(api, 401)
    _login(api, 200, "AnotherPassword!456")
    _post(api, "refresh", 401, refresh_token=old["refresh_token"])
    # The code works once.
    _post(api, "reset-password", 400, email=EMAIL, otp_code=code, new_password="ThirdPassword!789")


def test_a_confirmation_code_cannot_reset_a_password(api):
    _register(api)
    code = api.code_sent_to(EMAIL)
    _post(api, "reset-password", 400, email=EMAIL, otp_code=code, new_password="AnotherPassword!456")


def test_forgot_password_does_not_reveal_who_has_an_account(api):
    _register(api)
    known = _post(api, "forgot-password", 202, email=EMAIL)
    unknown = _post(api, "forgot-password", 202, email="nobody@stu.upes.ac.in")
    assert known == unknown
    assert [to for to, _, _ in api.outbox] == [EMAIL, EMAIL]
    # Asking again too soon looks the same and sends nothing.
    assert _post(api, "forgot-password", 202, email=EMAIL) == known
    assert len(api.outbox) == 2
    body = {"otp_code": "123456", "new_password": "AnotherPassword!456"}
    wrong = _post(api, "reset-password", 400, email="nobody@stu.upes.ac.in", **body)
    assert wrong == _post(api, "reset-password", 400, email=EMAIL, **body)


def test_reset_code_cannot_be_guessed_forever(api):
    _register(api)
    _post(api, "forgot-password", 202, email=EMAIL)
    code = api.code_sent_to(EMAIL)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        rate_limiter.reset()
        _post(api, "reset-password", 400, email=EMAIL, otp_code=wrong, new_password="AnotherPassword!456")
    rate_limiter.reset()
    _post(api, "reset-password", 400, email=EMAIL, otp_code=code, new_password="AnotherPassword!456")


def test_make_admin_needs_a_confirmed_account(api):
    from app.manage import make_admin, remove_admin

    _register(api)
    with api.session() as db:
        with pytest.raises(SystemExit, match="No account"):
            make_admin(db, "nobody@stu.upes.ac.in")
        with pytest.raises(SystemExit, match="confirm"):
            make_admin(db, EMAIL)
    _post(api, "verify-otp", 200, email=EMAIL, otp_code=api.code_sent_to(EMAIL))
    headers = _headers(api)
    assert api.client.get("/api/v1/verification/admin/pending", headers=headers).status_code == 403
    with api.session() as db:
        make_admin(db, EMAIL.upper())
        make_admin(db, EMAIL)  # Running it twice is harmless.
    assert api.client.get("/api/v1/verification/admin/pending", headers=headers).status_code == 200
    with api.session() as db:
        remove_admin(db, EMAIL)
    assert api.client.get("/api/v1/verification/admin/pending", headers=headers).status_code == 403


def test_production_refuses_to_start_without_email():
    keys = {
        "APP_ENV": "production",
        "JWT_SECRET_KEY": "x" * 40,
        "DATA_ENCRYPTION_KEY": "another-key",
        "LOOKUP_HASH_KEY": "h" * 40,
    }
    with pytest.raises(ValidationError, match="SMTP_HOST"):
        Settings(_env_file=None, **keys)
    Settings(_env_file=None, SMTP_HOST="smtp.example.com", EMAIL_FROM="rides@example.com", **keys)
