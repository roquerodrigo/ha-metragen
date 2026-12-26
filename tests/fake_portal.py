import re
from typing import TYPE_CHECKING

from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMockResponse,
)

if TYPE_CHECKING:
    from yarl import URL

BASE_URL = "https://www.sistemametragen.com.br/metragen/Portal"
LOGIN = "AcessoAoPortal"
RESIDENT_AREA = "AreaMorador"
YEAR_FILTER = "FiltroAno"
WATER_GRID = "LeiturasMorador_Read"
GAS_GRID = "LeiturasMoradorGas_Read"

LOGIN_PAGE = (
    '<form action="/metragen/Portal/AcessoAoPortal" method="post">'
    '<input id="Morador_id" name="Morador_id" type="text" value="" />'
    '<input id="Senhaportal" name="Senhaportal" type="password" />'
    "</form>"
)
LANDING_PAGE = "<legend>Morador: Someone - Apartamento: 1234 - Bloco: 0</legend>"


def make_row(
    code: str,
    period: tuple[int, int],
    liters: str | None,
    consumption: float | None,
    cost: float | None,
) -> dict:
    """Monta uma linha do grid como o portal a envia."""
    year, month = period
    return {
        "Ano": year,
        "Mes": month,
        "Medidor": code,
        "Anterior": None,
        "Leitura": liters,
        "Anteriordiv": None,
        "Consumodiv": consumption,
        "Valordiv": cost,
        "Morador_id": 99886,
        "Liberadomorador": True,
    }


class FakePortal:
    """Responde como o portal, inclusive ao ano selecionado e à sessão expirada."""

    def __init__(self, aioclient_mock) -> None:
        self.rows: dict[str, list[dict]] = {WATER_GRID: [], GAS_GRID: []}
        self.answers: dict[str, dict] = {}
        self.accepts_credentials = True
        self.logged_in = False
        self.selected_year: int | None = None
        self.calls: list[tuple[str, dict]] = []
        aioclient_mock.post(
            re.compile(f"^{re.escape(BASE_URL)}/"), side_effect=self._answer
        )

    def forms_of(self, endpoint: str) -> list[dict]:
        return [form for name, form in self.calls if name == endpoint]

    async def _answer(self, method: str, url: URL, data):
        endpoint = url.name
        self.calls.append((endpoint, dict(data or {})))
        answer = self.answers.get(endpoint) or self._default_answer(endpoint, data)
        return AiohttpClientMockResponse(method=method, url=url, **answer)

    def _default_answer(self, endpoint: str, data) -> dict:
        if endpoint == LOGIN:
            self.logged_in = self.accepts_credentials
            return {"text": LANDING_PAGE if self.logged_in else LOGIN_PAGE}
        if endpoint == YEAR_FILTER:
            self.selected_year = int(data["ano"])
        if endpoint not in self.rows or not self.logged_in:
            return {"text": ""}
        rows = [row for row in self.rows[endpoint] if row["Ano"] == self.selected_year]
        return {"json": {"Data": rows, "Total": len(rows), "Errors": None}}
