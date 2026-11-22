from __future__ import annotations

import chainlit as cl


class AccessService:
    @staticmethod
    def current_user() -> cl.User:
        user = cl.user_session.get("user")
        if user is None or not getattr(user, "identifier", None):
            raise PermissionError("Authentication required. Sign in with GitHub first.")
        return user

    @classmethod
    def current_user_id(cls) -> str:
        user = cls.current_user()
        return str(user.identifier)
