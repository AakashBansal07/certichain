"""University login. Returns a short-lived JWT; the wallet key stays on the server, encrypted."""
import datetime
import functools

import bcrypt
import jwt
from flask import Blueprint, current_app, g, jsonify, request

from extensions import limiter
from utils.errors import ApiError, unauthenticated

bp = Blueprint("auth", __name__)
TOKEN_MINUTES = 30


def make_token(secret, university) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    return jwt.encode(
        {"sub": university["wallet_address"], "iat": now,
         "exp": now + datetime.timedelta(minutes=TOKEN_MINUTES)},
        secret, algorithm="HS256",
    )


def require_auth(fn):
    """Reads `Authorization: Bearer <jwt>` (header, not cookie, so no CSRF surface)."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        svc = current_app.extensions["svc"]
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            raise unauthenticated()
        try:
            claims = jwt.decode(header[7:], svc.cfg.jwt_secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            raise unauthenticated("Your session expired. Sign in again.")
        except jwt.InvalidTokenError:
            raise unauthenticated()
        if claims.get("role", "university") != "university":
            raise unauthenticated()
        uni = svc.db.university_by_wallet(claims["sub"])
        if uni is None:
            raise unauthenticated()
        g.university = uni
        return fn(*args, **kwargs)
    return wrapper


@bp.post("/auth/login")
@limiter.limit("5 per minute")
def login():
    svc = current_app.extensions["svc"]
    data = request.get_json(silent=True) or {}
    email, password = str(data.get("email", "")), str(data.get("password", ""))
    uni = svc.db.university_by_email(email) if email else None
    ok = uni is not None and len(password.encode()) <= 72 and bcrypt.checkpw(password.encode(), uni["password_hash"].encode())
    if not ok:  # same message for unknown email and wrong password
        raise ApiError("UNAUTHENTICATED", "Email or password is incorrect.", 401)
    return jsonify({
        "status": "success",
        "token": make_token(svc.cfg.jwt_secret, uni),
        "expires_in": TOKEN_MINUTES * 60,
        "university": {"name": uni["name"], "address": uni["wallet_address"]},
    })


@bp.get("/auth/me")
@require_auth
def me():
    uni = g.university
    return jsonify({"status": "success",
                    "university": {"name": uni["name"], "address": uni["wallet_address"]}})
