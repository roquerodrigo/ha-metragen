"""Leitura das respostas do portal, a única parte que conhece os nomes delas."""

from .meters_parser import parse_meters

__all__ = ["parse_meters"]
