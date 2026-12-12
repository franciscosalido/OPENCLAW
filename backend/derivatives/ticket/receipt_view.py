"""Visão de leitura do recibo de uma boleta: confere a cadeia e traduz cada evento, sem decidir."""
import json
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Final, Literal, Self

from pydantic import BeforeValidator, Field, model_validator

from backend.derivatives.ticket.models import Instant, Money, PositiveInt, _Frozen
from backend.derivatives.ticket.receipt import ReceiptError, ReceiptEvent, dump_rows, load_rows
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.state import Event, OrderState, TicketState
from backend.derivatives.ticket.view import NOTICE

RECEIPT_VIEW_FORMAT: Final = 1
EVENT_LABELS_PT: Final = {
    Event.DIVERGENCE: "Divergência", Event.EXTERNAL: "Fato externo", Event.PAUSE: "Pausa",
    Event.RESUME: "Retomada", Event.PREVIEW: "Prévia", Event.ARM: "Gatilho armado",
    Event.TRIGGER: "Gatilho atingido", Event.CONFIRM: "Confirmação", Event.DENY: "Boleta negada",
    Event.START: "Início da execução", Event.COMPLETE: "Conclusão", Event.STOP: "Parada",
    Event.EXPIRE: "Boleta expirada", Event.UNCERTAIN: "Estado incerto",
    Event.RECONCILE: "Conciliação", Event.REQUEST_CANCEL: "Pedido de cancelamento",
    Event.VENUE_LIVE: "Ordem aberta", Event.VENUE_PARTIAL: "Execução parcial",
    Event.VENUE_FILL: "Execução total", Event.VENUE_CANCELLED: "Ordem cancelada",
    Event.VENUE_CANCEL_REJECTED_LIVE: "Cancelamento recusado, ordem aberta",
    Event.VENUE_CANCEL_REJECTED_PARTIAL: "Cancelamento recusado, ordem parcial",
    Event.VENUE_EXPIRED: "Ordem expirada", Event.VENUE_REJECTED: "Ordem rejeitada",
}
SHOWN: Final = frozenset({
    "ticket", "state", "order_id", "execution", "quantity", "price", "reason", "fact"})
KEPT: Final = frozenset({
    "decision", "request", "protection", "origin", "gross", "report", "filled", "series",
    "evidence"})
_FILLS = (Event.VENUE_PARTIAL, Event.VENUE_FILL)


class ReceiptViewRefusal(ValueError):
    """A cadeia confere, mas esta versão da visão não sabe ler o conteúdo."""


class Integrity(StrEnum):
    """Resultado da conferência da cadeia de hashes."""

    INTACT = "INTEGRO"
    TAMPERED = "ADULTERADO"


def _integer_only(value: object) -> object:
    if type(value) is not int:
        raise ValueError("formato exige inteiro")
    return value


class ReceiptEntry(_Frozen):
    """Um evento do recibo: o que a visão mostra e o nome do que ela guarda sem mostrar.

    `nao_exibidos` lista os campos que estão no evento, entram no hash e não são traduzidos
    aqui. Ausência de um campo é `None`, nunca zero.
    """

    seq: PositiveInt
    instante: Instant
    evento: Event
    rotulo: str
    estado_boleta: TicketState | None
    ordem: str | None
    estado_ordem: OrderState | None
    execucao: str | None
    quantidade: PositiveInt | None
    preco: Annotated[Money, Field(gt=0)] | None
    versao: PositiveInt | None
    resumo: str | None
    motivo: str | None
    fato: str | None
    nao_exibidos: tuple[str, ...]
    hash: str

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        fill = [part is not None for part in (self.execucao, self.quantidade, self.preco)]
        if any(fill) != all(fill) or all(fill) != (self.evento in _FILLS):
            raise ValueError("execução, quantidade e preço existem juntos, e só em execução")
        if (self.versao is None) != (self.evento is not Event.PREVIEW) or (
                (self.resumo is None) != (self.versao is None)):
            raise ValueError("versão e resumo existem juntos, e só em prévia")
        if self.estado_ordem is not None and (self.ordem is None
                                              or self.estado_boleta is not None):
            raise ValueError("estado de ordem exige a ordem e exclui o estado da boleta")
        return self


