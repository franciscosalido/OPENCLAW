"""Tela estática da cadeia espelhada: cada célula vem da visão (MESA-01)."""
import re
from functools import cache
from decimal import Decimal as D

import pytest

from backend.derivatives.desk.chain_screen import (
    CALL_COLUMNS, PUT_COLUMNS, fixed, iv_range, price, render_chain,
)
from backend.derivatives.desk.chain_view import ChainView, SideView, chain_view
from tests.unit.derivatives.desk.test_chain_view import DATA, edited, line, without
from tests.unit.derivatives.ticket.test_screen import Fields, read

ROW_1375 = ["BOVAK1375", "🇪🇺", "— – 29,70%", "0,98", "13,32", "13,17", "13,47", "137,50",
            "0,05", "0,08", "0,06", "-0,02", "22,80% – 24,60%", "BOVAW1375", "🇪🇺"]
ROW_1500 = ["BOVAK1500", "🇪🇺", "21,76% – 22,36%", "0,56", "3,05", "3,02", "3,09", "150,00",
            "2,20", "2,26", "2,23", "-0,44", "21,80% – 22,31%", "BOVAW1500", "🇪🇺"]
ROW_1620 = ["BOVAK1620", "🇪🇺", "21,12% – 22,38%", "0,05", "0,14", "0,12", "0,16", "162,00",
            "11,09", "11,40", "11,25", "-0,95", "— – 25,61%", "BOVAW1620", "🇪🇺"]
ORDER = ["call.serie", "call.modalidade", "call.vi", "call.delta", "call.ultimo", "call.bid",
         "call.ask", "strike", "put.bid", "put.ask", "put.ultimo", "put.delta", "put.vi",
         "put.serie", "put.modalidade"]


@cache
def whole() -> ChainView:
    """Visão da cadeia sintética inteira."""
    return chain_view(DATA)


@cache
def whole_page() -> str:
    """Página da cadeia sintética inteira."""
    return render_chain(whole())


def row(fields: Fields, index: int) -> list[str]:
    """Textos da linha, na ordem em que aparecem na página."""
    return [text for name, text in fields.text.items() if name.startswith(f"linhas.{index}.")]


def test_cs1_header_fields_are_the_view_in_portuguese() -> None:
    """Cabeçalho, aviso e destino, com data e número no formato brasileiro."""
    page = whole_page()
    fields = read(page)
    assert {k: v for k, v in fields.text.items() if not k.startswith("linhas.")} == {
        "aviso": "SIMULADO — cadeia sintética, só leitura; nenhuma ordem sai desta tela.",
        "ativo": "BOVA11", "preco_ativo": "150,00", "vencimento": "19/11/2026",
        "dias_uteis": "10", "foto": "05/11/2026 20:00:00 UTC", "strikes": "50 de 50",
        "ambiente": "Simulador local"}
    assert "<title>Cadeia BOVA11 · vencimento 19/11/2026</title>" in page
    assert "<h1>Cadeia BOVA11 · vencimento 19/11/2026</h1>" in page
    assert "D0 · só leitura · nenhuma ordem sai desta máquina" in page
    cut = read(render_chain(chain_view(DATA, around=8)))
    assert cut.text["strikes"] == "17 de 50"
    bare = read(render_chain(chain_view(edited(spot=None, time_to_expiry=None))))
    assert (bare.text["preco_ativo"], bare.text["dias_uteis"]) == ("—", "—")


def test_cs2_three_rows_literally() -> None:
    """Primeira, do dinheiro e última linha, célula a célula, escritas à mão."""
    page = whole_page()
    fields = read(page)
    assert row(fields, 0) == ROW_1375
    assert row(fields, 25) == ROW_1500
    assert row(fields, 49) == ROW_1620
    assert len(fields.text) == 8 + 50 * 15


def test_cs3_every_cell_is_the_view_field_it_names() -> None:
    """Cada data-campo das 50 linhas mostra o campo de mesmo nome da visão."""
    view = whole()
    page = whole_page()
    fields = read(page)
    for index, shown in enumerate(view.linhas):
        names = [name for name in fields.text if name.startswith(f"linhas.{index}.")]
        assert names == [f"linhas.{index}.{part}" for part in ORDER]
        assert fields.text[f"linhas.{index}.strike"] == price(shown.strike)
        for label, side in (("call", shown.call), ("put", shown.put)):
            assert side is not None
            base = f"linhas.{index}.{label}"
            assert fields.text[base + ".serie"] == side.serie
            assert fields.text[base + ".bid"] == price(side.bid)
            assert fields.text[base + ".ask"] == price(side.ask)
            assert fields.text[base + ".ultimo"] == price(side.ultimo)
            assert fields.text[base + ".delta"] == fixed(side.delta, 2)
            assert fields.text[base + ".vi"] == iv_range(side)


