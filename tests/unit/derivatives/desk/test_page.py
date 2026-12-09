"""Página única da Mesa: a cadeia no centro e a boleta embaixo (MESA-02B)."""
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path

import pytest
from loguru import logger

from backend.derivatives.desk.chain_screen import chain_items, chain_table, table_style
from backend.derivatives.desk.chain_view import ChainView, chain_view
from backend.derivatives.desk.page import DeskRefusal, desk_marks, render_desk
from backend.derivatives.ticket import gate
from backend.derivatives.ticket.screen import TICKET_STYLE, render_ticket, ticket_body
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.view import TicketView, ticket_view
from scripts import derivatives_desk_page as script
from tests.unit.derivatives.desk.test_chain_view import DATA
from tests.unit.derivatives.ticket.test_screen import read
from tests.unit.derivatives.ticket.test_session import FIXTURES
from tests.unit.derivatives.ticket.test_view import official

BUY, SELL = "BOVAK1500", "BOVAK1550"
MARKS = {BUY: ("ask", "Compra 100 a 3,09"), SELL: ("bid", "Venda 100 a 1,05")}
REFUSED = "a boleta e a cadeia são de ativos ou vencimentos diferentes"


def chain(around: int | None = 10) -> ChainView:
    """Cadeia sintética com o corte pedido."""
    return chain_view(DATA, around=around)


def ticket(steps: int = 1, upto: int = 2, clock: str = "20:00:03",
           name: str = "mesa_trava", day: str = "2026-11-05") -> TicketView:
    """Boleta T1 da sessão no ponto pedido."""
    session = official(name, steps)
    session.advance_to(upto)
    return ticket_view(session, "T1", datetime.fromisoformat(f"{day}T{clock}+00:00"))


def run(*args: str) -> tuple[int, list[str]]:
    """Código de saída e mensagens registradas pelo script da página."""
    said: list[str] = []
    sink = logger.add(lambda message: said.append(message.record["message"]), level="INFO",
                      filter=script.__name__)
    try:
        return script.main(list(args)), said
    finally:
        logger.remove(sink)


@contextmanager
def script_log() -> Iterator[list[str]]:
    """Tudo o que os scripts registram enquanto o bloco roda, mesmo se ele levantar."""
    said: list[str] = []
    sink = logger.add(lambda message: said.append(message.record["message"]), level="INFO",
                      filter=lambda record: str(record["name"]).startswith("scripts."))
    try:
        yield said
    finally:
        logger.remove(sink)


def session_args(name: str, steps: int, upto: int, instant: str) -> list[str]:
    """Argumentos do script para um ponto de uma sessão oficial."""
    return ["--replay", str(FIXTURES / f"{name}.replay.json"),
            "--roteiro", str(FIXTURES / f"{name}.roteiro.json"), "--passos", str(steps),
            "--avanca-ate", str(upto), "--boleta", "T1", "--instante", instant]


def test_pg1_the_page_is_the_chain_then_the_ticket_in_one_closed_document() -> None:
    """Um documento: aviso, navegação, seção da cadeia e seção da boleta, nessa ordem."""
    page = render_desk(chain(), ticket())
    assert page.startswith('<!DOCTYPE html>\n<html lang="pt-BR">') and page.endswith(
        "</section></body></html>\n")
    assert "<title>Mesa · BOVA11 · vencimento 19/11/2026</title>" in page
    order = [page.index(mark) for mark in (
        '<p data-campo="aviso" class="aviso">SIMULADO — dados sintéticos em replay; nenhuma '
        "ordem real.</p>", '<nav aria-label="Seções da Mesa">', '<section id="cadeia">',
        '<section id="boleta">')]
    assert order == sorted(order) and page.count("<section") == page.count("</section>") == 2
    assert re.findall(r'<a href="([^"]*)">([^<]*)</a>', page) == [
        ("#cadeia", "Cadeia"), ("#boleta", "Boleta T1 · Proposta")]
    assert page.count("href=") == 2 and page.count('class="aviso"') == 1
    assert read(page).policies == ["default-src 'none'; style-src 'unsafe-inline'"]
    lowered = page.lower()
    for banned in ("<script", "http:", "https:", "//", "url(", "@import", "onclick", "src=",
                   "<form", "<button", "<input", "javascript", "<link", "<img", "<iframe"):
        assert banned not in lowered, banned
    assert render_desk(chain(), ticket()) == page


