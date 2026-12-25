import os
import secrets
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from .database import ROOT, HOSTED


def signing_key():
    key = os.getenv("SECRET_KEY", "").strip()
    if key and len(key) >= 32:
        return key
    if HOSTED or key:
        raise RuntimeError("Set SECRET_KEY to a random string of at least 32 characters.")
    path = ROOT / ".local-key"
    if not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            out.write(secrets.token_urlsafe(48))
    return path.read_text().strip()


SECRET_KEY = signing_key()
LIFETIME = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))


def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain_password, hashed_password):
    encoded = plain_password.encode()
    return len(encoded) <= 72 and bcrypt.checkpw(encoded, hashed_password.encode())


def create_access_token(data):
    expires = datetime.now(timezone.utc) + timedelta(minutes=LIFETIME)
    return jwt.encode({**data, "exp": expires}, SECRET_KEY, algorithm="HS256")


def decode_access_token(token):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=["HS256"], options={"require": ["sub", "exp"]})
    except jwt.InvalidTokenError:
        return None
