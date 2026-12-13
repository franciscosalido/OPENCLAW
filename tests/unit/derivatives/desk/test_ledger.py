"""Posições e Recibo na Mesa (MESA-05.2): só desenham as visões de leitura do MESA-05.1."""
import importlib
import re
from types import ModuleType

from backend.derivatives.desk.page import desk_body
from backend.derivatives.ticket.positions_view import positions_view
from backend.derivatives.ticket.receipt import dump_rows
from backend.derivatives.ticket.receipt_view import receipt_rows_view, receipt_view
from backend.derivatives.ticket.view import ticket_view
from tests.unit.derivatives.desk.test_mesa_session import at
from tests.unit.derivatives.desk.test_page import chain
from tests.unit.derivatives.ticket.test_positions_view import played
from tests.unit.derivatives.ticket.test_view import official

CELL = re.compile(r'<td data-campo="([^"]+)"(?: class="([^"]*)")?(?: title="[^"]*")?>(.*?)</td>')


def lg() -> ModuleType:
    """O módulo sob teste, importado dentro do teste: no vermelho falha o teste, não a coleta."""
    return importlib.import_module("backend.derivatives.desk.ledger")


def cells(html: str, prefix: str) -> dict[str, tuple[str, str]]:
    """Por campo com o prefixo dado: (classes, texto) da célula."""
    return {field: (classes or "", text) for field, classes, text in CELL.findall(html)
            if field.startswith(prefix)}


def test_lg1_positions_of_the_partial_session_cell_by_cell() -> None:
    """Compra executada e venda parcial: duas linhas, o saldo negativo em vermelho."""
    session, end = played("bova_parcial")
    html = lg().positions_body(positions_view(session, "T1", end))
    got = cells(html, "posicoes.")
    assert {key: text for key, (_, text) in got.items()} == {
        "posicoes.0.serie": "BOVAA1500", "posicoes.0.tipo": "CALL",
        "posicoes.0.modalidade": "🇺🇸", "posicoes.0.strike": "150,00",
        "posicoes.0.vencimento": "15/01/2027", "posicoes.0.saldo_inicial": "0",
        "posicoes.0.movimento": '<span class="lado compra">Compra</span>',
        "posicoes.0.quantidade": "200", "posicoes.0.preco_medio": "4,2000",
        "posicoes.0.saldo": "200", "posicoes.0.situacao": "Comprada",
        "posicoes.1.serie": "BOVAA1550", "posicoes.1.tipo": "CALL",
        "posicoes.1.modalidade": "🇪🇺", "posicoes.1.strike": "155,00",
        "posicoes.1.vencimento": "15/01/2027", "posicoes.1.saldo_inicial": "0",
        "posicoes.1.movimento": '<span class="lado venda">Venda</span>',
        "posicoes.1.quantidade": "100", "posicoes.1.preco_medio": "2,1000",
        "posicoes.1.saldo": "-100", "posicoes.1.situacao": "Vendida"}
    assert got["posicoes.1.saldo"][0] == "num neg" and got["posicoes.0.saldo"][0] == "num"
    assert '<dd data-campo="posicoes.conta">sim</dd>' in html
    assert '<dd data-campo="posicoes.instante">25/11/2026 14:00:12 UTC</dd>' in html
    assert html.startswith('<section id="posicoes"><h2>Posições</h2>')
    assert html.endswith(f'<p class="nota">{lg().UNITS}</p></section>')
    assert "neg" not in html.replace('class="num neg">-100<', "")


def test_lg2_no_position_is_said_in_words_and_draws_no_table() -> None:
    """Sem saldo na foto e sem execução: a frase, nunca uma tabela de zeros."""
    session = official("mesa_antiga", 1)
    session.advance_to(2)
    view = positions_view(session, "T1", at("20:00:03"))
    assert view.linhas == ()
    html = lg().positions_body(view)
    assert "<table" not in html and ">0<" not in html
    assert f'<p data-campo="posicoes.vazio" class="nota">{lg().EMPTY}</p>' in html


