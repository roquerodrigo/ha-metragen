"""Formato tipado das credenciais persistidas na config entry."""

from typing import TypedDict


class MetragenConfigData(TypedDict):
    """Formato das credenciais persistidas na config entry."""

    username: str
    password: str
