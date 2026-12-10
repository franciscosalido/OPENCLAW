"""Ações da Mesa D0 pela página: cada botão pede uma linha da gramática do terminal.

Esqueleto do passo vermelho: nomes e tipos; o painel ainda não existe.
"""
from backend.derivatives.ticket.view import TicketView

SHORT = 12
OPEN = ("LIVE", "PARTIAL")
NOTE = ("Cada botão pede uma linha ao terminal, que decide. O que o terminal responder "
        "aparece em «Resposta», no pé da página.")
ACTIONS_STYLE = ""


def review(view: TicketView) -> str:
    """Painel de revisão em dois passos: só ele tem o botão de confirmar, e só se o motor deixa."""
    raise NotImplementedError


def actions(view: TicketView) -> str:
    """Painel de ações da boleta: alterar, cancelar ordem aberta, avançar a fita e revisar."""
    raise NotImplementedError