class ReceiptView(_Frozen):
    """Recibo de uma boleta com a conferência da cadeia à vista.

    Adulterado não mostra evento algum: contagem e cabeça ficam ausentes, com o motivo literal.
    Sem âncora, a conferência prova os elos; só uma âncora externa prova que nada foi cortado
    do fim.
    """

    formato: Annotated[Literal[1], BeforeValidator(_integer_only)]
    aviso: str
    boleta: str
    integridade: Integrity
    motivo: str | None
    ancora: str | None
    eventos: PositiveInt | None
    cabeca: str | None
    linhas: tuple[ReceiptEntry, ...]

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if self.integridade is Integrity.TAMPERED:
            if not self.motivo or self.linhas or self.eventos is not None or self.cabeca:
                raise ValueError("recibo adulterado mostra só o motivo")
            return self
        if (self.motivo is not None or not self.linhas or self.eventos != len(self.linhas)
                or self.cabeca != self.linhas[-1].hash
                or [line.seq for line in self.linhas] != list(range(1, len(self.linhas) + 1))
                or self.ancora not in (None, self.cabeca)):
            raise ValueError("recibo íntegro traz todos os eventos, em ordem, e a cabeça")
        return self


def _text(fields: dict[str, object], key: str) -> str | None:
    value = fields.get(key)
    if value is not None and (not isinstance(value, str) or not value):
        raise ReceiptViewRefusal(f"campo {key} não é texto")
    return value


def _entry(ticket: str, event: ReceiptEvent) -> ReceiptEntry:
    common = {"seq": event.seq, "instante": event.ts, "evento": event.kind,
              "rotulo": EVENT_LABELS_PT[event.kind], "hash": event.hash}
    blank = dict.fromkeys(("estado_boleta", "ordem", "estado_ordem", "execucao", "quantidade",
                           "preco", "versao", "resumo", "motivo", "fato"))
    if event.kind is Event.PREVIEW:
        preview = event.read_preview()
        return ReceiptEntry.model_validate(common | blank | {
            "versao": preview.version, "resumo": preview.digest, "nao_exibidos": ("preview",)})
    fields: dict[str, object] = json.loads(event.payload)
    if unknown := sorted(set(fields) - SHOWN - KEPT):
        raise ReceiptViewRefusal("campo desconhecido no recibo: " + ", ".join(unknown))
    if fields.get("ticket") != ticket:
        raise ReceiptViewRefusal("evento de outra boleta")
    order, state = _text(fields, "order_id"), _text(fields, "state")
    quantity, price = fields.get("quantity"), _text(fields, "price")
    if quantity is not None and type(quantity) is not int:
        raise ReceiptViewRefusal("campo quantity não é inteiro")
    try:
        amount = None if price is None else Decimal(price)
        if amount is not None and str(amount) != price:
            raise InvalidOperation
        return ReceiptEntry.model_validate(common | {
            "estado_boleta": TicketState(state) if state and order is None else None,
            "ordem": order,
            "estado_ordem": OrderState(state) if state and order is not None else None,
            "execucao": _text(fields, "execution"), "quantidade": quantity, "preco": amount,
            "versao": None, "resumo": None, "motivo": _text(fields, "reason"),
            "fato": _text(fields, "fact"), "nao_exibidos": tuple(sorted(set(fields) & KEPT))})
    except ReceiptViewRefusal:
        raise
    except (ValueError, InvalidOperation) as exc:
        raise ReceiptViewRefusal(f"evento {event.seq} com conteúdo inesperado") from exc


def receipt_rows_view(ticket: str, lines: Iterable[str], *,
                      expected_head: str | None = None) -> ReceiptView:
    """Confere as linhas com `load_rows` e, só se a cadeia fechar, traduz os eventos."""
    try:
        events = load_rows(lines, expected_head=expected_head)
    except ReceiptError as exc:
        return ReceiptView(
            formato=RECEIPT_VIEW_FORMAT, aviso=NOTICE, boleta=ticket,
            integridade=Integrity.TAMPERED, motivo=str(exc), ancora=expected_head,
            eventos=None, cabeca=None, linhas=())
    entries = tuple(_entry(ticket, event) for event in events)
    return ReceiptView(
        formato=RECEIPT_VIEW_FORMAT, aviso=NOTICE, boleta=ticket, integridade=Integrity.INTACT,
        motivo=None, ancora=expected_head, eventos=len(entries), cabeca=events[-1].hash,
        linhas=entries)


def receipt_view(session: ReplaySession, ticket: str) -> ReceiptView:
    """Recibo da boleta aberta, pelo mesmo caminho das linhas gravadas; não altera a sessão."""
    return receipt_rows_view(ticket, dump_rows(session.receipt(ticket)))
