"""Tela estática da cadeia espelhada: só formata a visão; não calcula, não decide."""
from collections.abc import Mapping
from datetime import UTC
from decimal import ROUND_HALF_EVEN, Decimal
from html import escape
from math import isfinite

from backend.derivatives.desk.chain_view import ChainView, SideView, StrikeView
from backend.derivatives.format_pt import ABSENT, STYLE_LABELS_PT, num

READ_ONLY = ("Simulador local", "D0 · só leitura · nenhuma ordem sai desta máquina")
UNKNOWN_STYLE = ("?", "Modalidade desconhecida")
CALL_COLUMNS = ("serie", "vi", "delta", "ultimo", "bid", "ask")
PUT_COLUMNS = ("bid", "ask", "ultimo", "delta", "vi", "serie")
HEADERS_PT = {"serie": "Série", "vi": "VI compra – venda", "delta": "Delta",
              "ultimo": "Último", "bid": "Bid", "ask": "Ask"}
type Marks = Mapping[str, tuple[str, str]]
type Offers = Mapping[str, str]
TABLE_RULES = (
    ("table", "border-collapse:collapse;width:100%;font-size:.9rem"),
    ("th,td",
     "padding:.38rem .55rem;border-bottom:1px solid #dce0e3;white-space:nowrap;text-align:right"),
    ("th", "font-size:.8rem;color:#5e6670"),
    (".grupo", "text-align:center;font-size:.9rem;color:#1a1d21"),
    (".txt", "text-align:left"),
    (".strike", "text-align:center;font-weight:700;background:#1a1d21;color:#fff"),
    (".dentro", "background:#eceff1"),
    (".oferta", "font-weight:700"),
    (".dinheiro td", "border-top:2px solid #1a1d21;border-bottom:2px solid #1a1d21"),
    (".vazio", "text-align:center;color:#5e6670"),
    (".neg", "color:#b42318"),
    (".mod", "font-size:1.05rem"),
    (".cautela",
     "display:block;white-space:normal;font-size:.75rem;font-weight:600;background:#ffd9a3"),
)
MARKED = ("td.marcada", "outline:2px solid #1a1d21;outline-offset:-2px")
LEG = (".perna", "display:block;font-size:.75rem;font-weight:700")


GAP = ".meta div dt{margin-right:.4rem}"


def table_style(scope: str = "") -> str:
    """Regras da tabela da cadeia; com escopo, valem só dentro do seletor dado."""
    return "".join(",".join(scope + part for part in selector.split(",")) + "{" + body + "}"
                   for selector, body in (*TABLE_RULES, MARKED, LEG))


_STYLE = (
    "body{font:15px/1.45 system-ui,sans-serif;color:#1a1d21;background:#f5f6f4;margin:1.2rem auto;"
    "max-width:92rem;padding:0 1.2rem;font-variant-numeric:tabular-nums}h1{font-size:1.4rem;"
    "margin:0}.aviso{margin:0 0 1rem;padding:.4rem .7rem;border-left:4px solid #1a1d21;"
    "background:#fff;font-weight:700}.topo{display:flex;justify-content:space-between;"
    "align-items:flex-start;gap:1rem}.topo>div:first-child{flex:1;min-width:0}.meta{display:flex;"
    "flex-wrap:wrap;gap:.2rem 1.4rem;margin:.4rem 0 1rem;padding:0;color:#5e6670;"
    "font-size:.87rem}.meta div{white-space:nowrap}.meta dt,.meta dd{display:inline;"
    "margin:0}.meta dd{color:#1a1d21;font-weight:600}.destino{display:grid;padding:.5rem .9rem;"
    "border:2px dashed #5e6670;background:#fff;min-width:15rem}.destino strong{font-size:1.05rem}"
    ".destino span{font-size:.8rem;color:#5e6670}.rolagem{background:#fff;border:1px solid #dce0e3;"
    "overflow-x:auto}"
    + GAP + table_style()
    + "small{color:#5e6670}"
    "@media(max-width:700px){.topo{flex-direction:column}.destino{min-width:0;margin:0 0 1rem}}"
)


def fixed(value: float | None, places: int, scale: int = 1) -> str:
    """Número de ponto flutuante em pt-BR, com casas fixas; ausente ou não finito vira traço."""
    if value is None or not isfinite(value):
        return ABSENT
    shown = (Decimal(repr(value)) * scale).quantize(Decimal(1).scaleb(-places), ROUND_HALF_EVEN)
    return format(shown.copy_abs() if shown.is_zero() else shown, "f").replace(".", ",")


def price(value: Decimal | None) -> str:
    """Preço por unidade em pt-BR; ausência vira traço, nunca zero."""
    return ABSENT if value is None else num(value)


def iv_range(side: SideView) -> str:
    """Faixa de VI entre a oferta de compra e a de venda, em porcentagem."""
    low, high = fixed(side.vi_compra, 2, 100), fixed(side.vi_venda, 2, 100)
    return ABSENT if low == high == ABSENT else " – ".join(
        end if end == ABSENT else end + "%" for end in (low, high))


def _tag(tag: str, field: str, text: str, classes: str = "") -> str:
    attr = f' class="{classes}"' if classes else ""
    return f'<{tag} data-campo="{field}"{attr}>{escape(text)}</{tag}>'


def _item(field: str, label: str, text: str) -> str:
    return f"<div><dt>{escape(label)}</dt>" + _tag("dd", field, text) + "</div>"


