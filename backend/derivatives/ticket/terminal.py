"""Terminal da boleta em replay: o humano confirma uma versão exata digitando o resumo dela."""
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime

from backend.derivatives.ticket.gate import HumanDecision
from backend.derivatives.ticket.models import Preview
from backend.derivatives.ticket.replay import ReplayEvent
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.view import TicketView

HELP = ""

type Decide = Callable[[Preview, datetime, int], HumanDecision]


class Terminal:
    """Esqueleto do commit vermelho: ainda não faz nada."""

    def __init__(self, session: ReplaySession, ticket: str, now: datetime, *, decide: Decide,
                 seq: int, tape: Sequence[ReplayEvent], say: Callable[[str], None],
                 draw: Callable[[TicketView], None]) -> None:
        self._say = say

    def run(self, lines: Iterable[str]) -> None:
        """Ainda não lê comandos."""
        raise NotImplementedError
