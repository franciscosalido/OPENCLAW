"""Montar pela cadeia na página da Mesa (MESA-04B): a oferta vira botão que só junta um pedido."""
import hashlib
import json
import re
import threading
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal as D
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from backend.derivatives.desk import actions as desk_actions
from backend.derivatives.desk import page as desk_page
from backend.derivatives.desk.actions import actions
from backend.derivatives.desk.board import FROZEN
from backend.derivatives.desk.chain_screen import chain_table, render_chain
from backend.derivatives.desk.chain_view import ChainView, chain_view
from backend.derivatives.desk.page import PREFIX, DeskRefusal, desk_body, render_desk
from backend.derivatives.desk.server import MAX_BODY, command
from backend.derivatives.desk.turns import ECHO, STALE
from backend.derivatives.ticket.screen import render_ticket, ticket_body
from backend.derivatives.ticket.view import TicketView, ticket_view
from tests.unit.derivatives.desk.test_chain_view import DATA
from tests.unit.derivatives.desk.test_page import chain, ticket
from tests.unit.derivatives.desk.test_server_script import page, run, state
from tests.unit.derivatives.ticket.test_session import FIXTURES
from tests.unit.derivatives.ticket.test_view import official

NAME = "mesa_montagem"
ACCEPTED = "Montagem aceita: versão nova; a confirmação anterior não vale."
ASK = "montar BOVAK1550 BOVAK1540 venda 1.33"
WRONG = "tipo ou strike da perna diferente do da cadeia: "