def test_pg2_the_chain_section_is_the_chain_table_with_the_legs_marked() -> None:
    """A seção da cadeia é a tabela da cadeia, com as pernas da boleta marcadas."""
    view = ticket()
    assert desk_marks(view) == MARKS
    page = render_desk(chain(), view)
    section = page[page.index('<section id="cadeia">'):page.index('<section id="boleta">')]
    assert section == ('<section id="cadeia"><h2>Cadeia BOVA11</h2><dl class="meta">'
                       + chain_items(chain(), "cadeia.") + "</dl>"
                       + chain_table(chain(), MARKS, "cadeia.") + "</section>")
    fields = read(page)
    assert fields.text["cadeia.linhas.10.call.perna"] == "Compra 100 a 3,09"
    assert fields.text["cadeia.linhas.20.call.perna"] == "Venda 100 a 1,05"
    assert fields.classes["cadeia.linhas.10.call.ask"] == {"oferta", "marcada"}
    assert fields.classes["cadeia.linhas.20.call.bid"] == {"oferta", "marcada"}
    assert (fields.text["cadeia.linhas.10.call.ask"], fields.text["cadeia.linhas.20.call.bid"]
            ) == ("3,09", "1,05")
    assert page.count("marcada\"") == 2 and page.count('class="perna"') == 2
    assert fields.text["cadeia.strikes"] == "21 de 50" and "cadeia.ambiente" not in fields.text
    assert "marcada" not in chain_table(chain()) and 'class="perna"' not in chain_table(chain())


def test_pg3_the_ticket_section_is_the_ticket_page_body_byte_for_byte() -> None:
    """A boleta de baixo é a mesma da tela da boleta: o miolo, sem o documento em volta."""
    for view in (ticket(), ticket(2, 4, "20:00:06")):
        page = render_desk(chain(), view)
        body = ticket_body(view)
        assert page.endswith('<section id="boleta">' + body + "</section></body></html>\n")
        alone = render_ticket(view)
        assert alone.count(body) == 1 and alone.endswith(body + "</body></html>\n")
        assert alone.index(body) == alone.index('<div class="topo">')
    done = read(render_desk(chain(), ticket(2, 4, "20:00:06")))
    assert done.text["rotulo"] == "Concluída" and done.text["avanco"].startswith("Não se aplica")
    assert read(render_desk(chain(), ticket())).text["avanco"] == "Pode confirmar"


def test_pg4_every_field_name_on_the_page_is_unique() -> None:
    """Nenhum data-campo se repete: os da cadeia levam o prefixo «cadeia.»."""
    page = render_desk(chain(), ticket(2, 4, "20:00:06"))
    names = re.findall(r'data-campo="([^"]+)"', page)
    assert len(names) == len(set(names)) and len(names) > 350
    section = page[page.index('<section id="cadeia">'):page.index('<section id="boleta">')]
    inside = re.findall(r'data-campo="([^"]+)"', section)
    assert inside and all(name.startswith("cadeia.") for name in inside)
    assert not [name for name in names if name.startswith("cadeia.") and name not in inside]


def test_pg5_the_styles_are_the_ticket_base_plus_the_chain_rules_scoped() -> None:
    """A folha é a da boleta, mais as regras da cadeia presas à seção dela."""
    page = render_desk(chain(), ticket())
    style = page[page.index("<style>") + 7:page.index("</style>")]
    assert style.startswith(TICKET_STYLE + table_style("#cadeia "))
    scoped = table_style("#cadeia ")
    assert scoped.startswith("#cadeia table{") and "#cadeia th,#cadeia td{" in scoped
    assert "#cadeia td.marcada{" in scoped and "#cadeia .perna{" in scoped
    assert not re.search(r"(^|})(table|th|td|\.strike|\.oferta)[,{]", scoped)
    assert table_style().startswith("table{") and ".meta div dt{margin-right:.4rem}" in style