def test_cs4_bid_and_ask_hug_the_strike_on_both_sides() -> None:
    """Calls à esquerda, puts à direita, bid antes de ask, os dois colados ao strike."""
    page = whole_page()
    assert CALL_COLUMNS[-2:] == ("bid", "ask") and PUT_COLUMNS[:2] == ("bid", "ask")
    assert CALL_COLUMNS == tuple(reversed(PUT_COLUMNS[2:])) + ("bid", "ask")
    heads = re.findall(r"<th[^>]*>([^<]*)</th>", page)
    assert heads == ["Calls", "Strike", "Puts", "Série", "VI compra – venda", "Delta", "Último",
                     "Bid", "Ask", "", "Bid", "Ask", "Último", "Delta", "VI compra – venda",
                     "Série"]
    assert re.findall(r'<th class="grupo"( colspan="\d")?>', page) == [
        ' colspan="6"', "", ' colspan="6"']
    assert page.count("<tr") == 2 + 50 and page.count("<table>") == 1


def test_cs5_shading_marks_and_colours_follow_the_view() -> None:
    """Cinza só dentro do dinheiro, borda só no strike do dinheiro, vermelho só no negativo."""
    view = whole()
    page = whole_page()
    fields = read(page)
    for index, shown in enumerate(view.linhas):
        for label, side in (("call", shown.call), ("put", shown.put)):
            assert side is not None
            for part in ("vi", "delta", "ultimo", "bid", "ask"):
                classes = fields.classes[f"linhas.{index}.{label}.{part}"]
                assert ("dentro" in classes) is side.dentro_do_dinheiro
                assert ("oferta" in classes) is (part in ("bid", "ask"))
                assert ("neg" in classes) is (part == "delta" and label == "put")
        assert fields.classes[f"linhas.{index}.strike"] == {"strike"}
    assert page.count('<tr class="dinheiro">') == 1
    assert '<tr class="dinheiro"><td class="txt"><span data-campo="linhas.25.call.serie">' in page
    assert page.count('<td class="txt dentro">') == 49 and page.count('<td class="txt">') == 51
    none = render_chain(chain_view(edited(spot=None)))
    assert 'class="dinheiro"' not in none and 'dentro"' not in none
    assert page.count('dentro"') == 49 * 6


@pytest.mark.parametrize(("value", "places", "scale", "text"), [
    (0.2206, 2, 100, "22,06"), (0.220649, 2, 100, "22,06"), (0.22065, 2, 100, "22,06"),
    (0.22075, 2, 100, "22,08"), (0.5585907543906071, 2, 1, "0,56"), (-0.385, 2, 1, "-0,38"),
    (-0.001, 2, 1, "0,00"), (0.0, 2, 1, "0,00"), (-0.0, 2, 1, "0,00"), (1.0, 2, 1, "1,00"),
    (12.5, 0, 1, "12"), (13.5, 0, 1, "14"), (1e-9, 2, 100, "0,00"), (2.5, 2, 100, "250,00"),
    (None, 2, 1, "—"), (float("nan"), 2, 1, "—"), (float("inf"), 2, 1, "—"),
    (float("-inf"), 2, 100, "—"),
])
def test_cs6_fixed_rounds_half_even_and_never_shows_minus_zero(
    value: float | None, places: int, scale: int, text: str,
) -> None:
    """Casas fixas, vírgula decimal, metade para o par; ausente e não finito viram traço."""
    assert fixed(value, places, scale) == text


def test_cs7_absent_numbers_are_dashes_never_zeros() -> None:
    """Oferta, último, VI e delta ausentes aparecem como traço; zero aparece como zero."""
    view = whole()
    assert (price(None), price(D("2.2")), price(D("0")), price(D("13.47"))) == (
        "—", "2,20", "0,00", "13,47")
    side = line(view, "150.0").call
    assert iv_range(side.model_copy(update={"vi_compra": None, "vi_venda": None})) == "—"
    assert iv_range(side.model_copy(update={"vi_compra": None})) == "— – 22,36%"
    assert iv_range(side.model_copy(update={"vi_venda": None})) == "21,76% – —"
    assert iv_range(side.model_copy(update={"vi_compra": 0.0, "vi_venda": 0.0})) == (
        "0,00% – 0,00%")
    data = edited("BOVAK1500", bid=None, ask=None, last=None, greeks=None, iv=None)
    fields = read(render_chain(chain_view(data)))
    assert row(fields, 25)[:7] == ["BOVAK1500", "🇪🇺", "—", "—", "—", "—", "—"]
    assert "neg" not in fields.classes["linhas.25.call.delta"]


