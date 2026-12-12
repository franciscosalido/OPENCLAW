"""Visão de leitura das posições da conta de uma boleta: a foto inicial e o que ela executou."""
import json
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Final, Literal, Self

from pydantic import BeforeValidator, model_validator

from backend.derivatives.ticket.models import Instant, Money, PositiveInt, Side, _Frozen
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.view import NOTICE, SIDE_LABELS_PT

POSITIONS_VIEW_FORMAT: Final = 1


class PositionsRefusal(ValueError):
    """A posição não pode ser mostrada sem inventar uma regra de consolidação."""


class Standing(StrEnum):
    """Sentido do saldo da série."""

    LONG = "COMPRADA"
    SHORT = "VENDIDA"
    FLAT = "ZERADA"


def _integer_only(value: object) -> object:
    if type(value) is not int:
        raise ValueError("formato exige inteiro")
    return value


class Movement(_Frozen):
    """O que esta boleta executou na série: lado, unidades e a média que o motor informa."""

    lado: Side
    lado_rotulo: str
    quantidade: PositiveInt
    preco_medio: Decimal


class PositionRow(_Frozen):
    """Série com saldo na foto inicial ou com execução desta boleta, em unidades.

    Série sem saldo e sem execução não tem linha: ausência não é saldo zero.
    """

    serie: str
    ativo: str
    tipo: Literal["CALL", "PUT"]
    modalidade: Literal["AMERICAN", "EUROPEAN"] | None
    strike: Money
    vencimento: date
    multiplicador: PositiveInt
    saldo_inicial: int
    movimento: Movement | None
    saldo: int
    situacao: Standing

    @model_validator(mode="after")
    def _adds_up(self) -> Self:
        moved = self.movimento
        delta = 0 if moved is None else (
            moved.quantidade if moved.lado is Side.BUY else -moved.quantidade)
        if self.saldo != self.saldo_inicial + delta:
            raise ValueError("saldo não fecha com a foto inicial e o movimento")
        if not self.saldo_inicial and moved is None:
            raise ValueError("linha sem saldo inicial e sem movimento")
        expected = (Standing.LONG if self.saldo > 0 else
                    Standing.SHORT if self.saldo < 0 else Standing.FLAT)
        if self.situacao is not expected:
            raise ValueError("situação diferente do sinal do saldo")
        return self


class PositionsView(_Frozen):
    """Posições simuladas da conta, vistas de uma boleta, no instante do replay."""

    formato: Annotated[Literal[1], BeforeValidator(_integer_only)]
    aviso: str
    boleta: str
    conta: str
    instante: Instant
    linhas: tuple[PositionRow, ...]


def positions_view(session: ReplaySession, ticket: str, now: datetime) -> PositionsView:
    """Projeta a foto inicial e as execuções da boleta; não altera sessão, motor nem recibo."""
    session.check_time(now)
    engine = session.engine(ticket)
    position = engine.reading(now).position
    tickets = session.summary()["boletas"]
    assert isinstance(tickets, dict)
    shared = sorted(name for name, body in tickets.items()
                    if name != ticket and body["conta"] == position.account)
    if shared:
        raise PositionsRefusal("outra boleta na mesma conta: " + ", ".join(shared))
    facts = [json.loads(event.payload) for event in session.facts.events]
    if noticed := sorted({f["symbol"] for f in facts if f["account"] == position.account}):
        raise PositionsRefusal("fato externo na conta, saldo desconhecido: " + ", ".join(noticed))
    done = {leg.symbol: leg for leg in engine.legs() if leg.executed}
    if stray := sorted(set(done) - {row.symbol for row in position.holdings}):
        raise PositionsRefusal("execução em série fora da foto: " + ", ".join(stray))
    rows = []
    for row in position.holdings:
        leg = done.get(row.symbol)
        if not row.balance and leg is None:
            continue
        moved, balance = None, row.balance
        if leg is not None:
            assert leg.average is not None
            moved = Movement(lado=leg.side, lado_rotulo=SIDE_LABELS_PT[leg.side],
                             quantidade=leg.executed, preco_medio=leg.average)
            balance += leg.executed if leg.side is Side.BUY else -leg.executed
        rows.append(PositionRow(
            serie=row.symbol, ativo=row.underlying, tipo=row.kind, modalidade=row.style,
            strike=row.strike, vencimento=row.expiry, multiplicador=row.multiplier,
            saldo_inicial=row.balance, movimento=moved, saldo=balance,
            situacao=(Standing.LONG if balance > 0 else
                      Standing.SHORT if balance < 0 else Standing.FLAT)))
    return PositionsView(formato=POSITIONS_VIEW_FORMAT, aviso=NOTICE, boleta=ticket,
                         conta=position.account, instante=now, linhas=tuple(rows))