class Offers(HTMLParser):
    """Lê os botões de oferta: célula, atributos e texto, na ordem da página."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[tuple[str, dict[str, str | None], str]] = []
        self._cell, self._open = "", False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "td":
            self._cell = dict(attrs).get("data-campo") or ""
        if tag == "button" and "data-junta" in dict(attrs):
            self.found.append((self._cell, dict(attrs), ""))
            self._open = True

    def handle_data(self, data: str) -> None:
        if self._open:
            cell, attrs, text = self.found[-1]
            self.found[-1] = (cell, attrs, text + data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "button":
            self._open = False


def offers(html: str) -> list[tuple[str, dict[str, str | None], str]]:
    """Os botões de oferta de um trecho de página."""
    reader = Offers()
    reader.feed(html)
    return reader.found


def drafting(view: TicketView) -> bool:
    """A função nova, buscada na hora: no vermelho ela ainda não existe e o teste falha, não quebra."""
    return desk_actions.drafting(view)


def assembling(clock: str = "20:00:10") -> TicketView:
    """A boleta T1 da sessão de montagem, aberta e ainda proposta."""
    return ticket_view(official(NAME, 1), "T1",
                       datetime.fromisoformat(f"2026-11-05T{clock}+00:00"))


def args(roteiro: Path | None = None) -> list[str]:
    """Argumentos do ponto de abertura da sessão de montagem."""
    return ["--replay", str(FIXTURES / f"{NAME}.replay.json"),
            "--roteiro", str(roteiro or FIXTURES / f"{NAME}.roteiro.json"), "--passos", "1",
            "--avanca-ate", "8", "--boleta", "T1", "--instante", "2026-11-05T20:00:10Z"]


def test_pa1_without_offers_the_chain_is_byte_for_byte_what_it_was() -> None:
    """Página estática da cadeia e da Mesa: nenhuma oferta vira botão, nenhum byte muda."""
    view, marks = chain(), {"BOVAK1500": ("ask", "Compra 100 a 3,09")}
    plain = chain_table(view, marks, PREFIX)
    assert plain == chain_table(view, marks, PREFIX, None) == chain_table(view, marks, PREFIX, {})
    assert "<button" not in plain and "data-junta" not in plain
    assert "<button" not in render_chain(view) and "<button" not in render_desk(view, ticket())
    assert desk_body(view, ticket()) == desk_body(view, ticket(), "", "", False)
    assert "data-junta" not in desk_body(view, ticket(), FROZEN, actions(ticket()))


def test_pa2_with_offers_each_quoted_cell_is_one_button_that_carries_series_side_and_price() -> None:
    """Bid junta «venda», ask junta «compra»; o preço é o da cadeia, sem arredondar."""
    view, words = chain(), desk_page.OFFERS
    rows = {row["symbol"]: row for row in DATA["rows"]}
    shown = [side for line in view.linhas for side in (line.call, line.put) if side]
    found = offers(chain_table(view, {"BOVAK1500": ("ask", "x")}, PREFIX, words))
    assert words == {"bid": "venda", "ask": "compra"} and len(shown) == 42
    assert len(found) == 2 * len(shown) == 84
    lines = [str(attrs["data-junta"]) for _, attrs, _ in found]
    assert sorted(lines) == sorted(
        f"{side.serie} {word} {rows[side.serie][column]}"
        for side in shown for column, word in words.items())
    assert "BOVAK1540 venda 1.33" in lines and "BOVAW1500 compra 2.26" in lines
    for cell, attrs, text in found:
        serie, word, price = str(attrs["data-junta"]).split(" ")
        column = "bid" if word == "venda" else "ask"
        assert cell.endswith(f".{column}") and cell.startswith(PREFIX + "linhas.")
        assert attrs["id"] == attrs["data-foco"] == f"{serie}-{column}"
        assert attrs["type"] == "button" and "disabled" in attrs and "data-acao" not in attrs
        assert text == f"{D(price):.2f}".replace(".", ",")
    assert len({attrs["id"] for _, attrs, _ in found}) == len(found)
    html = chain_table(view, {"BOVAK1500": ("ask", "x")}, PREFIX, words)
    marked = re.findall(r'<td data-campo="([^"]*)" class="([^"]*marcada[^"]*)">', html)
    assert [cell.rsplit(".", 2)[-2:] for cell, _ in marked] == [["call", "ask"]]
    assert html.count("<button") == html.count("</button>") == len(found)


def test_pa3_a_missing_quote_offers_nothing_and_a_hostile_name_stays_text() -> None:
    """Sem bid não há botão de venda; série com aspas ou sinal de menor não abre marcação."""
    hostile = 'X"><b onclick=y>'
    rows = [dict(DATA["rows"][0], symbol=hostile, bid=None, ask="1E+1"),
            dict(DATA["rows"][1], bid="0.50", ask=None)]
    view = chain_view(dict(DATA, rows=rows))
    html = chain_table(view, None, PREFIX, desk_page.OFFERS)
    found = offers(html)
    assert [(str(a["data-junta"]), a["id"]) for _, a, _ in found] == [
        (f"{hostile} compra 10", f"{hostile}-ask"),
        (f"{rows[1]['symbol']} venda 0.50", f"{rows[1]['symbol']}-bid")]
    assert "<b onclick" not in html and html.count("<button") == 2
    sent = f"montar A {found[1][1]['data-junta']}".encode()
    assert command(sent, len(sent)) == sent.decode()


def test_pa4_the_page_checks_kind_and_strike_of_each_leg_against_the_chain() -> None:
    """Perna com o nome de uma série e o tipo ou o strike de outra não entra na página."""
    view, good = chain(), assembling()
    first, second = good.pernas
    assert desk_body(view, good, "", "", True).count("data-junta") == 84

    def swapped(**change: object) -> TicketView:
        return good.model_copy(update={"pernas": (first.model_copy(update=change), second)})

    for change in ({"tipo": "PUT"}, {"strike": D("150.50")}, {"serie": "BOVAW1500"},
                   {"serie": "BOVAK1505"}):
        with pytest.raises(DeskRefusal) as refusal:
            desk_body(view, swapped(**change))
        assert str(refusal.value) == WRONG + str(change.get("serie", "BOVAK1500"))
    assert WRONG == "tipo ou strike da perna diferente do da cadeia: "
    assert desk_body(view, swapped(strike=D("150.0"))).count("data-junta") == 0
    outside = desk_body(chain(1), swapped(serie="BOVAK1375", strike=D("1.00")))
    assert "Pernas da boleta fora dos strikes mostrados: BOVAK1375, BOVAK1550." in outside


def test_pa5_every_request_a_click_can_make_passes_the_barrier_of_the_server() -> None:
    """Perna escolhida mais oferta clicada: verbo permitido, uma linha, dentro do teto."""
    view = assembling()
    assert drafting(view) and not drafting(ticket(steps=2, upto=4, clock="20:00:06"))
    picks = [line for _, line, target, _, _ in _buttons(actions(view)) if line.startswith("montar")]
    assert picks == ["montar BOVAK1500", "montar BOVAK1550"]
    found = offers(desk_body(chain(), view, FROZEN, actions(view), drafting(view)))
    assert len(found) == 84
    for pick in picks:
        for _, attrs, _ in found:
            sent = f"{pick} {attrs['data-junta']}".encode()
            assert command(sent, len(sent)) == sent.decode() and len(sent) <= MAX_BODY
            assert len(sent.split(b" ")) == 5


def _buttons(html: str) -> list[tuple[str, str, str | None, str, str]]:
    from tests.unit.derivatives.desk.test_actions import controls
    return controls(html).buttons


def test_pa6_the_page_assembles_with_the_sentences_of_the_keyboard_and_the_chain_follows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pedido da página: uma versão, a mesma frase do teclado, a marca muda de célula na cadeia."""
    seen: list[dict[str, object]] = []
    got: list[tuple[int, list[str]]] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        seen.append(state(server))
        got.append(page(server, ASK))
        seen.append(state(server))
        got.append(page(server, "alterar limite 255"))
        body = str(state(server)["miolo"])
        (digest,) = re.findall(r'data-acao="confirmar 3 ([0-9a-f]{12})"', body)
        got.append(page(server, f"confirmar 3 {digest}"))
        seen.append(state(server))
        got.append(page(server, "montar BOVAK1540 BOVAK1550 venda 1.05"))
        yield "sair"

    code, said, _, _ = run(monkeypatch, tmp_path / "t.html", typed, args=args())
    first, mounted, running = (str(item["miolo"]) for item in seen)
    assert code == 0 and [status for status, _ in got] == [200] * 4
    assert got[0][1][0] == ACCEPTED and got[0][1][1].startswith("T1 · Proposta · versão 2 · resumo ")
    assert got[0][1][1].endswith(" · Pode confirmar")
    assert got[1][1][1].endswith(" · Pode confirmar") and got[2][1][0].startswith("Confirmada a versão 3")
    assert got[3][1][0] == "Montagem recusada: estado incompatível."
    assert [text for text in said if text.startswith(ECHO)][0] == ECHO + ASK
    assert len(offers(first)) == len(offers(mounted)) == 84 and not offers(running)
    assert 'id="montar-0"' in first and 'data-acao="montar BOVAK1540"' in mounted
    assert "montar" not in running and seen[0]["marca"] != seen[1]["marca"]

    def marked(body: str) -> list[str]:
        cells = re.findall(r'<td data-campo="[^"]*" class="[^"]*marcada[^"]*"><button[^>]*id="([^"]*)"',
                           body)
        return sorted(cells)

    assert marked(first) == ["BOVAK1500-ask", "BOVAK1550-bid"]
    assert marked(mounted) == ["BOVAK1500-ask", "BOVAK1540-bid"]
    assert "Venda 100 a 1,33" in mounted and "Venda 100 a 1,05" not in mounted