def test_lg3_a_refusal_is_shown_in_words_escaped_and_highlighted() -> None:
    """Recusa da visão: a frase com o motivo, em marca-texto, sem tabela e sem número."""
    html = lg().positions_body("outra boleta na mesma conta: <T2>")
    assert html == (
        '<section id="posicoes"><h2>Posições</h2><p data-campo="posicoes.recusa" '
        'class="integridade alerta">Posições indisponíveis: outra boleta na mesma conta: '
        "&lt;T2&gt;.</p></section>")


def test_lg4_the_receipt_of_the_partial_session_with_its_verification() -> None:
    """Dez eventos em ordem, a frase da cadeia e o limite sem âncora, escritos na tela."""
    session, _ = played("bova_parcial")
    view = receipt_view(session, "T1")
    html = lg().receipt_body(view)
    head = (view.cabeca or "")[:12]
    assert lg().integrity_text(view) == (
        f"Cadeia íntegra: 10 eventos conferidos elo a elo, cabeça {head}. Sem âncora externa: "
        "um corte no fim ou uma cadeia refeita inteira não seria notado.")
    assert f'<p data-campo="recibo.integridade" class="integridade">{lg().integrity_text(view)}' \
        in html
    got = cells(html, "recibo.")
    assert [got[f"recibo.{n}.rotulo"][1] for n in range(10)] == [
        "Prévia", "Confirmação", "Início da execução", "Ordem aberta", "Execução total",
        "Ordem aberta", "Execução parcial", "Pedido de cancelamento", "Ordem cancelada",
        "Parada"]
    assert [got[f"recibo.{n}.seq"][1] for n in range(10)] == [str(n) for n in range(1, 11)]
    assert [got[f"recibo.{n}.estado"][1] for n in range(10)] == [
        "—", "Confirmada", "Em execução", "Ordem aberta", "Ordem totalmente executada",
        "Ordem aberta", "Ordem parcialmente executada", "—", "Ordem cancelada", "Parada"]
    assert [(got[f"recibo.{n}.quantidade"][1], got[f"recibo.{n}.preco"][1]) for n in (4, 6)] == [
        ("200", "4,20"), ("100", "2,10")]
    preview = view.linhas[0]
    assert got["recibo.0.detalhe"][1] == f"versão 1 · resumo {(preview.resumo or '')[:12]}"
    assert got["recibo.0.nao_exibidos"][1] == "preview" and got["recibo.2.nao_exibidos"][1] == "—"
    assert [got[f"recibo.{n}.hash"] for n in range(10)] == [
        ("hash", entry.hash[:12]) for entry in view.linhas]
    assert html.count("<tr>") == 11 and "alerta" not in html


def test_lg5_with_the_anchor_intact_and_tampered_say_different_things() -> None:
    """Com âncora: «igual à âncora»; adulterado: o motivo literal e a cabeça esperada."""
    session, _ = played("bova_parcial")
    rows = list(dump_rows(session.receipt("T1")))
    good = receipt_rows_view("T1", rows, expected_head=receipt_view(session, "T1").cabeca)
    head = (good.cabeca or "")[:12]
    assert lg().integrity_text(good) == (
        f"Cadeia íntegra e igual à âncora do resumo: 10 eventos, cabeça {head}.")
    cut = receipt_rows_view("T1", rows[:-1], expected_head=good.cabeca)
    assert lg().integrity_text(cut) == (
        "Recibo adulterado: recibo vazio, adulterado ou incompleto. Nenhum evento é mostrado. "
        f"Cabeça esperada: {head}.")
    html = lg().receipt_body(cut)
    assert html == (
        '<section id="recibo"><h2>Recibo da boleta T1</h2><p data-campo="recibo.integridade" '
        f'class="integridade alerta">{lg().integrity_text(cut)}</p></section>')
    loose = receipt_rows_view("T1", [rows[0].replace('"seq":1', '"seq":7')])
    assert lg().integrity_text(loose).startswith("Recibo adulterado: ")
    assert lg().integrity_text(loose).endswith("Nenhum evento é mostrado.")


