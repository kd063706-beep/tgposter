import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

from cryptography.fernet import Fernet

from app.security import decrypt_secret, encrypt_secret, verify_telegram_init_data


def _build_init_data(user: dict, bot_token: str, auth_date: int | None = None) -> str:
    params = {
        "auth_date": str(auth_date or int(time.time())),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(user, separators=(",", ":")),
    }
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    sig = hmac.new(secret_key, data_check.encode(), hashlib.sha256).hexdigest()
    params["hash"] = sig
    return urlencode(params)


def test_encrypt_decrypt_roundtrip():
    key = Fernet.generate_key().decode()
    secret = "1BVtsOHwBu-super-secret-telethon-session"
    encrypted = encrypt_secret(secret, key=key)
    assert encrypted != secret
    assert decrypt_secret(encrypted, key=key) == secret


def test_verify_telegram_init_data_valid():
    token = "123456:TEST_BOT_TOKEN"
    init_data = _build_init_data({"id": 777888, "first_name": "Alex"}, token)
    user = verify_telegram_init_data(init_data, token)
    assert user is not None
    assert user["id"] == 777888


def test_verify_telegram_init_data_invalid_token():
    init_data = _build_init_data({"id": 777888}, "123456:REAL_TOKEN")
    assert verify_telegram_init_data(init_data, "123456:WRONG_TOKEN") is None
