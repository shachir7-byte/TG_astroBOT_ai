import time
from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject

from app.models import async_session_maker, UserRepo


class ActivityMiddleware(BaseMiddleware):
    """Updates user's last_active_at timestamp in DB at most once per 60 seconds."""

    def __init__(self, throttle_seconds: int = 60):
        super().__init__()
        self.throttle_seconds = throttle_seconds
        self._last_seen: Dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = None
        if isinstance(event, (Message, CallbackQuery)) and event.from_user:
            user = event.from_user

        if user and not user.is_bot:
            now_mono = time.monotonic()
            prev = self._last_seen.get(user.id, 0.0)
            if now_mono - prev >= self.throttle_seconds:
                self._last_seen[user.id] = now_mono
                try:
                    async with async_session_maker() as session:
                        repo = UserRepo(session)
                        await repo.touch_activity(user.id)
                        await session.commit()
                except Exception:
                    pass

        return await handler(event, data)