def test_pa7_an_assembly_asked_from_a_screen_that_changed_is_refused_before_the_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Marca antiga: a fila recusa com a frase de sempre; a boleta fica na versão 1."""
    got: list[tuple[int, list[str]]] = []
    marks: list[object] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        marks.append(state(server)["marca"])
        got.append(page(server, "avancar"))
        marks.append(state(server)["marca"])
        got.append(page(server, ASK, mark=str(marks[0])))
        got.append(page(server, ASK))
        yield "sair"

    code, said, _, _ = run(monkeypatch, tmp_path / "t.html", typed, args=args())
    assert code == 0 and marks[0] != marks[1] and got[0][1][0] == "Fita no evento 9."
    assert got[1] == (200, [STALE]) and got[2][1][0] == ACCEPTED
    assert said.count(ACCEPTED) == 1 and sum("versão 2" in text for text in said) == 1


def test_pa8_the_same_click_many_times_at_once_makes_one_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Oito pedidos iguais com a mesma marca: um entra, sete ouvem que a tela mudou."""
    got: list[tuple[int, list[str]]] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        mark = str(state(server)["marca"])
        crowd = [threading.Thread(target=lambda: got.append(page(server, ASK, mark=mark)))
                 for _ in range(8)]
        for thread in crowd:
            thread.start()
        for thread in crowd:
            thread.join()
        yield "sair"

    code, said, _, _ = run(monkeypatch, tmp_path / "t.html", typed, args=args())
    answers = sorted(lines[0] for _, lines in got)
    assert code == 0 and [status for status, _ in got] == [200] * 8
    assert answers == sorted([ACCEPTED] + [STALE] * 7) and said.count(ACCEPTED) == 1
    assert sum("· versão 2 ·" in text for text in said) >= 1
    assert not any("· versão 3 ·" in text for text in said)


