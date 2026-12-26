"""Classes de exceção do cliente da API do metragen."""

from .api_client_authentication_error import (
    MetragenApiClientAuthenticationError,
)
from .api_client_communication_error import (
    MetragenApiClientCommunicationError,
)
from .api_client_error import MetragenApiClientError
from .api_client_session_expired_error import MetragenApiClientSessionExpiredError

__all__ = [
    "MetragenApiClientAuthenticationError",
    "MetragenApiClientCommunicationError",
    "MetragenApiClientError",
    "MetragenApiClientSessionExpiredError",
]