def test_pg6_a_ticket_from_another_world_is_refused() -> None:
    """Boleta de outro vencimento não divide a página com esta cadeia."""
    other = ticket(1, 2, "14:00:02", "bova_calmo", "2026-11-25")
    with pytest.raises(DeskRefusal, match=REFUSED):
        render_desk(chain(), other)
    mixed = ticket().model_copy(update={"pernas": (ticket().pernas[0], other.pernas[1])})
    with pytest.raises(DeskRefusal, match=REFUSED):
        render_desk(chain(), mixed)
    moved = chain().model_copy(update={"ativo": "PETR4"})
    with pytest.raises(DeskRefusal, match=REFUSED):
        render_desk(moved, ticket())


def test_pg7_a_leg_outside_the_shown_strikes_is_named() -> None:
    """Perna fora do corte da cadeia não some calada: a página diz qual é."""
    page = render_desk(chain(2), ticket())
    fields = read(page)
    assert fields.text["cadeia.pernas_fora"] == (
        "Pernas da boleta fora dos strikes mostrados: BOVAK1550.")
    assert fields.classes["cadeia.pernas_fora"] == {"fora", "cautela"}
    assert page.count("marcada\"") == 1 and page.count('class="perna"') == 1
    assert "cadeia.pernas_fora" not in read(render_desk(chain(), ticket())).text
    assert "cadeia.pernas_fora" not in read(render_desk(chain(None), ticket())).text


def test_pg8_the_script_writes_the_page_of_the_two_views(tmp_path: Path) -> None:
    """O arquivo é a página da cadeia do ativo e do vencimento da boleta, com a boleta."""
    out, done = tmp_path / "mesa.html", tmp_path / "fim.html"
    start = session_args("mesa_trava", 1, 2, "2026-11-05T20:00:03Z")
    assert run(*start, "--strikes", "10", "--out", str(out)) == (0, [f"Mesa gravada em {out}"])
    assert out.read_text(encoding="utf-8") == render_desk(chain(), ticket())
    end = session_args("mesa_trava", 2, 4, "2026-11-05T20:00:06Z")
    assert run(*end, "--out", str(done))[0] == 0
    assert done.read_bytes() == render_desk(chain(None), ticket(2, 4, "20:00:06")).encode()
    assert run(*start, "--out", str(out))[0] == 2
    assert out.read_text(encoding="utf-8") == render_desk(chain(), ticket())
    assert sorted(path.name for path in tmp_path.iterdir()) == ["fim.html", "mesa.html"]


@pytest.mark.parametrize(("args", "reason"), [
    (session_args("bova_calmo", 1, 2, "2026-11-25T14:00:02Z"), "cadeia sem séries"),
    ([*session_args("mesa_trava", 1, 2, "2026-11-05T20:00:03Z")[:9], "T9",
      "--instante", "2026-11-05T20:00:03Z"], "boleta não aberta neste ponto do roteiro"),
    ([*session_args("mesa_trava", 1, 2, "2026-11-05T20:00:03Z"), "--strikes", "-1"],
     "número de strikes inválido"),
])
def test_pg9_script_refusals_say_why_and_write_nothing(
    tmp_path: Path, args: list[str], reason: str,
) -> None:
    """Sessão de outro mundo, boleta inexistente e corte inválido: código 2, nada gravado."""
    assert run(*args, "--out", str(tmp_path / "mesa.html")) == (
        2, [f"Mesa não gerada: {reason}"])
    assert list(tmp_path.iterdir()) == []


