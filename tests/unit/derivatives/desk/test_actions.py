"""Ações da Mesa pela página: botões que pedem linhas e a revisão em dois passos (MESA-04A)."""
from html.parser import HTMLParser

import pytest

from backend.derivatives.desk.actions import ACTIONS_STYLE, NOTE, OPEN, SHORT, actions, review
from backend.derivatives.desk.board import FROZEN
from backend.derivatives.desk.page import desk_body, render_desk
from backend.derivatives.desk.server import MAX_BODY, VERBS, command
from backend.derivatives.ticket import terminal
from backend.derivatives.ticket.screen import ticket_body
from backend.derivatives.ticket.state import OrderState
from backend.derivatives.ticket.view import Advance, TicketView
from tests.unit.derivatives.desk.test_page import chain, ticket
from tests.unit.derivatives.ticket.test_screen import read, view_at

POINTS = [
    ("bova_calmo", 1, 2, "2026-11-25T14:00:02"), ("bova_vencida", 1, 3, "2026-11-25T14:00:20"),
    ("bova_adverso", 1, 2, "2026-11-25T14:00:02"),
    ("bova_descoberta", 1, 2, "2026-11-25T14:00:02"),
    ("bova_parcial", 2, 2, "2026-11-25T14:00:03"), ("bova_parcial", 2, 4, "2026-11-25T14:00:06"),
    ("bova_parcial", 3, 7, "2026-11-25T14:00:11"), ("bova_calmo", 2, 4, "2026-11-25T14:00:05"),
    ("mesa_trava", 1, 2, "2026-11-05T20:00:03"), ("mesa_antiga", 1, 2, "2026-11-05T20:00:03"),
    ("mesa_antiga", 1, 4, "2026-11-05T20:00:20"), ("mesa_antiga", 1, 5, "2026-11-05T20:00:30"),
]
FIXED = {"versao", "resumo", "custo.liquido_assinado", "custo.bruto_teto", "prazo_envio",
         "validade_ordens", "risco.exposicao_montagem", "mercado", "avanco"}
Button = tuple[str, str, str | None, str, str]


class Controls(HTMLParser):
    """Lê os botões (id, linha, alvo, foco e texto) e o que mais um painel de ações traz."""

    def __init__(self) -> None:
        super().__init__()
        self.buttons: list[Button] = []
        self.inside: list[bool] = []
        self.bare: list[dict[str, str | None]] = []
        self.tags: list[str] = []
        self.names: set[str] = set()
        self._depth = 0
        self._open: dict[str, str | None] | None = None
        self._text = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.names.update(name for name, _ in attrs)
        self._depth += tag == "details"
        if tag == "button":
            self._open, self._text = dict(attrs), ""

    def handle_endtag(self, tag: str) -> None:
        self._depth -= tag == "details"
        if tag == "button" and self._open is not None:
            found = self._open
            self.buttons.append((found["id"] or "", found["data-acao"] or "",
                                 found.get("data-alvo"), found["data-foco"] or "", self._text))
            self.inside.append(self._depth > 0)
            self.bare.append(found)
            self._open = None

    def handle_data(self, data: str) -> None:
        self._text += data


def controls(page: str) -> Controls:
    """Os controles de um trecho de página."""
    parser = Controls()
    parser.feed(page)
    parser.close()
    return parser


def at(name: str, steps: int, seq: int, moment: str) -> TicketView:
    """Visão da T1 no ponto pedido de uma sessão oficial."""
    return view_at(name, steps, seq, f"{moment}+00:00")


