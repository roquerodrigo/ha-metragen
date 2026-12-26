"""Falta de uma sessão autenticada no portal."""

from .api_client_error import MetragenApiClientError


class MetragenApiClientSessionExpiredError(MetragenApiClientError):
    """O portal respondeu como a quem não entrou, o que não diz nada sobre a senha."""
