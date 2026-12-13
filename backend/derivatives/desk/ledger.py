"""Posições e Recibo na Mesa D0: só desenha as duas visões de leitura da boleta."""
from html import escape
from typing import NamedTuple

from backend.derivatives.format_pt import ABSENT, STYLE_LABELS_PT, num
from backend.derivatives.ticket.positions_view import PositionRow, PositionsView, Standing
from backend.derivatives.ticket.receipt_view import Integrity, ReceiptEntry, ReceiptView
from backend.derivatives.ticket.screen import TICKET_STYLE, clock
from backend.derivatives.ticket.state import ORDER_LABELS_PT, TICKET_LABELS_PT

POSITIONS_ID, RECEIPT_ID, SHORT = "posicoes", "recibo", 12
STANDING_PT = {Standing.LONG: "Comprada", Standing.SHORT: "Vendida", Standing.FLAT: "Zerada"}
LEDGER_STYLE = (".hash{font-family:ui-monospace,monospace;font-size:.8rem}"
                ".integridade{margin:0 0 .6rem;font-weight:700}")
EMPTY = "Nenhuma posição: a foto não tem saldo nestas séries e a boleta não executou nada."
UNITS = ("Saldo em unidades: o da foto inicial mais o que esta boleta executou. Ordem aberta "
         "não muda o saldo; o que foi cancelado não entra.")
POSITIONS_HEAD = ("Série", "Tipo", "Mod", ">Strike", "Vencimento", ">Saldo inicial", "Movimento",
                  ">Qtd", ">Preço médio", ">Saldo", "Situação")
RECEIPT_HEAD = (">Nº", "Instante", "Evento", "Estado", "Ordem", "Execução", ">Qtd", ">Preço",
                "Detalhe", "Guardado sem exibir", "Hash")


class Ledger(NamedTuple):
    """O que a Mesa mostra de Posições (a visão ou a recusa em palavras) e o recibo."""
    positions: PositionsView | str
    receipt: ReceiptView


def _head(names: tuple[str, ...]) -> str:
    return "<tr>" + "".join(f'<th class="num">{n[1:]}</th>' if n.startswith(">") else
                            f"<th>{n}</th>" for n in names) + "</tr>"


def _cell(field: str, text: str, classes: str = "") -> str:
    attr = f' class="{classes}"' if classes else ""
    return f'<td data-campo="{field}"{attr}>{escape(text)}</td>'


def _position(index: int, row: PositionRow) -> str:
    field = f"{POSITIONS_ID}.{index}."
    flag, style = STYLE_LABELS_PT.get(row.modalidade or "", (ABSENT, "não informada"))
    move = row.movimento
    side = "" if move is None else ("compra" if move.lado == "BUY" else "venda")
    return "".join((
        "<tr>", _cell(field + "serie", row.serie), _cell(field + "tipo", row.tipo),
        f'<td data-campo="{field}modalidade" class="mod" title="{style}">{flag}</td>',
        _cell(field + "strike", num(row.strike), "num"),
        _cell(field + "vencimento", f"{row.vencimento:%d/%m/%Y}"),
        _cell(field + "saldo_inicial", str(row.saldo_inicial),
              "num neg" if row.saldo_inicial < 0 else "num"),
        f'<td data-campo="{field}movimento">' + (ABSENT if move is None else
                                                 f'<span class="lado {side}">'
                                                 f"{escape(move.lado_rotulo)}</span>") + "</td>",
        _cell(field + "quantidade", ABSENT if move is None else str(move.quantidade), "num"),
        _cell(field + "preco_medio", ABSENT if move is None else num(move.preco_medio), "num"),
        _cell(field + "saldo", str(row.saldo), "num neg" if row.saldo < 0 else "num"),
        _cell(field + "situacao", STANDING_PT[row.situacao]), "</tr>"))


