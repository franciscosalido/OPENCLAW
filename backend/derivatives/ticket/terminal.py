"""Terminal da boleta em replay: o humano confirma uma versão exata digitando o resumo dela."""
import re
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from decimal import Decimal

from pydantic import ValidationError

from backend.derivatives.ticket.engine import EngineRefusal
from backend.derivatives.ticket.gate import DecisionRefusal, HumanDecision
from backend.derivatives.ticket.guards import DeadlineRefusal
from backend.derivatives.ticket.models import EditableField, FieldRef, Preview, Side
from backend.derivatives.ticket.replay import ReplayEvent
from backend.derivatives.ticket.screen import (
    clock, execution_lines, guard_text, status_text, verification_text,
)
from backend.derivatives.ticket.sequencing import SequenceRefusal
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.state import ORDER_LABELS_PT, Event, OrderState
from backend.derivatives.ticket.view import TicketView, ticket_view

SHORT = 12
HELP = ("Comandos: confirmar <versão> <resumo> | alterar <série> preco <valor> | "
        "alterar <série> quantidade <n> | alterar limite <valor> | "
        "montar <perna> <série> <compra|venda> <preço> | cancelar <ordem> | avancar | sair")
_REFUSALS = (EngineRefusal, DecisionRefusal, SequenceRefusal, DeadlineRefusal)
_LEG_FIELDS = {"preco": EditableField.LIMIT_PRICE, "quantidade": EditableField.QUANTITY}
_SIDES = {"compra": Side.BUY, "venda": Side.SELL}
_WHOLE = re.compile(r"[0-9]{1,9}")
_MONEY = re.compile(r"-?[0-9]+(?:[.,][0-9]+)?")


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.casefold())
    return "".join(ch for ch in folded if not unicodedata.combining(ch))


def _reason(exc: Exception) -> str:
    if not isinstance(exc, ValidationError):
        return str(exc)
    message = str(exc.errors()[0]["msg"])
    own = message.startswith("Value error, ")
    return message.removeprefix("Value error, ") if own else "valor fora do permitido"


type Decide = Callable[[Preview, datetime, int], HumanDecision]
type Revoke = Callable[[str, datetime, int], HumanDecision]