def _series(field: str, side: SideView, classes: str, leg: str) -> str:
    flag, style = STYLE_LABELS_PT.get(side.modalidade, UNKNOWN_STYLE)
    notes = "".join(_tag("span", f"{field}.avisos.{i}", note, "cautela")
                    for i, note in enumerate(side.avisos))
    notes += _tag("span", f"{field}.perna", leg, "perna") if leg else ""
    return (f'<td class="{classes}">' + _tag("span", f"{field}.serie", side.serie)
            + f' <span data-campo="{field}.modalidade" class="mod" role="img" '
            f'title="{escape(style)}" aria-label="{escape(style)}">{flag}</span>{notes}</td>')


def _side_cells(field: str, side: SideView | None, columns: tuple[str, ...],
                marks: Marks, offers: Offers) -> str:
    if side is None:
        return _tag("td", field, ABSENT, "vazio").replace("<td ", f'<td colspan="{len(columns)}" ')
    shade = ("dentro",) if side.dentro_do_dinheiro else ()
    delta = fixed(side.delta, 2)
    marked, leg = marks.get(side.serie, ("", ""))

    def cell(name: str, text: str, *classes: str) -> str:
        look = " ".join(classes + shade + (("marcada",) if name == marked else ()))
        quote = {"bid": side.bid, "ask": side.ask}.get(name)
        if name not in offers or quote is None:
            return _tag("td", f"{field}.{name}", text, look)
        ident = escape(f"{side.serie}-{name}")
        line = escape(f"{side.serie} {offers[name]} {quote:f}")
        return (f'<td data-campo="{field}.{name}" class="{look}"><button type="button" '
                f'id="{ident}" data-foco="{ident}" data-junta="{line}" disabled>'
                f"{escape(text)}</button></td>")

    cells = {
        "serie": _series(field, side, " ".join(("txt", *shade)), leg),
        "vi": cell("vi", iv_range(side)),
        "delta": cell("delta", delta, *(("neg",) if delta.startswith("-") else ())),
        "ultimo": cell("ultimo", price(side.ultimo)),
        "bid": cell("bid", price(side.bid), "oferta"),
        "ask": cell("ask", price(side.ask), "oferta"),
    }
    return "".join(cells[name] for name in columns)


def _row(field: str, line: StrikeView, marks: Marks, offers: Offers) -> str:
    marker = ' class="dinheiro"' if line.no_dinheiro else ""
    return (f"<tr{marker}>" + _side_cells(f"{field}.call", line.call, CALL_COLUMNS, marks, offers)
            + _tag("td", f"{field}.strike", num(line.strike), "strike")
            + _side_cells(f"{field}.put", line.put, PUT_COLUMNS, marks, offers) + "</tr>")


def chain_items(view: ChainView, prefix: str = "") -> str:
    """Itens do cabeçalho da cadeia (rótulo e valor), para dentro de uma ``dl``."""
    days = ABSENT if view.dias_uteis is None else str(view.dias_uteis)
    return "".join((
        _item(prefix + "ativo", "Ativo", view.ativo),
        _item(prefix + "preco_ativo", "Preço do ativo", price(view.preco_ativo)),
        _item(prefix + "vencimento", "Vencimento", f"{view.vencimento:%d/%m/%Y}"),
        _item(prefix + "dias_uteis", "Dias úteis até o vencimento", days),
        _item(prefix + "foto", "Foto da cadeia",
              view.foto.astimezone(UTC).strftime("%d/%m/%Y %H:%M:%S UTC")),
        _item(prefix + "strikes", "Strikes na tela",
              f"{len(view.linhas)} de {view.strikes_total}")))


def chain_table(view: ChainView, marks: Marks | None = None, prefix: str = "",
                offers: Offers | None = None) -> str:
    """Tabela espelhada; ``marks`` leva, por série, a coluna a marcar e o texto da perna.

    ``offers`` leva, por coluna de oferta, a palavra que o botão da célula junta ao pedido.
    """
    def heads(columns: tuple[str, ...]) -> str:
        return "".join(f'<th class="txt">{HEADERS_PT[c]}</th>' if c == "serie"
                       else f"<th>{HEADERS_PT[c]}</th>" for c in columns)

    return "".join((
        '<div class="rolagem"><table><thead><tr>',
        f'<th class="grupo" colspan="{len(CALL_COLUMNS)}">Calls</th>',
        '<th class="grupo">Strike</th>',
        f'<th class="grupo" colspan="{len(PUT_COLUMNS)}">Puts</th></tr><tr>',
        heads(CALL_COLUMNS), "<th></th>", heads(PUT_COLUMNS), "</tr></thead><tbody>",
        "".join(_row(f"{prefix}linhas.{i}", line, marks or {}, offers or {})
                for i, line in enumerate(view.linhas)),
        "</tbody></table></div>"))


def render_chain(view: ChainView) -> str:
    """Página completa da cadeia: uma linha por strike, calls à esquerda e puts à direita."""
    title = f"Cadeia {view.ativo} · vencimento {view.vencimento:%d/%m/%Y}"
    place, place_note = READ_ONLY
    return "".join((
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" ',
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>{escape(title)}</title><style>{_STYLE}</style></head><body>",
        _tag("p", "aviso", view.aviso, "aviso"),
        f'<div class="topo"><div><h1>{escape(title)}</h1><dl class="meta">',
        chain_items(view),
        '</dl></div><div class="destino"><span>Destino</span>',
        _tag("strong", "ambiente", place), f"<span>{escape(place_note)}</span></div></div>",
        chain_table(view),
        "<p><small>Preços por unidade. VI calculada pela oferta de compra e pela de venda; ",
        "delta pelo ponto médio. Fundo cinza: dentro do dinheiro. Linha com borda: strike mais ",
        "próximo do preço do ativo. Tela de leitura: não monta, não envia e não cancela ",
        "ordem.",
        "</small></p></body></html>\n"))
