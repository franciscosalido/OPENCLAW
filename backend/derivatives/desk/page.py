"""Página única da Mesa D0: a cadeia no centro e a boleta embaixo. Só lê as duas visões."""
from backend.derivatives.desk.chain_view import ChainView
from backend.derivatives.ticket.view import TicketView

class DeskRefusal(ValueError):
    """A cadeia e a boleta recebidas não cabem na mesma página."""


def desk_marks(ticket: TicketView) -> dict[str, tuple[str, str]]:
    """Por série da boleta: a coluna da cadeia a marcar e o texto da perna."""
    raise NotImplementedError("MESA-02B: esqueleto do passo vermelho")


def render_desk(chain: ChainView, ticket: TicketView) -> str:
    """Documento HTML da Mesa: navegação, cadeia com as pernas marcadas e a boleta."""
    raise NotImplementedError("MESA-02B: esqueleto do passo vermelho")