class Terminal:
    """Aplica, no instante corrente do replay, os comandos digitados para uma boleta.

    Não emite decisão: recebe de quem o abre a função que a emite para uma prévia escolhida.
    """

    def __init__(self, session: ReplaySession, ticket: str, now: datetime, *, decide: Decide,
                 revoke: Revoke, seq: int, tape: Sequence[ReplayEvent],
                 say: Callable[[str], None], draw: Callable[[TicketView], None]) -> None:
        self._session, self._ticket, self._now = session, ticket, now
        self._decide, self._revoke, self._seq, self._tape = decide, revoke, seq, tape
        self._say, self._draw, self._count = say, draw, 0
        self._pending: list[str] = []

    def _versions(self) -> list[Preview]:
        events = self._session.receipt(self._ticket).events
        return [event.read_preview() for event in events if event.kind is Event.PREVIEW]

    def show(self) -> None:
        """Diz o estado da boleta numa linha e redesenha a tela."""
        states = self._session.engine(self._ticket).orders
        for order in [name for name in self._pending
                      if states[name] is not OrderState.CANCEL_REQUESTED]:
            self._pending.remove(order)
            self._say(f"Cancelamento confirmado: ordem {order}."
                      if states[order] is OrderState.CANCELLED else
                      f"O cancelamento da ordem {order} não valeu: ela está "
                      f"«{ORDER_LABELS_PT[states[order]]}».")
        view = ticket_view(self._session, self._ticket, self._now)
        self._say(f"{view.boleta} · {view.rotulo} · versão {view.versao} · resumo "
                  f"{view.resumo[:SHORT]} · {clock(view.instante)} · {status_text(view)[0]}")
        if view.mercado.nivel != "OK":
            self._say(f"Mercado para esta boleta: {guard_text(view.mercado)}")
        if warning := verification_text(view):
            self._say(warning)
        for line in execution_lines(view):
            self._say(line)
        self._draw(view)

    def _confirm(self, number: str, token: str) -> None:
        versions = {preview.version: preview for preview in self._versions()}
        current = versions[max(versions)]
        chosen = versions.get(int(number)) if _WHOLE.fullmatch(number) else None
        if chosen is None:
            self._say("Versão desconhecida nesta boleta. Nada foi enviado ao motor.")
            return
        if len(token) < SHORT or not chosen.digest.startswith(token):
            self._say(f"O resumo digitado não é o da versão {chosen.version}: confira os "
                      f"{SHORT} caracteres da tela. Nada foi enviado ao motor.")
            return
        self._count += 1
        try:
            decision = self._decide(chosen, self._now, self._count)
            self._session.engine(self._ticket).confirm(decision, self._now)
        except _REFUSALS as exc:
            self._say(f"Recusada pelo motor: {_reason(exc)}.")
            if chosen.version != current.version:
                self._say(f"Você confirmou a versão {chosen.version}; a boleta está na versão "
                          f"{current.version} (resumo {current.digest[:SHORT]}).")
            return
        self._say(f"Confirmada a versão {chosen.version} (resumo {chosen.digest[:SHORT]}).")

    def _edit(self, words: list[str]) -> None:
        symbols = [leg.symbol.casefold() for leg in self._versions()[-1].legs]
        if len(words) == 2 and words[0] == "limite":
            field, index, text = EditableField.NET_LIMIT, None, words[1]
        elif len(words) == 3 and words[1] in _LEG_FIELDS:
            field, text = _LEG_FIELDS[words[1]], words[2]
            index = symbols.index(words[0]) if words[0] in symbols else -1
        else:
            self._say(HELP)
            return
        whole = field is EditableField.QUANTITY
        if index == -1 or not (_WHOLE if whole else _MONEY).fullmatch(text):
            self._say("Alteração recusada: série ou valor inválido.")
            return
        value = int(text) if whole else Decimal(text.replace(",", "."))
        try:
            self._session.engine(self._ticket).edit(FieldRef(field, index), value, self._now)
        except (ValidationError, *_REFUSALS) as exc:
            self._say(f"Alteração recusada: {_reason(exc)}.")
            return
        self._say("Alteração aceita: versão nova; a confirmação anterior não vale.")

    def _assemble(self, leg: str, series: str, side: str, price: str) -> None:
        """Troca série, lado e preço-limite de uma perna numa versão só; o motor valida."""
        symbols = [item.symbol.casefold() for item in self._versions()[-1].legs]
        if leg not in symbols or side not in _SIDES or not _MONEY.fullmatch(price):
            self._say("Montagem recusada: perna, lado ou preço inválido.")
            return
        index = symbols.index(leg)
        changes: dict[FieldRef, object] = {
            FieldRef(EditableField.SYMBOL, index): series,
            FieldRef(EditableField.SIDE, index): _SIDES[side],
            FieldRef(EditableField.LIMIT_PRICE, index): Decimal(price.replace(",", "."))}
        try:
            self._session.engine(self._ticket).edit_many(changes, self._now)
        except (ValidationError, *_REFUSALS) as exc:
            self._say(f"Montagem recusada: {_reason(exc)}.")
            return
        self._say("Montagem aceita: versão nova; a confirmação anterior não vale.")

    def _cancel(self, name: str) -> None:
        engine = self._session.engine(self._ticket)
        known = {order.casefold(): order for order in engine.orders}
        if name not in known:
            self._say("Ordem desconhecida nesta boleta. Nada foi enviado ao motor.")
            return
        order = known[name]
        self._count += 1
        decision = self._revoke(order, self._now, self._count)
        try:
            engine.cancel(order, decision, self._now)
        except _REFUSALS as exc:
            self._say(f"Recusada pelo motor: {_reason(exc)}.")
            return
        self._pending.append(order)
        self._say(f"Cancelamento pedido para a ordem {order}; vale quando o simulador confirmar.")

    def _advance(self) -> None:
        ahead = [event for event in self._tape if event.seq > self._seq]
        if not ahead:
            self._say("A fita acabou.")
            return
        self._session.advance_to(ahead[0].seq)
        self._seq, self._now = ahead[0].seq, ahead[0].ts
        self._say(f"Fita no evento {self._seq}.")

    def run(self, lines: Iterable[str]) -> None:
        """Lê comandos até «sair» ou o fim da entrada; mostra o estado depois de cada um."""
        self._say(HELP)
        self.show()
        for line in lines:
            words = _plain(line).split()
            if not words:
                continue
            if words == ["sair"]:
                return
            if words[0] == "confirmar" and len(words) == 3:
                self._confirm(words[1], words[2])
            elif words[0] == "alterar":
                self._edit(words[1:])
            elif words[0] == "montar" and len(words) == 5:
                self._assemble(*words[1:])
            elif words[0] == "cancelar" and len(words) == 2:
                self._cancel(words[1])
            elif words == ["avancar"]:
                self._advance()
            else:
                self._say(HELP)
                continue
            self.show()
