import base64
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from cryptography.fernet import Fernet

from app.config import settings


def _get_fernet(key: str | None = None) -> Fernet:
    raw_key = key or settings.encryption_key
    if not raw_key or raw_key == "CHANGE_ME_GENERATE_FERNET_KEY":
        # Derive a deterministic key in dev/test if user hasn't set one yet
        digest = hashlib.sha256(f"tgposter-fallback:{settings.panel_bot_token}".encode()).digest()
        raw_key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(raw_key.encode() if isinstance(raw_key, str) else raw_key)


def encrypt_secret(plaintext: str, key: str | None = None) -> str:
    return _get_fernet(key).encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str, key: str | None = None) -> str:
    return _get_fernet(key).decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def verify_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 86400,
) -> dict | None:
    """
    Verifies Telegram WebApp initData signature according to:
    https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
    Returns parsed user dict if valid, or None if invalid.
    """
    if not init_data or not bot_token:
        return None

    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        return None

    # Optional replay protection
    auth_date_raw = parsed.get("auth_date")
    if auth_date_raw and auth_date_raw.isdigit() and max_age_seconds > 0:
        if abs(time.time() - int(auth_date_raw)) > max_age_seconds:
            return None

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    computed_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(computed_hash, received_hash):
        return None

    user_raw = parsed.get("user")
    if not user_raw:
        return None
    try:
        return json.loads(user_raw)
    except json.JSONDecodeError:
        return None


def is_user_allowed(user_id: int) -> bool:
    allowed = settings.allowed_ids_set
    if not allowed:
        return False
    return user_id in allowed
