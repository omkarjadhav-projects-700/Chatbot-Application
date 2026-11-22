from __future__ import annotations

from functools import lru_cache

import chainlit as cl
from chainlit.data.sql_alchemy import SQLAlchemyDataLayer

from chatbot.core.config import get_settings


@cl.data_layer
@lru_cache(maxsize=1)
def get_data_layer() -> SQLAlchemyDataLayer:
    """Persist Chainlit users, threads, steps, elements, and feedback in Postgres."""
    return SQLAlchemyDataLayer(conninfo=get_settings().database_url)