def test_pg10_reading_never_issues_a_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Montar a página de uma proposta não emite decisão nem mexe no recibo da sessão."""
    def forbidden(*_: object, **__: object) -> None:
        raise AssertionError("decisão emitida ao ler")

    session = official("mesa_trava", 2)
    session.advance_to(4)
    before = list(session.receipt("T1").events)
    monkeypatch.setattr(gate, "issue", forbidden)
    now = datetime.fromisoformat("2026-11-05T20:00:06+00:00")
    render_desk(chain(), ticket_view(session, "T1", now))
    assert list(session.receipt("T1").events) == before and len(before) > 3
    args = session_args("mesa_trava", 1, 2, "2026-11-05T20:00:03Z")
    monkeypatch.setattr("scripts.derivatives_ticket_replay.issue", forbidden)
    assert run(*args, "--out", str(tmp_path / "mesa.html"))[0] == 0


def test_pg11_an_unavailable_chain_is_a_refusal_with_its_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Resposta recusada da cadeia vira «Mesa não gerada», com o código, e nada é gravado."""
    async def refused(*_: object) -> dict[str, object]:
        return {"ok": False, "error": "DEMO_UNAVAILABLE", "data": DATA}

    monkeypatch.setattr(script, "run_chain", refused)
    args = session_args("mesa_trava", 1, 2, "2026-11-05T20:00:03Z")
    assert run(*args, "--out", str(tmp_path / "mesa.html")) == (
        2, ["Mesa não gerada: cadeia sintética indisponível (DEMO_UNAVAILABLE)"])
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("defect", [KeyError, LookupError, ValueError, RuntimeError])
@pytest.mark.parametrize("broken_name", ["ticket_view", "chain_view", "render_desk"])
def test_pg12_a_defect_that_is_not_a_refusal_rises_with_its_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, defect: type[Exception], broken_name: str,
) -> None:
    """Só a boleta ausente e as duas recusas viram código 2; defeito de dentro sobe inteiro."""
    def broken(*_: object, **__: object) -> None:
        raise defect("defeito")

    monkeypatch.setattr(script, broken_name, broken)
    args = session_args("mesa_trava", 1, 2, "2026-11-05T20:00:03Z")
    with script_log() as said, pytest.raises(defect, match="defeito") as caught:
        run(*args, "--out", str(tmp_path / "mesa.html"))
    assert type(caught.value) is defect and caught.value.__cause__ is None
    assert said == [] and list(tmp_path.iterdir()) == []


