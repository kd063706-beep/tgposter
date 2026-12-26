from app.services.error_classifier import classify_send_error


class SlowModeWaitError(Exception):
    def __init__(self, seconds: int):
        self.seconds = seconds
        super().__init__(f"A wait of {seconds} seconds is required")


class FloodWaitError(Exception):
    def __init__(self, seconds: int):
        self.seconds = seconds
        super().__init__(f"Flood wait {seconds} seconds")


class ChatWriteForbiddenError(Exception):
    pass


class TelegramForbiddenError(Exception):
    pass


def test_classify_slowmode_is_temporary():
    res = classify_send_error(SlowModeWaitError(45))
    assert res.kind == "temporary"
    assert res.cooldown_seconds == 50


def test_classify_floodwait_is_temporary():
    res = classify_send_error(FloodWaitError(120))
    assert res.kind == "temporary"
    assert res.cooldown_seconds == 125


def test_classify_write_forbidden_is_permanent():
    res = classify_send_error(ChatWriteForbiddenError("You can't write in this chat"))
    assert res.kind == "permanent"
    assert res.cooldown_seconds == 0


def test_classify_bot_kicked_is_permanent():
    res = classify_send_error(TelegramForbiddenError("Forbidden: bot was kicked from the supergroup chat"))
    assert res.kind == "permanent"
