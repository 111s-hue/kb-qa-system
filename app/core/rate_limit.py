from collections import defaultdict, deque
from time import monotonic

from app.config import get_settings
from app.core.errors import AppError


class LoginRateLimiter:
    """单 API worker 的轻量登录限速器。生产部署固定单 worker。"""

    def __init__(self) -> None:
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = monotonic()
        window = self._attempts[key]
        while window and now - window[0] >= 60:
            window.popleft()
        if len(window) >= get_settings().login_attempts_per_minute:
            raise AppError(429, "登录尝试过于频繁，请稍后再试")
        window.append(now)

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)


login_rate_limiter = LoginRateLimiter()