def test_pg12b_only_a_missing_ticket_is_read_as_not_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pergunta «a boleta existe?» só traduz a ausência; outro erro da sessão sobe."""
    def broken(self: ReplaySession, ticket: str) -> None:
        raise RuntimeError("defeito")

    monkeypatch.setattr(ReplaySession, "engine", broken)
    args = session_args("mesa_trava", 1, 2, "2026-11-05T20:00:03Z")
    with script_log() as said, pytest.raises(RuntimeError, match="defeito"):
        run(*args, "--out", str(tmp_path / "mesa.html"))
    assert said == [] and list(tmp_path.iterdir()) == []


def puts() -> TicketView:
    """Boleta montada à mão: compra a put de 150,00 ao ask e vende a de 145,00 ao bid."""
    buy, sell = ticket().pernas
    return ticket().model_copy(update={"pernas": (
        buy.model_copy(update={"serie": "BOVAW1500", "tipo": "PUT",
                               "preco_limite": D("2.26")}),
        sell.model_copy(update={"serie": "BOVAW1450", "tipo": "PUT", "strike": D("145.00"),
                                "preco_limite": D("0.67")}))})


def test_pg13_a_put_leg_is_marked_on_the_put_side_and_never_vanishes() -> None:
    """Perna de put marca a oferta do lado das puts; fora do corte, é nomeada."""
    assert desk_marks(puts()) == {"BOVAW1500": ("ask", "Compra 100 a 2,26"),
                                  "BOVAW1450": ("bid", "Venda 100 a 0,67")}
    page = render_desk(chain(), puts())
    fields = read(page)
    assert fields.text["cadeia.linhas.10.put.serie"] == "BOVAW1500"
    assert fields.text["cadeia.linhas.10.put.perna"] == "Compra 100 a 2,26"
    assert fields.text["cadeia.linhas.0.put.perna"] == "Venda 100 a 0,67"
    assert "marcada" in fields.classes["cadeia.linhas.10.put.ask"]
    assert "marcada" in fields.classes["cadeia.linhas.0.put.bid"]
    marked = sorted(name for name, classes in fields.classes.items() if "marcada" in classes)
    assert marked == ["cadeia.linhas.0.put.bid", "cadeia.linhas.10.put.ask"]
    assert sorted(name for name in fields.text if name.endswith(".perna")) == [
        "cadeia.linhas.0.put.perna", "cadeia.linhas.10.put.perna"]
    assert "cadeia.pernas_fora" not in fields.text
    assert (fields.text["cadeia.linhas.10.put.ask"], fields.text["cadeia.linhas.0.put.bid"],
            fields.text["cadeia.linhas.0.strike"]) == ("2,26", "0,67", "145,00")
    cut = read(render_desk(chain(2), puts()))
    assert cut.text["cadeia.pernas_fora"] == (
        "Pernas da boleta fora dos strikes mostrados: BOVAW1450.")
    assert cut.text["cadeia.linhas.2.put.perna"] == "Compra 100 a 2,26"
    assert [name for name, classes in cut.classes.items() if "marcada" in classes] == [
        "cadeia.linhas.2.put.ask"]


def test_pg14_hostile_text_from_either_view_leaves_the_page_escaped() -> None:
    """Série fora do corte, nome e rótulo da boleta, ativo e aviso: tudo sai como texto."""
    serie, name, label, asset, notice = '<b>&"', "<i>&", "<script>x</script>", "<u>&", "<em>&"
    buy, sell = (leg.model_copy(update={"ativo": asset}) for leg in ticket().pernas)
    view = ticket().model_copy(update={
        "boleta": name, "rotulo": label, "aviso": notice,
        "pernas": (buy, sell.model_copy(update={"serie": serie}))})
    page = render_desk(chain().model_copy(update={"ativo": asset}), view)
    fields = read(page)
    assert fields.text["cadeia.pernas_fora"] == (
        f"Pernas da boleta fora dos strikes mostrados: {serie}.")
    assert ('Pernas da boleta fora dos strikes mostrados: &lt;b&gt;&amp;&quot;.</p>') in page
    assert re.findall(r'<a href="#boleta">([^<]*)</a>', page) == [
        "Boleta &lt;i&gt;&amp; · &lt;script&gt;x&lt;/script&gt;"]
    assert "<title>Mesa · &lt;u&gt;&amp; · vencimento 19/11/2026</title>" in page
    assert "<h2>Cadeia &lt;u&gt;&amp;</h2>" in page
    assert fields.text["aviso"] == notice
    assert '<p data-campo="aviso" class="aviso">&lt;em&gt;&amp;</p>' in page
    for raw in ("<b>", "<i>", "<script", "<u>", "<em>"):
        assert raw not in page, raw


def test_pg15_the_leg_text_written_on_the_chain_is_escaped() -> None:
    """O texto da perna, que vem do rótulo do lado na boleta, sai como texto na cadeia."""
    hostile = '<b onclick="x">&'
    buy, sell = ticket().pernas
    view = ticket().model_copy(update={"pernas": (
        buy.model_copy(update={"lado_rotulo": hostile}), sell)})
    assert desk_marks(view)[BUY] == ("ask", f"{hostile} 100 a 3,09")
    for page in (render_desk(chain(), view), chain_table(chain(), desk_marks(view))):
        assert '<span data-campo="' in page and "<b " not in page
        assert "&lt;b onclick=&quot;x&quot;&gt;&amp; 100 a 3,09</span>" in page
    assert read(render_desk(chain(), view)).text["cadeia.linhas.10.call.perna"] == (
        f"{hostile} 100 a 3,09")