def test_cs8_a_missing_side_is_one_wide_dash() -> None:
    """Lado sem série ocupa as seis colunas com um traço e mantém o strike no centro."""
    page = render_chain(chain_view(without("BOVAW1500", "BOVAK1505")))
    fields = read(page)
    assert row(fields, 25) == [*ROW_1500[:8], "—"]
    assert row(fields, 26)[:2] == ["—", "150,50"]
    assert page.count('<td colspan="6" data-campo="linhas.25.put" class="vazio">—</td>') == 1
    assert page.count('<td colspan="6" data-campo="linhas.26.call" class="vazio">—</td>') == 1
    assert page.count("colspan=\"6\"") == 4


def test_cs9_notes_and_styles_are_shown_and_text_is_escaped() -> None:
    """Avisos da série em destaque, modalidade com rótulo acessível, texto sempre escapado."""
    view = whole()
    page = whole_page()
    data = edited("BOVAK1500", supported=False, exercise_style="AMERICAN",
                  quality_flags=["stale", "missing_bid"])
    next(r for r in data["rows"] if r["symbol"] == "BOVAW1500")["exercise_style"] = "UNKNOWN"
    page = render_chain(chain_view(data))
    fields = read(page)
    assert [fields.text[f"linhas.25.call.avisos.{i}"] for i in range(3)] == [
        "sem oferta de compra", "cotação antiga", "sem preço teórico"]
    assert fields.classes["linhas.25.call.avisos.0"] == {"cautela"}
    assert ('<span data-campo="linhas.25.call.modalidade" class="mod" role="img" '
            'title="Americana" aria-label="Americana">🇺🇸</span>') in page
    assert ('<span data-campo="linhas.25.put.modalidade" class="mod" role="img" '
            'title="Modalidade desconhecida" aria-label="Modalidade desconhecida">?</span>'
            ) in page
    assert 'title="Europeia" aria-label="Europeia">🇪🇺</span>' in page
    hostile = SideView(**{**line(view, "150.0").call.model_dump(),
                          "serie": '<b>"X"&', "avisos": ("<i>a</i>",)})
    lines = (view.linhas[25].model_copy(update={"call": hostile}),)
    shown = render_chain(ChainView(**{**view.model_dump(), "ativo": "A<&>B", "linhas": lines,
                                      "aviso": "<script>x</script>"}))
    assert "<b>" not in shown and "<i>" not in shown and "<script" not in shown
    assert "&lt;b&gt;&quot;X&quot;&amp;" in shown and "A&lt;&amp;&gt;B" in shown
    assert shown.count("A&lt;&amp;&gt;B") == 3 and "A<&>B" not in shown
    assert read(shown).text["linhas.0.call.serie"] == '<b>"X"&'


def test_cs10_the_page_is_static_closed_and_cannot_act() -> None:
    """Sem script, sem rede, sem formulário, sem link: a página só pode ser lida."""
    view = whole()
    page = whole_page()
    fields = read(page)
    assert fields.policies == ["default-src 'none'; style-src 'unsafe-inline'"]
    assert set(fields.tags) == {
        "body", "dd", "div", "dl", "dt", "h1", "head", "html", "meta", "p", "small", "span",
        "strong", "style", "table", "tbody", "td", "th", "thead", "title", "tr"}
    lowered = page.lower()
    for banned in ("<script", "http:", "https:", "//", "url(", "@import", "onclick", "href",
                   "src=", "<form", "<button", "<input", "<a ", "javascript", "<link", "<img"):
        assert banned not in lowered, banned
    assert page.startswith('<!DOCTYPE html>\n<html lang="pt-BR">') and page.endswith("</html>\n")
    assert "não monta, não envia e não cancela ordem" in page
    assert render_chain(view) == page


@pytest.mark.parametrize(("delta", "text", "red"), [
    (-0.001, "0,00", False), (-0.004999, "0,00", False), (-0.005, "0,00", False),
    (-0.0051, "-0,01", True), (-0.44, "-0,44", True), (0.004, "0,00", False),
    (0.0, "0,00", False), (-0.0, "0,00", False), (0.56, "0,56", False),
])
def test_cs11_red_follows_the_number_shown_not_the_raw_delta(
    delta: float, text: str, red: bool,
) -> None:
    """Vermelho só quando o número que aparece é negativo; «0,00» nunca fica vermelho."""
    data = edited("BOVAK1500", greeks={"delta": delta})
    fields = read(render_chain(chain_view(data)))
    assert fields.text["linhas.25.call.delta"] == text
    assert ("neg" in fields.classes["linhas.25.call.delta"]) is red


def test_cs12_each_header_label_stays_with_its_value() -> None:
    """Rótulo e valor do cabeçalho ficam num bloco só, que não se parte na quebra de linha."""
    page = whole_page()
    assert page.count("<div><dt>") == 6 and page.count("</dd></div>") == 6
    assert ('<div><dt>Foto da cadeia</dt><dd data-campo="foto">05/11/2026 20:00:00 UTC</dd>'
            "</div>") in page
    assert '<div><dt>Strikes na tela</dt><dd data-campo="strikes">50 de 50</dd></div>' in page
    assert ".meta div{white-space:nowrap}" in page
