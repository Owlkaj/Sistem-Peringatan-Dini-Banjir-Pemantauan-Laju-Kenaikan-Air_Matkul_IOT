import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings

security_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000)
    return f"{salt_val}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_val, hex_digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    expected = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(expected, hex_digest)


# Seeded RBAC accounts (hashed at module load via PBKDF2-HMAC-SHA256)
USERS_DB: Dict[str, Dict[str, str]] = {
    "admin": {
        "username": "admin",
        "full_name": "Administrator DevOps (Kelompok 5)",
        "role": "admin",
        "password_hash": hash_password("admin123", salt="unib-kel05-admin"),
    },
    "operator": {
        "username": "operator",
        "full_name": "Operator Pos Pantau BPBD",
        "role": "operator",
        "password_hash": hash_password("operator123", salt="unib-kel05-op"),
    },
    "viewer": {
        "username": "viewer",
        "full_name": "Pengamat Publik",
        "role": "viewer",
        "password_hash": hash_password("viewer123", salt="unib-kel05-view"),
    },
}


def authenticate_user(username: str, password: str) -> Optional[Dict[str, str]]:
    user = USERS_DB.get(username)
    if not user or not verify_password(password, user["password_hash"]):
        return None
    return {"username": user["username"], "full_name": user["full_name"], "role": user["role"]}


def create_access_token(username: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Dict[str, str]:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        return {"username": str(payload["sub"]), "role": str(payload["role"])}
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token JWT tidak valid atau telah kedaluwarsa",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
) -> Dict[str, str]:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autentikasi Bearer JWT diperlukan",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_access_token(credentials.credentials)


def require_roles(*allowed_roles: str):
    def _role_guard(user: Dict[str, str] = Depends(get_current_user)) -> Dict[str, str]:
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Akses ditolak: membutuhkan peran {', '.join(allowed_roles)}",
            )
        return user

    return _role_guard


def verify_ingest_auth(
    x_device_api_key: Optional[str] = Header(default=None, alias="X-Device-API-Key"),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
) -> Dict[str, str]:
    if x_device_api_key and hmac.compare_digest(x_device_api_key, settings.device_api_key):
        return {"actor": "device_api_key", "role": "device"}
    if credentials and credentials.credentials:
        user = decode_access_token(credentials.credentials)
        if user.get("role") in ("admin", "operator"):
            return {"actor": user["username"], "role": user["role"]}
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Peran tidak diizinkan melakukan ingest")
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Diperlukan X-Device-API-Key atau token JWT operator/admin",
    )