def positions_body(positions: PositionsView | str) -> str:
    """Seção de Posições: a tabela da visão, «nenhuma posição», ou a recusa em palavras."""
    title = f'<section id="{POSITIONS_ID}"><h2>Posições</h2>'
    if isinstance(positions, str):
        return (title + f'<p data-campo="{POSITIONS_ID}.recusa" class="integridade alerta">'
                f"Posições indisponíveis: {escape(positions)}.</p></section>")
    rows = "".join(_position(index, row) for index, row in enumerate(positions.linhas))
    table = (f'<div class="rolagem"><table>{_head(POSITIONS_HEAD)}{rows}</table></div>' if rows
             else f'<p data-campo="{POSITIONS_ID}.vazio" class="nota">{EMPTY}</p>')
    return "".join((
        title, f'<dl class="meta"><dt>Conta</dt><dd data-campo="{POSITIONS_ID}.conta">',
        escape(positions.conta), f'</dd><dt>Instante</dt><dd data-campo="{POSITIONS_ID}.instante">',
        clock(positions.instante), "</dd></dl>", table, f'<p class="nota">{UNITS}</p></section>'))


def _detail(entry: ReceiptEntry) -> str:
    parts = [] if entry.versao is None else [f"versão {entry.versao} · resumo "
                                             f"{(entry.resumo or '')[:SHORT]}"]
    parts += [text for text in (entry.motivo, entry.fato) if text]
    return " · ".join(parts) or ABSENT


def _event(index: int, entry: ReceiptEntry) -> str:
    field = f"{RECEIPT_ID}.{index}."
    state = (ORDER_LABELS_PT[entry.estado_ordem] if entry.estado_ordem is not None else
             TICKET_LABELS_PT[entry.estado_boleta] if entry.estado_boleta is not None else ABSENT)
    return "".join((
        "<tr>", _cell(field + "seq", str(entry.seq), "num"),
        _cell(field + "instante", clock(entry.instante)), _cell(field + "rotulo", entry.rotulo),
        _cell(field + "estado", state), _cell(field + "ordem", entry.ordem or ABSENT),
        _cell(field + "execucao", entry.execucao or ABSENT),
        _cell(field + "quantidade", ABSENT if entry.quantidade is None else str(entry.quantidade),
              "num"),
        _cell(field + "preco", ABSENT if entry.preco is None else num(entry.preco), "num"),
        _cell(field + "detalhe", _detail(entry)),
        _cell(field + "nao_exibidos", ", ".join(entry.nao_exibidos) or ABSENT),
        _cell(field + "hash", entry.hash[:SHORT], "hash"), "</tr>"))


def integrity_text(view: ReceiptView) -> str:
    """A verificação da cadeia em uma frase: íntegro (com ou sem âncora) ou adulterado."""
    if view.integridade is Integrity.TAMPERED:
        expected = "" if view.ancora is None else f" Cabeça esperada: {view.ancora[:SHORT]}."
        return f"Recibo adulterado: {view.motivo}. Nenhum evento é mostrado.{expected}"
    head, one = (view.cabeca or "")[:SHORT], view.eventos == 1
    count = f"{view.eventos} evento" + ("" if one else "s")
    if view.ancora is not None:
        return f"Cadeia íntegra e igual à âncora do resumo: {count}, cabeça {head}."
    return (f"Cadeia íntegra: {count} conferido{'' if one else 's'} elo a elo, cabeça {head}. "
            "Sem âncora externa: um corte no fim ou uma cadeia refeita inteira não seria notado.")


def receipt_body(view: ReceiptView) -> str:
    """Seção do Recibo: a verificação da cadeia e, se íntegra, os eventos em ordem."""
    tampered = view.integridade is Integrity.TAMPERED
    rows = "".join(_event(index, entry) for index, entry in enumerate(view.linhas))
    return "".join((
        f'<section id="{RECEIPT_ID}"><h2>Recibo da boleta {escape(view.boleta)}</h2>',
        f'<p data-campo="{RECEIPT_ID}.integridade" class="integridade',
        ' alerta">' if tampered else '">', escape(integrity_text(view)), "</p>",
        "" if tampered else
        f'<div class="rolagem"><table>{_head(RECEIPT_HEAD)}{rows}</table></div>', "</section>"))


def render_receipt(view: ReceiptView) -> str:
    """Documento HTML estático de um recibo lido de arquivo: o aviso e a seção, sem script."""
    return "".join((
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" ',
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>Recibo da boleta {escape(view.boleta)}</title>",
        f"<style>{TICKET_STYLE}{LEDGER_STYLE}</style></head><body>",
        f'<p data-campo="aviso" class="aviso">{escape(view.aviso)}</p>', receipt_body(view),
        "</body></html>\n"))