def test_ac1_the_panel_of_a_proposal_carries_one_terminal_line_per_button() -> None:
    """Proposta da `mesa_trava`: alterar por perna, alterar limite, avançar e, na revisão, confirmar."""
    view = ticket()
    found = controls(actions(view))
    buy, sell = "BOVAK1500", "BOVAK1550"
    choose = "clique num bid (vende) ou num ask (compra) da cadeia."
    assert found.buttons == [
        ("montar-0", f"montar {buy}", f"Perna {buy}: {choose}", "montar-0",
         f"Trocar {buy} pela cadeia"),
        ("montar-1", f"montar {sell}", f"Perna {sell}: {choose}", "montar-1",
         f"Trocar {sell} pela cadeia"),
        ("preco-0", f"alterar {buy} preco", f"Novo valor: preço-limite de {buy}", "preco-0",
         f"Alterar preço-limite de {buy}"),
        ("quantidade-0", f"alterar {buy} quantidade", f"Novo valor: quantidade de {buy}",
         "quantidade-0", f"Alterar quantidade de {buy}"),
        ("preco-1", f"alterar {sell} preco", f"Novo valor: preço-limite de {sell}", "preco-1",
         f"Alterar preço-limite de {sell}"),
        ("quantidade-1", f"alterar {sell} quantidade", f"Novo valor: quantidade de {sell}",
         "quantidade-1", f"Alterar quantidade de {sell}"),
        ("limite", "alterar limite", "Novo valor: limite líquido da boleta", "limite",
         "Alterar limite líquido"),
        ("avancar", "avancar", None, "avancar", "Avançar a fita um evento"),
        ("confirmar", "confirmar 1 fd1fa10e0dd4", None, "revisar",
         "Confirmar versão 1 (resumo fd1fa10e0dd4)"),
    ]
    assert found.inside == [False] * 8 + [True]
    page = actions(view)
    assert page.startswith('<div class="acoes"><h2>Ações desta página</h2>'
                           f'<p class="nota">{NOTE}</p><div class="botoes">')
    assert page.endswith("</details></div>") and page.count("<details") == 1
    assert ('<details id="revisao"><summary id="revisar" data-foco="revisar">Revisar a versão 1 '
            "antes de confirmar</summary>") in page
    assert "open" not in page.split("<summary")[0].split("<details")[1]
    assert SHORT == terminal.SHORT == 12 and OPEN == ("LIVE", "PARTIAL")
    assert NOTE.startswith("Cada botão pede uma linha ao terminal, que decide.")


@pytest.mark.parametrize(("name", "steps", "seq", "moment"), POINTS)
def test_ac2_the_review_says_what_the_ticket_says_field_by_field(
    name: str, steps: int, seq: int, moment: str,
) -> None:
    """Pernas, limites, custo, risco, avisos, versão e resumo: os mesmos textos da boleta."""
    view = at(name, steps, seq, moment)
    shown = read(ticket_body(view))
    if view.avanco.situacao is Advance.NOT_APPLICABLE:
        assert "revisao" not in actions(view) and "confirmar" not in actions(view)
        return
    panel = review(view)
    assert panel in actions(view) and actions(view).count('id="revisao"') == 1
    said = read(panel)
    fields = {field.removeprefix("revisao.") for field in said.text}
    legs = {f"pernas.{n}" for n in range(len(view.pernas))}
    risk = {"risco.vencimento.pior_resultado"} if view.risco.vencimento else {"risco.vencimento"}
    check = {"verificacao"} & set(shown.text)
    blocked = {"sem_botao"} if view.avanco.situacao is Advance.BLOCKED else set()
    assert fields == FIXED | legs | risk | check | blocked
    for field in sorted(fields - legs - blocked):
        assert said.text["revisao." + field] == shown.text[field], field
        marked = {"cautela", "alerta"} & shown.classes[field]
        assert {"cautela", "alerta"} & said.classes["revisao." + field] == marked, field
    for n in range(len(view.pernas)):
        base = f"pernas.{n}."
        loose = " · sem cobertura rastreada" if base + "sem_cobertura_rastreada" in shown.text \
            else ""
        assert said.text[f"revisao.pernas.{n}"] == (
            f"{shown.text[base + 'lado']} {shown.text[base + 'quantidade']} "
            f"{shown.text[base + 'serie']} a {shown.text[base + 'preco_limite']} · guarda da "
            f"perna: {shown.text[base + 'guarda']}{loose}")
    assert said.tags[:3] == ["details", "summary", "ul"] and said.tags.count("dl") == 1


