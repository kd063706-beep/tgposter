from datetime import datetime, timezone
from typing import Annotated, Literal
from pydantic import BaseModel, Field, PlainSerializer


def _serialize_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UtcDateTime = Annotated[datetime, PlainSerializer(_serialize_utc, return_type=str)]


# === Accounts ===

class AccountOut(BaseModel):
    id: int
    account_type: Literal["userbot", "bot"]
    label: str
    telegram_id: int | None = None
    username: str | None = None
    phone: str | None = None
    is_active: bool
    created_at: UtcDateTime

    model_config = {"from_attributes": True}


class BotAccountCreate(BaseModel):
    token: str = Field(..., min_length=10)
    label: str | None = None


class UserbotStartLoginRequest(BaseModel):
    phone: str = Field(..., min_length=5)


class UserbotStartLoginResponse(BaseModel):
    login_token: str
    message: str


class UserbotVerifyCodeRequest(BaseModel):
    login_token: str
    code: str = Field(..., min_length=3)


class UserbotVerifyPasswordRequest(BaseModel):
    login_token: str
    password: str = Field(..., min_length=1)


class UserbotLoginResult(BaseModel):
    status: Literal["authorized", "password_required"]
    account: AccountOut | None = None
    message: str = ""


# === Chats & Folders ===

class ChatOut(BaseModel):
    id: int
    account_id: int
    tg_chat_id: int
    title: str
    username: str | None = None
    chat_type: str
    status: str
    cooldown_until: UtcDateTime | None = None
    last_error: str | None = None
    updated_at: UtcDateTime
    folder_ids: list[int] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ManualChatCreate(BaseModel):
    account_id: int
    chat_ref: str = Field(..., description="Username (@channel) или числовой chat_id")


class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    chat_ids: list[int] = Field(default_factory=list)


class FolderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    chat_ids: list[int] | None = None


class FolderOut(BaseModel):
    id: int
    name: str
    chat_ids: list[int] = Field(default_factory=list)
    created_at: UtcDateTime


# === Posts ===

class PostMediaOut(BaseModel):
    id: int
    media_type: str
    file_name: str
    mime_type: str | None = None
    position: int
    url: str


class PostCreate(BaseModel):
    title: str = Field(default="Новый пост", max_length=255)
    text: str = ""
    parse_mode: Literal["HTML", "plain"] = "HTML"
    publish_mode: Literal["copy", "forward"] = "copy"


class PostUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    text: str | None = None
    parse_mode: Literal["HTML", "plain"] | None = None
    publish_mode: Literal["copy", "forward"] | None = None


class PostOut(BaseModel):
    id: int
    title: str
    text: str
    parse_mode: str
    publish_mode: str
    source_chat_id: int | None = None
    source_chat_username: str | None = None
    source_message_id: int | None = None
    can_forward: bool = False
    media: list[PostMediaOut] = Field(default_factory=list)
    created_at: UtcDateTime
    updated_at: UtcDateTime


# === Campaigns ===

class CampaignCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    is_active: bool = False
    interval_minutes: int = Field(default=60, ge=1, le=43200)
    jitter_minutes: int = Field(default=0, ge=0, le=1440)
    delay_min_sec: int = Field(default=5, ge=0, le=300)
    delay_max_sec: int = Field(default=15, ge=0, le=600)
    rotation_mode: Literal["round_robin", "random", "all"] = "round_robin"
    add_promo_footer: bool = True
    post_ids: list[int] = Field(default_factory=list)
    chat_ids: list[int] = Field(default_factory=list)
    folder_ids: list[int] = Field(default_factory=list)


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    interval_minutes: int | None = Field(default=None, ge=1, le=43200)
    jitter_minutes: int | None = Field(default=None, ge=0, le=1440)
    delay_min_sec: int | None = Field(default=None, ge=0, le=300)
    delay_max_sec: int | None = Field(default=None, ge=0, le=600)
    rotation_mode: Literal["round_robin", "random", "all"] | None = None
    add_promo_footer: bool | None = None
    post_ids: list[int] | None = None
    chat_ids: list[int] | None = None
    folder_ids: list[int] | None = None


class CampaignOut(BaseModel):
    id: int
    name: str
    is_active: bool
    interval_minutes: int
    jitter_minutes: int
    delay_min_sec: int
    delay_max_sec: int
    rotation_mode: str
    add_promo_footer: bool = True
    last_post_index: int
    next_run_at: UtcDateTime | None = None
    last_run_at: UtcDateTime | None = None
    post_ids: list[int] = Field(default_factory=list)
    chat_ids: list[int] = Field(default_factory=list)
    folder_ids: list[int] = Field(default_factory=list)
    created_at: UtcDateTime


# === Logs ===

class SendLogOut(BaseModel):
    id: int
    campaign_id: int | None = None
    post_id: int | None = None
    account_id: int | None = None
    chat_id: int | None = None
    chat_title: str
    status: str
    error_message: str | None = None
    created_at: UtcDateTime

    model_config = {"from_attributes": True}
