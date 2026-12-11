import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import User

_PBKDF2_ROUNDS = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2${_PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, rounds, salt, digest = stored.split("$")
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
    return hmac.compare_digest(check.hex(), digest)


def create_token(user: User) -> tuple[str, int]:
    exp = datetime.now(timezone.utc) + timedelta(days=config.JWT_TTL_DAYS)
    token = jwt.encode({"sub": str(user.id), "tenant_id": user.tenant_id, "exp": exp}, config.JWT_SECRET, algorithm="HS256")
    return token, int(exp.timestamp() * 1000)


_bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(401, "Unauthorized")
    try:
        payload = jwt.decode(creds.credentials, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid token")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "Unauthorized")
    return user


def _fernet() -> Fernet:
    key = config.FERNET_KEY or base64.urlsafe_b64encode(hashlib.sha256(config.JWT_SECRET.encode()).digest()).decode()
    return Fernet(key)


def encrypt_secrets(values: dict) -> str | None:
    return _fernet().encrypt(json.dumps(values).encode()).decode() if values else None


def decrypt_secrets(token: str | None) -> dict:
    return json.loads(_fernet().decrypt(token.encode())) if token else {}