@pytest.mark.parametrize(("name", "steps", "seq", "moment"), POINTS)
def test_ac3_only_the_review_has_the_confirm_button_and_only_when_the_engine_would_accept(
    name: str, steps: int, seq: int, moment: str,
) -> None:
    """O botão de confirmar existe se, e só se, a visão diz «Pode confirmar»; e fica na revisão."""
    view = at(name, steps, seq, moment)
    found = controls(actions(view))
    confirming = [(button, inside) for button, inside in zip(found.buttons, found.inside)
                  if button[1].startswith("confirmar")]
    if view.avanco.situacao is not Advance.CAN_CONFIRM:
        assert confirming == [] and "Confirmar" not in actions(view)
    else:
        short = view.resumo[:12]
        assert confirming == [(("confirmar", f"confirmar {view.versao} {short}", None,
                                "revisar", f"Confirmar versão {view.versao} (resumo {short})"),
                               True)]
        assert len(short) == 12 and 'data-campo="revisao.sem_botao"' not in actions(view)
    editing = [button for button in found.buttons if button[1].startswith("alterar")]
    drafting = view.avanco.situacao is not Advance.NOT_APPLICABLE
    assert len(editing) == ((2 * len(view.pernas) + 1) if drafting else 0)
    assert ("avancar", "avancar", None, "avancar", "Avançar a fita um evento") in found.buttons


def test_ac3b_a_blocked_proposal_is_reviewed_without_a_button_and_says_why() -> None:
    """Bloqueada: a revisão abre, repete o motivo do motor e não oferece confirmar."""
    view = at("bova_adverso", 1, 2, "2026-11-25T14:00:02")
    said = read(review(view))
    assert said.text["revisao.sem_botao"] == (
        "Não há o que confirmar agora: Não avança: spread aberto, pouca profundidade, leilão.")
    assert said.classes["revisao.sem_botao"] == {"alerta"}
    assert said.text["revisao.mercado"] == "Bloqueado: spread aberto, pouca profundidade, leilão"
    assert said.classes["revisao.mercado"] == {"alerta"}
    assert "<button" not in review(view)


def test_ac4_only_an_open_order_can_be_cancelled_and_the_button_names_it() -> None:
    """Cancelar identifica a ordem; ordem executada, cancelada ou com pedido pendente não tem botão."""
    live = controls(actions(at("bova_parcial", 2, 2, "2026-11-25T14:00:03"))).buttons
    assert [button for button in live if button[1].startswith("cancelar")] == [
        ("cancelar-0", "cancelar T1:BOVAA1500:1", None, "cancelar-0",
         "Cancelar a ordem T1:BOVAA1500:1")]
    partial = controls(actions(at("bova_parcial", 2, 4, "2026-11-25T14:00:06"))).buttons
    assert [button for button in partial if button[1].startswith("cancelar")] == [
        ("cancelar-1", "cancelar T1:BOVAA1550:1", None, "cancelar-1",
         "Cancelar a ordem T1:BOVAA1550:1")]
    done = at("bova_parcial", 3, 7, "2026-11-25T14:00:11")
    assert [order.estado for order in done.ordens] == [OrderState.FILLED, OrderState.CANCELLED]
    assert "cancelar" not in actions(done)
    view = at("bova_parcial", 2, 2, "2026-11-25T14:00:03")
    for state in OrderState:
        order = view.ordens[0].model_copy(update={"estado": state})
        shown = "cancelar-0" in actions(view.model_copy(update={"ordens": (order,)}))
        assert shown is (state in (OrderState.LIVE, OrderState.PARTIAL)), state


