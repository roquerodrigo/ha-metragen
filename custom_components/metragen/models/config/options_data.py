"""Formato tipado das opções graváveis pelo options flow."""

from typing import TypedDict


class MetragenOptionsData(TypedDict, total=False):
    """Formato das opções graváveis pelo options flow."""

    scan_interval: float