def test_lg6_text_from_the_receipt_is_escaped() -> None:
    """Motivo, fato e boleta passam pelo escape: o recibo nunca vira marcação."""
    session, _ = played("bova_parcial")
    view = receipt_view(session, "T1")
    entry = view.linhas[9].model_copy(update={"motivo": "<b>m</b>", "fato": "f&g"})
    odd = view.model_copy(update={"linhas": (*view.linhas[:9], entry), "boleta": "<T1>"})
    html = lg().receipt_body(odd)
    assert "&lt;b&gt;m&lt;/b&gt; · f&amp;g" in html and "<b>" not in html
    assert "<h2>Recibo da boleta &lt;T1&gt;</h2>" in html


def test_lg7_the_saved_receipt_page_is_a_static_document_without_script() -> None:
    """O documento do recibo salvo: política sem script, o aviso de simulado e a seção."""
    session, _ = played("bova_parcial")
    view = receipt_view(session, "T1")
    page = lg().render_receipt(view)
    assert page.startswith('<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">')
    assert "content=\"default-src 'none'; style-src 'unsafe-inline'\"" in page
    assert "<script" not in page and "<title>Recibo da boleta T1</title>" in page
    assert f'<p data-campo="aviso" class="aviso">{view.aviso}</p>' in page
    assert page.endswith(lg().receipt_body(view) + "</body></html>\n")


def test_lg8_the_desk_with_the_ledger_has_four_sections_in_order() -> None:
    """Com os livros: navegação Cadeia, Boleta, Posições, Recibo; sem eles, nada muda."""
    session = official("mesa_antiga", 1)
    session.advance_to(2)
    now = at("20:00:03")
    view = ticket_view(session, "T1", now)
    books = lg().Ledger(positions_view(session, "T1", now), receipt_view(session, "T1"))
    full, plain = desk_body(chain(), view, ledger=books), desk_body(chain(), view)
    assert re.findall(r'<a href="#([a-z]+)">', full) == ["cadeia", "boleta", "posicoes", "recibo"]
    assert re.findall(r'<section id="([a-z]+)">', full) == [
        "cadeia", "boleta", "posicoes", "recibo"]
    assert re.findall(r'<a href="#([a-z]+)">', plain) == ["cadeia", "boleta"]
    assert full == plain.replace("</nav>", '<a href="#posicoes">Posições</a><a href="#recibo">'
                                 "Recibo</a></nav>") + lg().positions_body(
        books.positions) + lg().receipt_body(books.receipt)


def test_lg9_every_order_and_ticket_state_has_a_label() -> None:
    """Nenhum estado sai sem rótulo: os dois mapas cobrem todos os valores."""
    from backend.derivatives.ticket.state import (
        ORDER_LABELS_PT, TICKET_LABELS_PT, OrderState, TicketState,
    )

    assert set(ORDER_LABELS_PT) == set(OrderState) and set(TICKET_LABELS_PT) == set(TicketState)
    assert set(lg().STANDING_PT) == set(importlib.import_module(
        "backend.derivatives.ticket.positions_view").Standing)


def test_lg10_the_readings_turn_a_positions_refusal_into_words_and_keep_the_receipt() -> None:
    """Duas boletas na mesma conta: Posições vira a recusa em palavras; o recibo segue inteiro."""
    page_script = importlib.import_module("scripts.derivatives_desk_page")
    session, end = played("rapido")
    books = page_script.readings(session, ticket_view(session, "T1", end))
    assert books == lg().Ledger("outra boleta na mesma conta: T2", receipt_view(session, "T1"))
    assert "Posições indisponíveis: outra boleta na mesma conta: T2." in lg().positions_body(
        books.positions)
    alone, at_end = played("bova_parcial")
    view = ticket_view(alone, "T1", at_end)
    assert page_script.readings(alone, view) == lg().Ledger(
        positions_view(alone, "T1", view.instante), receipt_view(alone, "T1"))
