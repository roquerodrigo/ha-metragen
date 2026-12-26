"""Revisão de uma série guardada com o que o portal informa agora."""

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .series_row import MetragenSeriesRow

if TYPE_CHECKING:
    from collections.abc import Iterable
    from datetime import datetime

    from .listed_month import MetragenListedMonth

type _Month = tuple[int, int]


def revise_series(
    stored: Iterable[MetragenSeriesRow],
    listed: Iterable[MetragenListedMonth],
    previously_listed: Iterable[MetragenListedMonth],
    *,
    digits: int,
) -> list[MetragenSeriesRow]:
    """
    Retorna as linhas a gravar: as novas e as que mudam de estado ou de soma.

    Um mês guardado mantém o que acrescenta à soma, inclusive um ajuste que o usuário
    fez à mão, até o portal mudar o valor dele. Como a soma é acumulada, um mês
    corrigido ou publicado com atraso muda também todas as linhas depois dele.
    """
    stored_by_month = {month_of(row.start): row for row in stored}
    listed_by_month = {month_of(month.start): month for month in listed}
    previous_by_month = {month_of(month.start): month for month in previously_listed}
    revised: list[MetragenSeriesRow] = []
    total = 0.0
    previous_total = 0.0
    for key in sorted(stored_by_month.keys() | listed_by_month.keys()):
        row = stored_by_month.get(key)
        month = listed_by_month.get(key)
        if month is not None and (
            row is None or _has_changed(month, row, previous_by_month.get(key))
        ):
            total += month.value
        elif row is not None:
            total += row.total - previous_total
        if row is not None:
            previous_total = row.total
        updated = _updated_row(row, month, round(total, digits))
        if updated != row:
            revised.append(updated)
    return revised


def month_of(start: datetime) -> _Month:
    """
    Retorna o ano e o mês de uma linha, seja qual for o fuso em que foi gravada.

    A meia-noite local que inicia um mês fica a menos de um dia do começo dele em UTC.
    Sem isso, uma mudança de fuso no Home Assistant duplicaria os meses guardados.
    """
    day_after = dt_util.as_utc(start) + timedelta(days=1)
    return day_after.year, day_after.month


def _has_changed(
    month: MetragenListedMonth,
    row: MetragenSeriesRow,
    previous: MetragenListedMonth | None,
) -> bool:
    """
    Indica se o portal mudou o mês desde que a linha foi gravada.

    O estado guardado é o que o portal informava. Na série de consumo ele é a leitura,
    então um consumo corrigido com a mesma leitura só aparece na comparação com a
    consulta anterior.
    """
    return (month.state is not None and month.state != row.state) or (
        previous is not None and month.value != previous.value
    )


def _updated_row(
    row: MetragenSeriesRow | None, month: MetragenListedMonth | None, total: float
) -> MetragenSeriesRow:
    """Junta a linha guardada, se houver, ao que o portal informa do mês."""
    sources = [source for source in (month, row) if source is not None]
    return MetragenSeriesRow(
        start=sources[-1].start,
        state=next(
            (source.state for source in sources if source.state is not None), None
        ),
        total=total,
    )