def test_ac5_hostile_names_come_out_as_text_in_attributes_and_labels() -> None:
    """Série e ordem com aspas e sinais saem escapadas no atributo, no rótulo e na revisão."""
    view = at("bova_parcial", 2, 2, "2026-11-25T14:00:03")
    bad = '"><b>&x'
    hostile = view.model_copy(update={
        "ordens": (view.ordens[0].model_copy(update={"ordem": bad}),),
        "pernas": (view.pernas[0].model_copy(update={"serie": bad}), view.pernas[1])})
    page = actions(hostile)
    assert "<b>" not in page and bad not in page
    assert 'data-acao="cancelar &quot;&gt;&lt;b&gt;&amp;x"' in page
    assert ">Cancelar a ordem &quot;&gt;&lt;b&gt;&amp;x</button>" in page
    draft = at("bova_calmo", 1, 2, "2026-11-25T14:00:02")
    page = actions(draft.model_copy(update={
        "pernas": (draft.pernas[0].model_copy(update={"serie": bad}), draft.pernas[1]),
        "resumo": bad + "0" * 12}))
    assert "<b>" not in page and bad not in page
    assert 'data-acao="alterar &quot;&gt;&lt;b&gt;&amp;x preco"' in page
    assert 'data-alvo="Novo valor: quantidade de &quot;&gt;&lt;b&gt;&amp;x"' in page
    assert "Compra 100 &quot;&gt;&lt;b&gt;&amp;x a 4,20" in page
    assert controls(page).buttons[-1][1] == f"confirmar 1 {(bad + '0' * 12)[:12]}"


@pytest.mark.parametrize(("name", "steps", "seq", "moment"), POINTS)
def test_ac6_every_button_is_born_off_and_nothing_else_can_act_or_be_typed_in(
    name: str, steps: int, seq: int, moment: str,
) -> None:
    """Botões nascem desligados; o painel não tem campo de digitação, formulário, link nem script."""
    found = controls(actions(at(name, steps, seq, moment)))
    assert found.bare and all(
        set(button) - {"data-alvo"} == {"type", "id", "data-foco", "data-acao", "disabled"}
        and button["type"] == "button" for button in found.bare)
    assert set(found.tags) <= {"div", "h2", "p", "button", "details", "summary", "ul", "li",
                               "dl", "dt", "dd"}
    assert found.names <= {"class", "id", "type", "data-foco", "data-acao", "data-alvo",
                           "disabled", "data-campo"}
    ids = [button["id"] for button in found.bare]
    assert len(ids) == len(set(ids))
    assert {button[3] for button in found.buttons} <= {*ids, "revisar"}


@pytest.mark.parametrize(("name", "steps", "seq", "moment"), POINTS)
def test_ac7_every_line_a_button_carries_passes_the_barrier_of_the_server(
    name: str, steps: int, seq: int, moment: str,
) -> None:
    """Nenhum botão pede o que a barreira recusaria: verbo permitido, uma linha, dentro do teto."""
    for _, line, target, _, _ in controls(actions(at(name, steps, seq, moment))).buttons:
        tail = " X venda 3,10" if line.startswith("montar") else " 3,10"
        sent = (line + tail if target is not None else line).encode("utf-8")
        assert command(sent, len(sent)) == sent.decode("utf-8") and len(sent) <= MAX_BODY
        assert line.split(" ")[0] in VERBS and "sair" not in line.split(" ")
        assert (target is not None) is line.startswith(("alterar", "montar"))


def test_ac8_on_the_live_desk_the_notice_and_the_actions_go_inside_the_ticket_section() -> None:
    """Na Mesa viva: aviso de congelada, boleta e ações, nessa ordem, dentro da seção da boleta."""
    view = ticket(name="mesa_antiga")
    plain = desk_body(chain(), view)
    live = desk_body(chain(), view, FROZEN, actions(view))
    opening, body = '<section id="boleta">', ticket_body(view)
    assert live == plain.replace(opening + body + "</section>",
                                 opening + FROZEN + body + actions(view) + "</section>")
    assert live != plain and plain.count(opening + body + "</section>") == 1
    assert plain in render_desk(chain(), view) and "<button" not in render_desk(chain(), view)
    assert "congelado" not in render_desk(chain(), view)
    for rule in (".acoes{", ".botoes{", "#revisao{", "#revisao summary{", "#revisao dl{"):
        assert ACTIONS_STYLE.count(rule) == 1
    assert "url(" not in ACTIONS_STYLE and "@import" not in ACTIONS_STYLE