def tampered(tmp_path: Path, series: str, strike: str) -> Path:
    """O roteiro da sessão com o strike de uma série diferente do da cadeia."""
    script = json.loads((FIXTURES / f"{NAME}.roteiro.json").read_text(encoding="utf-8"))
    (row,) = [h for h in script["positions"][0]["holdings"] if h["symbol"] == series]
    row["strike"] = strike
    path = tmp_path / "torto.roteiro.json"
    path.write_text(json.dumps(script), encoding="utf-8")
    return path


def test_pa9_a_session_whose_series_is_not_the_one_on_the_chain_does_not_stay_on_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Strike do roteiro diferente do da cadeia: na abertura a Mesa não abre; no meio, encerra."""
    code, said, logged, held = run(monkeypatch, tmp_path / "a.html",
                                   args=args(tampered(tmp_path, "BOVAK1550", "155.50")))
    assert (code, said, held) == (2, [], [])
    assert logged == ["Mesa não aberta: " + WRONG + "BOVAK1550"]
    got: list[int] = []
    answered = threading.Event()

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        try:
            got.append(page(server, ASK)[0])
        finally:
            answered.set()
        yield "sair"

    code, said, logged, held = run(monkeypatch, tmp_path / "b.html", typed,
                                   args=args(tampered(tmp_path, "BOVAK1540", "154.50")))
    assert code == 2 and "Mesa encerrada: " + WRONG + "BOVAK1540" in logged
    assert logged[-1] == "Mesa encerrada: a página deixa de receber resposta"
    # quem encerra aqui é a Mesa, não o «sair»: o script volta antes de a resposta do pedido
    # chegar a quem pediu. O teste espera essa resposta (corrida do teste, vista em 11/12).
    assert answered.wait(10) and said.count(ACCEPTED) == 1 and got and got[0] in (200, 503)
    assert [one.socket.fileno() for one in held] == [-1]


def test_pa10_the_ticket_no_longer_says_that_nothing_alters_an_order() -> None:
    """A frase do pé da boleta vale na tela estática e na Mesa: quem age é o motor."""
    view: ChainView = chain()
    assert (view.ativo, len(view.linhas), view.strikes_total) == ("BOVA11", 21, 50)
    new = ("Tela gerada do replay. Quem envia, altera ou cancela ordem é o motor do simulador, "
           "nunca esta tela.")
    for html in (ticket_body(assembling()), render_desk(view, ticket()),
                 desk_body(view, assembling(), FROZEN, actions(assembling()), True)):
        assert html.count(new) == 1 and "Não envia, não altera" not in html


REPEATED = "série repetida na cadeia"
BASE_PAGES = {  # SHA-256 das páginas estáticas na 9c15aa7 (medido na base, por fora deste arquivo)
    "cadeia": "8c9d44a7b61018b87419da9ad17ff8d7cb9344f11a562a33d54301dd96df70d6",
    "mesa": "589d9caf69513ac10a39c303f2efa3f93f2c605ac1e54f52f7a4e22d939689a4",
    "boleta": "656e23d2987d3f5dc47040274c09a4dece033eba5998021507c5e9c2c06d6c2e"}


def test_pa11_a_series_repeated_in_the_chain_closes_the_desk_whatever_the_order() -> None:
    """Código de série repetido na cadeia: recusa antes de desenhar, em qualquer ordem das linhas.

    Achado A1 do revisor: a conferência valia para a última ocorrência; repetida num strike
    abaixo do da perna, a página saía sem recusa e com dois botões de mesmo nome.
    """
    view, good = chain(), assembling()

    def renamed(strike: str, kind: str, name: str) -> ChainView:
        lines = tuple(
            line.model_copy(update={kind: getattr(line, kind).model_copy(update={"serie": name})})
            if line.strike == D(strike) else line for line in view.linhas)
        return view.model_copy(update={"linhas": lines})

    cases = [renamed("147.5", "call", "BOVAK1500"), renamed("152.5", "call", "BOVAK1500"),
             renamed("145.0", "call", "BOVAK1550"), renamed("150.0", "put", "BOVAK1500"),
             renamed("152.5", "put", "BOVAW1500"), renamed("147.5", "call", "BOVAK1525")]
    for broken in cases:
        for pick in (False, True):
            with pytest.raises(DeskRefusal) as refusal:
                desk_body(broken, good, "", "", pick)
            assert str(refusal.value) == REPEATED
    for pick in (False, True):
        names = [attrs["id"] for _, attrs, _ in offers(desk_body(view, good, "", "", pick))]
        assert len(names) == len(set(names)) == (84 if pick else 0)
    unique = renamed("147.5", "call", "BOVAK9999")
    assert desk_body(unique, good, "", "", True).count('data-junta="BOVAK9999 ') == 2


def test_pa12_static_pages_are_the_base_bytes_but_for_the_sentence_of_the_ticket() -> None:
    """Cadeia, Mesa e boleta estáticas: os bytes da 9c15aa7, trocada só a frase do pé (R16).

    Achado A2 do revisor: o estilo dos botões de oferta tinha ido parar na Mesa estática, que
    não tem botão. O estilo é só do servidor.
    """
    old = "Tela gerada do replay. Não envia, não altera e não cancela ordem."
    new = ("Tela gerada do replay. Quem envia, altera ou cancela ordem é o motor do simulador, "
           "nunca esta tela.")
    view, plain = chain(), ticket()
    pages = {"cadeia": render_chain(view), "mesa": render_desk(view, plain),
             "boleta": render_ticket(plain)}
    assert sorted(pages) == sorted(BASE_PAGES)
    for name, html in pages.items():
        assert html.count(new) == (0 if name == "cadeia" else 1) and old not in html
        assert "td button" not in html and "<button" not in html, name
        restored = html.replace(new, old).encode("utf-8")
        assert hashlib.sha256(restored).hexdigest() == BASE_PAGES[name], name
    style = desk_page.OFFER_STYLE
    assert style not in desk_page.DESK_STYLE and "td button" not in desk_page.DESK_STYLE
    assert style == ("#cadeia td button{padding:0 .3rem;border:1px solid #8a929b;background:none;"
                     "color:inherit;font-weight:inherit}"
                     "#cadeia td button:disabled{border-color:transparent;cursor:not-allowed}")
