"""Página única da Mesa D0: a cadeia no centro, a boleta, Posições e Recibo. Só lê visões."""
from html import escape

from backend.derivatives.desk.chain_screen import (
    GAP, Marks, chain_items, chain_table, table_style,
)
from backend.derivatives.desk.chain_view import ChainView
from backend.derivatives.desk.ledger import (
    POSITIONS_ID, RECEIPT_ID, Ledger, positions_body, receipt_body,
)
from backend.derivatives.format_pt import num
from backend.derivatives.ticket.screen import TICKET_STYLE, ticket_body
from backend.derivatives.ticket.view import TicketView

CHAIN_ID, TICKET_ID, PREFIX = "cadeia", "boleta", "cadeia."
COLUMN = {"BUY": "ask", "SELL": "bid"}
OFFERS = {"bid": "venda", "ask": "compra"}
_STYLE = (
    "nav{display:flex;gap:1.2rem;margin:0 0 1rem;padding:.5rem .9rem;background:#1a1d21}"
    "nav a{color:#fff;font-weight:700;text-decoration:none}"
    "section{margin:0 0 1.6rem;scroll-margin-top:.6rem}"
    ".fora{margin:.5rem 0 0;font-size:.87rem;font-weight:600}" + GAP
)
DESK_STYLE = TICKET_STYLE + table_style(f"#{CHAIN_ID} ") + _STYLE
OFFER_STYLE = (f"#{CHAIN_ID} td button{{padding:0 .3rem;border:1px solid #8a929b;background:none;"
               f"color:inherit;font-weight:inherit}}#{CHAIN_ID} td button:disabled"
               "{border-color:transparent;cursor:not-allowed}")


class DeskRefusal(ValueError):
    """A cadeia e a boleta recebidas não cabem na mesma página."""


def desk_marks(ticket: TicketView) -> dict[str, tuple[str, str]]:
    """Por série da boleta: a coluna da cadeia a marcar e o texto da perna."""
    return {leg.serie: (COLUMN[leg.lado],
                        f"{leg.lado_rotulo} {leg.quantidade} a {num(leg.preco_limite)}")
            for leg in ticket.pernas}


def desk_title(chain: ChainView) -> str:
    """Título da Mesa para a cadeia mostrada."""
    return f"Mesa · {chain.ativo} · vencimento {chain.vencimento:%d/%m/%Y}"


def desk_body(chain: ChainView, ticket: TicketView, before: str = "", after: str = "",
              pick: bool = False, ledger: Ledger | None = None) -> str:
    """Miolo da Mesa: navegação, cadeia com as pernas marcadas, a boleta e, se dados, os livros.

    `before` e `after` entram na seção da boleta; a página estática não passa nenhum dos dois.
    Com `pick`, cada oferta da cadeia vira botão que junta série, lado e preço ao pedido.
    Com `ledger`, a navegação ganha Posições e Recibo, e as duas seções vêm depois da boleta.
    """
    if any((leg.ativo, leg.vencimento) != (chain.ativo, chain.vencimento)
           for leg in ticket.pernas):
        raise DeskRefusal("a boleta e a cadeia são de ativos ou vencimentos diferentes")
    marks: Marks = desk_marks(ticket)
    seen = [(side.serie, (kind, line.strike)) for line in chain.linhas
            for kind, side in (("CALL", line.call), ("PUT", line.put)) if side]
    if len(shown := dict(seen)) != len(seen):
        raise DeskRefusal("série repetida na cadeia")
    wrong = [leg.serie for leg in ticket.pernas
             if shown.get(leg.serie, (leg.tipo, leg.strike)) != (leg.tipo, leg.strike)]
    if wrong:
        raise DeskRefusal("tipo ou strike da perna diferente do da cadeia: " + ", ".join(wrong))
    missing = [serie for serie in marks if serie not in shown]
    outside = (f'<p data-campo="{PREFIX}pernas_fora" class="fora cautela">Pernas da boleta fora '
               f'dos strikes mostrados: {escape(", ".join(missing))}.</p>') if missing else ""
    label = f"Boleta {ticket.boleta} · {ticket.rotulo}"
    return "".join((
        f'<nav aria-label="Seções da Mesa"><a href="#{CHAIN_ID}">Cadeia</a>',
        f'<a href="#{TICKET_ID}">{escape(label)}</a>',
        "" if ledger is None else (f'<a href="#{POSITIONS_ID}">Posições</a>'
                                   f'<a href="#{RECEIPT_ID}">Recibo</a>'), "</nav>",
        f'<section id="{CHAIN_ID}"><h2>Cadeia {escape(chain.ativo)}</h2><dl class="meta">',
        chain_items(chain, PREFIX), "</dl>",
        chain_table(chain, marks, PREFIX, OFFERS if pick else None), outside,
        f'</section><section id="{TICKET_ID}">', before, ticket_body(ticket), after,
        "</section>", "" if ledger is None else
        positions_body(ledger.positions) + receipt_body(ledger.receipt)))


def render_desk(chain: ChainView, ticket: TicketView) -> str:
    """Documento HTML estático da Mesa: o aviso e o miolo, sem script."""
    body = desk_body(chain, ticket)
    return "".join((
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" ',
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>{escape(desk_title(chain))}</title><style>{DESK_STYLE}</style></head><body>",
        f'<p data-campo="aviso" class="aviso">{escape(ticket.aviso)}</p>', body,
        "</body></html>\n"))
