"""Terminal da boleta: confirmação de uma versão exata, digitada pelo humano."""
import builtins
import json
import os
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from loguru import logger

import scripts.derivatives_ticket_terminal as opener
from backend.derivatives.ticket.engine import EngineRefusal, TicketEngine
from backend.derivatives.ticket.gate import Action, DecisionRefusal, HumanDecision, issue
from backend.derivatives.ticket.guards import DeadlineRefusal
from backend.derivatives.ticket.models import FieldRef, Preview, TicketDraft
from backend.derivatives.ticket.replay import Replay, ReplayEvent, load_replay
from backend.derivatives.ticket.screen import render_ticket
from backend.derivatives.ticket.sequencing import Position, SequenceRefusal
from backend.derivatives.ticket.session import ReplaySession, SessionRefusal
from backend.derivatives.ticket.state import Event, InvalidTransition
from backend.derivatives.ticket.terminal import HELP, Terminal
from backend.derivatives.ticket.trigger import TriggerRefusal
from backend.derivatives.ticket.venue import VenueRefusal
from backend.derivatives.ticket.view import TicketView, ticket_view
from config.ticket_sim_config_model import load_ticket_sim_config
from scripts.derivatives_ticket_terminal import main
from tests.unit.derivatives.ticket.test_session import FIXTURES
from tests.unit.derivatives.ticket.test_view import official

V1, V2 = "2b5d64648cc3", "c35035e41650"
HEAD = "T1 · {} · versão {} · resumo {} · 25/11/2026 14:00:{} UTC · {}"
OPEN = HEAD.format("Proposta", 1, V1, "02", "Pode confirmar")
EDITED = "Alteração aceita: versão nova; a confirmação anterior não vale."
UNSENT = "Nada foi enviado ao motor."
BUY, SELL = "Compra BOVAA1500", "Venda BOVAA1550"
SENT, HALF, BOTH = "aberta", "totalmente executada; T1:BOVAA1550:1, Ordem aberta", (
    "totalmente executada; T1:BOVAA1550:1, Ordem totalmente executada")


def leg(name: str, signed: int, done: int, live: int, rest: int, average: str = "—") -> str:
    """Linha de execução de uma perna, como o terminal a diz."""
    return (f"{name}: assinada {signed} · executada {done} · aberta {live} · restante {rest} "
            f"· preço médio {average}")


def orders(text: str, first: str = "T1:BOVAA1500:1") -> str:
    """Linha das ordens; o texto começa no rótulo da primeira."""
    return f"Ordens: {first}, Ordem {text}."


START = [leg(BUY, 100, 0, 100, 0), leg(SELL, 100, 0, 0, 100), orders(SENT)]
MIDDLE = [leg(BUY, 100, 100, 0, 0, "4,2000"), leg(SELL, 100, 0, 100, 0), orders(HALF)]
END = [leg(BUY, 100, 100, 0, 0, "4,2000"), leg(SELL, 100, 100, 0, 0, "2,1000"), orders(BOTH)]


type Row = dict[str, Any]
type Rig = Callable[[list[Row], Row], None]


def rigged(name: str, rig: Rig) -> tuple[ReplaySession, tuple[ReplayEvent, ...]]:
    """Abre a T1 sobre cópia em memória da fita e da proposta oficiais, alteradas por rig."""
    tape = json.loads((FIXTURES / f"{name}.replay.json").read_text(encoding="utf-8"))
    script = json.loads((FIXTURES / f"{name}.roteiro.json").read_text(encoding="utf-8"))
    opening = script["steps"][0]
    rig(tape["events"], opening["draft"])
    replay = Replay.model_validate_json(json.dumps(tape))
    session = ReplaySession(replay, config=load_ticket_sim_config())
    session.advance_to(opening["after_seq"])
    session.open("T1", Position.model_validate_json(json.dumps(script["positions"][0])),
                 TicketDraft.model_validate_json(json.dumps(opening["draft"])),
                 datetime.fromisoformat(opening["at"]))
    return session, replay.events


class Desk:
    """Terminal da T1 sobre uma sessão oficial, com o que foi dito, desenhado e decidido."""

    def __init__(self, name: str = "bova_calmo", upto: int = 2, clock: str = "14:00:02", *,
                 rig: Rig | None = None) -> None:
        tape = load_replay(FIXTURES / f"{name}.replay.json").events
        self.session: ReplaySession = official(name, 1)
        if rig is not None:
            self.session, tape = rigged(name, rig)
        self.session.advance_to(upto)
        self.said: list[str] = []
        self.drawn: list[TicketView] = []
        self.decided: list[tuple[int, int]] = []
        self.revoked: list[tuple[str, int]] = []
        now = datetime.fromisoformat(f"2026-11-25T{clock}+00:00")
        self.terminal = Terminal(self.session, "T1", now, decide=self.decide,
                                 revoke=self.revoke, seq=upto, tape=tape,
                                 say=self.said.append, draw=self.drawn.append)

    def revoke(self, order: str, at: datetime, n: int) -> HumanDecision:
        self.revoked.append((order, n))
        return issue(Action.CANCEL_ORDER, ticket="T1", nonce=f"terminal-{n}", issued_at=at,
                     expires_at=at + timedelta(seconds=60), order_id=order)

    def decide(self, preview: Preview, at: datetime, n: int) -> HumanDecision:
        self.decided.append((preview.version, n))
        return issue(Action.EXECUTE, ticket="T1", nonce=f"terminal-{n}", issued_at=at,
                     expires_at=at + timedelta(seconds=60), preview=preview)

    def type(self, *lines: str) -> list[str]:
        """Roda os comandos e devolve só o que foi dito depois do estado inicial."""
        self.said.clear()
        self.terminal.run(iter(()))
        opening = list(self.said)
        self.said.clear()
        self.drawn.clear()
        self.terminal.run(iter(lines))
        assert self.said[:len(opening)] == opening and opening[0] == HELP
        return self.said[len(opening):]


def play(tmp_path: Path, name: str, upto: int, clock: str, *lines: str, steps: int = 1,
         ticket: str = "T1", day: str = "2026-11-25", script: Path | None = None,
         ) -> tuple[int, list[str], Path]:
    said: list[str] = []
    tela = tmp_path / f"{name}.html"
    code = main(["--replay", str(FIXTURES / f"{name}.replay.json"),
                 "--roteiro", str(script or FIXTURES / f"{name}.roteiro.json"),
                 "--passos", str(steps), "--avanca-ate", str(upto), "--boleta", ticket,
                 "--instante", f"{day}T{clock}Z", "--tela", str(tela)],
                lines=iter(lines), say=said.append)
    return code, said, tela


def test_tm1_old_confirmation_is_refused_and_the_exact_version_goes_through(
    tmp_path: Path,
) -> None:
    """Roteiro da prova de uso: altera, tenta a confirmação antiga duas vezes, confirma a atual."""
    code, said, tela = play(
        tmp_path, "bova_calmo", 2, "14:00:02",
        "alterar BOVAA1500 preço 4,15", f"confirmar 1 {V1}", "alterar bovaa1500 preco 4.20",
        f"confirmar 1 {V1}", f"confirmar 3 {V1.upper()}", "avançar", "avancar", "avancar",
        "sair", f"confirmar 3 {V1}")
    busy, done = "Não se aplica: Em execução", "Não se aplica: Concluída"
    assert code == 0 and said == [
        HELP,
        OPEN,
        EDITED,
        HEAD.format("Proposta", 2, V2, "02", "Pode confirmar"),
        "Recusada pelo motor: resumo divergente.",
        f"Você confirmou a versão 1; a boleta está na versão 2 (resumo {V2}).",
        HEAD.format("Proposta", 2, V2, "02", "Pode confirmar"),
        EDITED,
        HEAD.format("Proposta", 3, V1, "02", "Pode confirmar"),
        "Recusada pelo motor: versão divergente.",
        f"Você confirmou a versão 1; a boleta está na versão 3 (resumo {V1}).",
        HEAD.format("Proposta", 3, V1, "02", "Pode confirmar"),
        f"Confirmada a versão 3 (resumo {V1}).",
        HEAD.format("Em execução", 3, V1, "02", busy), *START,
        "Fita no evento 3.",
        HEAD.format("Em execução", 3, V1, "04", busy), *MIDDLE,
        "Fita no evento 4.",
        HEAD.format("Concluída", 3, V1, "05", done), *END,
        "A fita acabou.",
        HEAD.format("Concluída", 3, V1, "05", done), *END,
    ]
    page = tela.read_text(encoding="utf-8")
    assert 'data-campo="avanco" class="avanco">Não se aplica: Concluída<' in page
    assert list(tmp_path.iterdir()) == [tela]


def test_tm2_nothing_is_sent_until_the_engine_accepts_the_typed_version() -> None:
    """Recusa da ferramenta não emite decisão; recusa do motor não envia ordem; aceite envia."""
    desk = Desk()
    engine = desk.session.engine("T1")
    full = engine.preview.digest if engine.preview else ""
    assert desk.type("confirmar 0 " + V1, "confirmar 2 " + V1, "confirmar x " + V1,
                     "confirmar ١ " + V1, "confirmar -1 " + V1, "confirmar ① " + V1,
                     "confirmar ¹ " + V1, "confirmar １ " + V1, f"confirmar {'1' * 5000} {V1}",
                     "confirmar 0000000001 " + V1) == [
        f"Versão desconhecida nesta boleta. {UNSENT}", OPEN] * 10
    wrong = f"O resumo digitado não é o da versão 1: confira os 12 caracteres da tela. {UNSENT}"
    assert desk.type(f"confirmar 1 {V1[:11]}", f"confirmar 1 {V2}", "confirmar 1 zzzzzzzzzzzz",
                     f"confirmar 1 {full}0", "confirmar 1 " + "0" * 12,
                     f"confirmar 1 {full[1:13]}") == [wrong, OPEN] * 6
    assert desk.decided == [] and not engine.orders and engine.state.name == "DRAFT"
    assert desk.type("alterar BOVAA1500 preco 4.15", f"confirmar 1 {full}")[2:4] == [
        "Recusada pelo motor: resumo divergente.",
        f"Você confirmou a versão 1; a boleta está na versão 2 (resumo {V2})."]
    assert desk.decided == [(1, 1)] and not engine.orders
    other = f"O resumo digitado não é o da versão {{}}: confira os 12 caracteres da tela. {UNSENT}"
    assert desk.type(f"confirmar 1 {V2}", f"confirmar 2 {V1}", "confirmar 3 " + V2)[::2] == [
        other.format(1), other.format(2), f"Versão desconhecida nesta boleta. {UNSENT}"]
    assert desk.decided == [(1, 1)]
    assert engine.state.name == "DRAFT"
    events = desk.session.receipt("T1").events
    assert [event.kind for event in events] == [Event.PREVIEW, Event.PREVIEW]
    assert desk.type(f"confirmar 2 {V2}")[0] == f"Confirmada a versão 2 (resumo {V2})."
    assert desk.decided == [(1, 1), (2, 2)]
    assert list(engine.orders) == ["T1:BOVAA1500:1"] and engine.state.name == "WORKING"
    decision = next(json.loads(event.payload)["decision"]
                    for event in desk.session.receipt("T1").events
                    if b'"decision"' in event.payload)
    assert (decision["nonce"], decision["version"], decision["digest"][:12],
            decision["action"]) == ("terminal-2", 2, V2, "EXECUTE")
    assert desk.type(f"confirmar 2 {V2}", "alterar BOVAA1500 preco 4.20") == [
        "Recusada pelo motor: estado incompatível.",
        HEAD.format("Em execução", 2, V2, "02", "Não se aplica: Em execução"), *START,
        "Alteração recusada: estado incompatível.",
        HEAD.format("Em execução", 2, V2, "02", "Não se aplica: Em execução"), *START]
    assert desk.decided == [(1, 1), (2, 2), (2, 3)] and list(engine.orders) == ["T1:BOVAA1500:1"]


def test_tm3_edits_make_versions_and_refusals_keep_the_ticket() -> None:
    """Preço, quantidade e limite; vírgula decimal; recusa em português, sem mudar a versão."""
    desk = Desk()
    refused = "Alteração recusada: {}."
    stuck = HEAD.format("Proposta", 2, "ef327b551d89", "02", "Não avança: limites assinados")
    assert desk.type(
        "alterar BOVAA1550 quantidade 200", "alterar limite 205,00", "alterar limite abc",
        "alterar BOVAA1500 quantidade 1,5", "alterar BOVAA1500 preco -1",
        "alterar XPTO preco 1", "alterar BOVAA1500 quantidade 150") == [
        refused.format("quantidade de proteção insuficiente"), OPEN,
        EDITED, stuck,
        refused.format("série ou valor inválido"), stuck,
        refused.format("série ou valor inválido"), stuck,
        refused.format("valor fora do permitido"), stuck,
        refused.format("série ou valor inválido"), stuck,
        refused.format("quantidade deve ser múltipla do lote"), stuck]
    preview = desk.session.engine("T1").preview
    assert preview is not None and (preview.version, str(preview.net_limit)) == (2, "205.00")
    blocked = "Não avança: limites assinados"
    assert desk.type("alterar limite 210", "alterar BOVAA1500 quantidade 200",
                     "alterar BOVAA1550 quantidade 200") == [
        EDITED, HEAD.format("Proposta", 3, V1, "02", "Pode confirmar"),
        EDITED, HEAD.format("Proposta", 4, "405d4349f388", "02", blocked),
        EDITED, HEAD.format("Proposta", 5, "20d62d163b52", "02", blocked)]
    assert [leg.signed for leg in desk.session.engine("T1").legs()] == [200, 200]


def test_tm4_tape_only_moves_forward_and_the_clock_follows_it() -> None:
    """«avancar» consome um evento por vez, leva o relógio ao evento e para no fim da fita."""
    desk = Desk()
    assert desk.type("avancar", "avancar", "avancar") == [
        "Fita no evento 3.", HEAD.format("Proposta", 1, V1, "04", "Pode confirmar"),
        "Fita no evento 4.", HEAD.format("Proposta", 1, V1, "05", "Pode confirmar"),
        "A fita acabou.", HEAD.format("Proposta", 1, V1, "05", "Pode confirmar")]
    assert [view.instante.second for view in desk.drawn] == [2, 4, 5, 5]
    late = Desk()
    assert late.type(f"confirmar 000000001 {V1}", "avancar", "avancar")[-4:] == [HEAD.format(
        "Concluída", 1, V1, "05", "Não se aplica: Concluída"), *END]
    assert [leg.executed for leg in late.session.engine("T1").legs()] == [100, 100]


def test_tm5_market_and_verification_warnings_are_said_before_the_prompt() -> None:
    """O terminal repete o aviso de mercado e o de verificação que a tela mostra."""
    blocked = Desk("bova_adverso")
    why = "spread aberto, pouca profundidade, leilão"
    head = HEAD.format("Proposta", 1, "d40df1ac6b8c", "02", f"Não avança: {why}")
    market = f"Mercado para esta boleta: Bloqueado: {why}"
    assert blocked.type("confirmar 1 d40df1ac6b8c") == [
        f"Recusada pelo motor: {why}.", head, market]
    assert blocked.said[1:3] == [head, market] and not blocked.session.engine("T1").orders
    assert blocked.decided == [(1, 1)]
    stale = Desk("bova_vencida", 3, "14:00:20")
    caution = "Mercado para esta boleta: Cautela: cotação antiga"
    assert stale.type("confirmar 1 bc6c74993ec7") == [
        "Confirmada a versão 1 (resumo bc6c74993ec7).",
        "T1 · Em execução · versão 1 · resumo bc6c74993ec7 · 25/11/2026 14:00:20 UTC · "
        "Não se aplica: Em execução", caution, leg("Compra BOVAM1450", 200, 0, 200, 0),
        leg("Venda BOVAM1500", 200, 0, 0, 200), orders(SENT, "T1:BOVAM1450:1")]
    assert stale.said[2] == caution
    loose = Desk("bova_descoberta")
    check = ("Cuidado: venda sem cobertura rastreada de BOVAA1600. O QUIMERA não confirma a "
             "cobertura nem estima a garantia. Quem verifica é você, antes de confirmar.")
    assert loose.type("confirmar 1 60ae9ceaae85", "avancar") == [
        "Confirmada a versão 1 (resumo 60ae9ceaae85).",
        "T1 · Em execução · versão 1 · resumo 60ae9ceaae85 · 25/11/2026 14:00:02 UTC · "
        "Não se aplica: Em execução", check, leg("Venda BOVAA1600", 100, 0, 100, 0),
        orders(SENT, "T1:BOVAA1600:1"),
        "Fita no evento 3.",
        "T1 · Concluída · versão 1 · resumo 60ae9ceaae85 · 25/11/2026 14:00:04 UTC · "
        "Não se aplica: Concluída", check, leg("Venda BOVAA1600", 100, 100, 0, 0, "0,9500"),
        orders("totalmente executada", "T1:BOVAA1600:1")]
    assert loose.said[2] == check
    calm = Desk()
    assert calm.type() == [] and calm.said == [HELP, OPEN]


def test_tm6_unknown_lines_only_show_the_help_and_blank_lines_do_nothing() -> None:
    """Comando desconhecido não muda nada nem redesenha; «sair» encerra e ignora o resto."""
    desk = Desk()
    assert desk.type("ajuda", "", "   ", "confirmar 1", "confirmar", "avancar agora",
                     "CONFIRMA 1 " + V1, "sair agora", f"confirmar 1 {V1} agora") == [HELP] * 7
    assert len(desk.drawn) == 1 and desk.decided == []
    assert desk.type("alterar", "alterar BOVAA1500 strike 1") == [HELP, OPEN, HELP, OPEN]
    assert desk.type("SAIR", "avancar") == [] and desk.type("  Sair  ") == []
    assert desk.session.engine("T1").preview.version == 1  # type: ignore[union-attr]


def test_tm7_screen_file_follows_every_state_shown(tmp_path: Path) -> None:
    """A tela ao lado é a mesma visão do terminal, regravada a cada estado mostrado."""
    desk = Desk()
    desk.type("alterar BOVAA1500 preco 4.15", "foo", f"confirmar 2 {V2}", "avancar")
    assert [(view.versao, view.estado.value) for view in desk.drawn] == [
        (1, "DRAFT"), (2, "DRAFT"), (2, "WORKING"), (2, "WORKING")]
    code, said, tela = play(tmp_path, "bova_calmo", 2, "14:00:02",
                            "alterar BOVAA1500 preco 4.15")
    assert code == 0 and said[-1] == HEAD.format("Proposta", 2, V2, "02", "Pode confirmar")
    session = official("bova_calmo", 1)
    session.advance_to(2)
    assert tela.read_text(encoding="utf-8") != render_ticket(ticket_view(
        session, "T1", datetime.fromisoformat("2026-11-25T14:00:02+00:00")))
    assert f">{V2}<" in tela.read_text(encoding="utf-8")
    code, said, tela = play(tmp_path, "bova_adverso", 2, "14:00:02")
    session = official("bova_adverso", 1)
    session.advance_to(2)
    assert code == 0 and tela.read_text(encoding="utf-8") == render_ticket(ticket_view(
        session, "T1", datetime.fromisoformat("2026-11-25T14:00:02+00:00")))


@pytest.mark.parametrize(("change", "reason"), [
    ({"--passos": "0"}, "número de passos fora do roteiro"),
    ({"--passos": "3"}, "número de passos fora do roteiro"),
    ({"--boleta": "T9"}, "boleta não aberta neste ponto do roteiro"),
    ({"--instante": "2026-11-25T14:00:00Z"}, "passo anterior ao último evento"),
    ({"--instante": "2026-11-25T14:00:05Z"}, "passo posterior ao próximo evento"),
    ({"--instante": "2026-11-25T14:00:02"}, "instante sem fuso"),
    ({"--avanca-ate": "1"}, "retrocesso de sequência"),
    ({"--roteiro": "[]"}, "model_type"),
    ({"--roteiro": "ttl", "--passos": "2"}, "date value out of range"),
])
def test_tm8_bad_opening_ends_with_code_two_and_no_screen(
    tmp_path: Path, change: dict[str, str], reason: str,
) -> None:
    """Ponto inválido do roteiro: código 2, motivo no log, nenhum arquivo e nenhum comando lido."""
    tela = tmp_path / "tela.html"
    options = {"--replay": str(FIXTURES / "bova_calmo.replay.json"),
               "--roteiro": str(FIXTURES / "bova_calmo.roteiro.json"), "--passos": "1",
               "--avanca-ate": "2", "--boleta": "T1", "--instante": "2026-11-25T14:00:02Z",
               "--tela": str(tela)} | change
    if "--roteiro" in change:
        script = json.loads((FIXTURES / "bova_calmo.roteiro.json").read_text(encoding="utf-8"))
        absurd = json.dumps(script | {"decision_ttl_s": 10**12})
        (tmp_path / "roteiro.json").write_text(
            absurd if change["--roteiro"] == "ttl" else change["--roteiro"], encoding="utf-8")
        options["--roteiro"] = str(tmp_path / "roteiro.json")
    said: list[str] = []
    lines = iter(["confirmar 1 " + V1])
    seen: list[str] = []
    sink = logger.add(seen.append, format="{message}")
    try:
        code = main([part for pair in options.items() for part in pair], lines=lines,
                    say=said.append)
    finally:
        logger.remove(sink)
    assert code == 2 and said == [] and not tela.exists()
    assert seen == [f"Terminal encerrado: {reason}\n"] and next(lines) == "confirmar 1 " + V1


def test_tm9_existing_screen_file_is_never_overwritten_at_opening(tmp_path: Path) -> None:
    """O arquivo da tela tem de ser novo; o do usuário não é tocado."""
    tela = tmp_path / "bova_calmo.html"
    tela.write_text("meu arquivo", encoding="utf-8")
    seen: list[str] = []
    sink = logger.add(seen.append, format="{message}")
    try:
        code, said, _ = play(tmp_path, "bova_calmo", 2, "14:00:02", "sair")
    finally:
        logger.remove(sink)
    assert code == 2 and said == [] and tela.read_text(encoding="utf-8") == "meu arquivo"
    assert seen == ["Terminal encerrado: arquivo da tela já existe; escolha um nome novo\n"]


@pytest.mark.parametrize("refusal", [EngineRefusal, DecisionRefusal, SequenceRefusal,
                                     DeadlineRefusal])
def test_tm10_every_engine_refusal_is_said_and_nothing_else_is_swallowed(
    monkeypatch: pytest.MonkeyPatch, refusal: type[ValueError],
) -> None:
    """As quatro recusas do motor viram frase; defeito que não é recusa aparece como defeito."""
    desk = Desk()

    def refuse(*_: object) -> None:
        raise refusal("prazo de envio vencido")

    monkeypatch.setattr(TicketEngine, "confirm", refuse)
    monkeypatch.setattr(TicketEngine, "edit", refuse)
    assert desk.type(f"confirmar 1 {V1}", "alterar limite 205") == [
        "Recusada pelo motor: prazo de envio vencido.", OPEN,
        "Alteração recusada: prazo de envio vencido.", OPEN]

    for defect in (RuntimeError, ValueError, KeyError, InvalidTransition, SessionRefusal,
                   VenueRefusal, TriggerRefusal):
        def broken(*_: object, kind: type[Exception] = defect) -> None:
            raise kind("defeito")

        monkeypatch.setattr(TicketEngine, "confirm", broken)
        monkeypatch.setattr(TicketEngine, "edit", broken)
        for line in (f"confirmar 1 {V1}", "alterar limite 205", "alterar BOVAA1500 preco 4,15"):
            with pytest.raises(defect, match="defeito"):
                desk.type(line)


def test_tm11_script_issues_one_execute_decision_per_attempt_bound_to_the_typed_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cada tentativa que chega ao motor tem identificador próprio, validade do roteiro e prévia."""
    issued: list[tuple[object, ...]] = []

    def spy(action: Action, **kw: object) -> HumanDecision:
        preview = kw["preview"]
        assert isinstance(preview, Preview)
        issued.append((action, kw["ticket"], kw["nonce"], preview.version, preview.digest[:12],
                       str(kw["issued_at"])[11:19], str(kw["expires_at"])[11:19]))
        return issue(action, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(opener, "issue", spy)
    code, _, _ = play(tmp_path, "bova_calmo", 2, "14:00:02", "alterar BOVAA1500 preco 4.15",
                      f"confirmar 1 {V1}", f"confirmar 9 {V1}", f"confirmar 2 {V1}", "avancar",
                      f"confirmar 2 {V2}")
    assert code == 0 and issued == [
        (Action.EXECUTE, "T1", "terminal-1", 1, V1, "14:00:02", "14:01:02"),
        (Action.EXECUTE, "T1", "terminal-2", 2, V2, "14:00:04", "14:01:04")]


def test_tm12_numbers_are_plain_ascii_digits_and_the_engine_never_sees_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dígito de outra escrita, sublinhado, expoente e sinal de mais não são número aqui."""
    desk = Desk()
    seen: list[str] = []
    edit = TicketEngine.edit

    def spy(self: TicketEngine, ref: FieldRef, value: object, now: datetime) -> None:
        seen.append(str(value))
        edit(self, ref, value, now)

    monkeypatch.setattr(TicketEngine, "edit", spy)
    typed = ("alterar BOVAA1500 quantidade ٢٠٠", "alterar BOVAA1500 quantidade ２００",
             "alterar BOVAA1500 quantidade 2_00", "alterar BOVAA1500 quantidade +200",
             "alterar BOVAA1500 quantidade -100", "alterar BOVAA1500 quantidade 1e2",
             "alterar limite 1_0_5", "alterar limite 1e3", "alterar limite ２０５",
             "alterar limite +205", "alterar limite 205,", "alterar limite ,5",
             "alterar limite 2,0,5", "alterar limite nan", "alterar limite infinity",
             "alterar BOVAA1500 preco ٤,١٥", "alterar BOVAA1500 preco 4.1.5",
             "alterar BOVAＡ1500 preco 4,15", "alterar BOVAA1500 quantidade " + "1" * 5000,
             "alterar BOVAA1500 quantidade 0000000200")
    assert desk.type(*typed) == ["Alteração recusada: série ou valor inválido.",
                                 OPEN] * len(typed)
    assert seen == []
    assert desk.type("alterar limite -5,50", "alterar BOVAA1500 quantidade 000000200",
                     "alterar BOVAA1500 quantidade 999999999")[::2] == [
        EDITED, EDITED, "Alteração recusada: quantidade deve ser múltipla do lote."]
    assert seen == ["-5.50", "200", "999999999"]


@pytest.mark.parametrize("defect", [KeyError, ValueError, OSError, SessionRefusal])
def test_tm13_a_defect_during_the_session_is_not_reported_as_a_bad_opening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, defect: type[Exception],
) -> None:
    """Depois de aberto, o script não traduz erro: defeito sobe com o rastro."""
    def broken(self: Terminal, lines: object) -> None:
        raise defect("defeito")

    monkeypatch.setattr(Terminal, "run", broken)
    with pytest.raises(defect, match="defeito"):
        play(tmp_path, "bova_calmo", 2, "14:00:02", "sair")
    assert (tmp_path / "bova_calmo.html").read_text(encoding="utf-8") == ""


def test_tm14_screen_is_swapped_from_a_fresh_exclusive_file_beside_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A tela troca de uma vez, de um provisório novo; o que já existe ao lado não é tocado."""
    mine = tmp_path / "meu_relatorio.txt"
    mine.write_text("meu relatório", encoding="utf-8")
    trap = tmp_path / "bova_calmo.html.novo"
    trap.symlink_to(mine)
    swaps: list[tuple[Path, Path, str]] = []
    replace = os.replace

    def spy(src: str, dst: Path) -> None:
        swaps.append((Path(src), Path(dst), Path(src).read_text(encoding="utf-8")))
        replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    code, _, tela = play(tmp_path, "bova_calmo", 2, "14:00:02", "alterar BOVAA1500 preco 4.15")
    assert code == 0 and mine.read_text(encoding="utf-8") == "meu relatório"
    assert trap.is_symlink() and sorted(tmp_path.iterdir()) == sorted([tela, mine, trap])
    assert [(src.parent, dst) for src, dst, _ in swaps] == [(tmp_path, tela)] * 2
    assert len({src for src, _, _ in swaps} - {tela, trap}) == 2
    assert all(src.name.startswith("bova_calmo.html.") and src.name.endswith(".novo")
               for src, _, _ in swaps)
    assert swaps[1][2] == tela.read_text(encoding="utf-8") and f">{V2}<" in swaps[1][2]
    assert f">{V1}<" in swaps[0][2]


def test_tm15_decision_validity_and_ticket_come_from_the_script_and_the_command_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A validade é a do roteiro e a boleta é a pedida, não constantes do terminal."""
    issued: list[tuple[object, ...]] = []

    def spy(action: Action, **kw: object) -> HumanDecision:
        issued.append((action, kw["ticket"], kw["nonce"], str(kw["issued_at"])[11:19],
                       str(kw["expires_at"])[11:19]))
        return issue(action, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(opener, "issue", spy)
    short = tmp_path / "roteiro45.json"
    script = json.loads((FIXTURES / "bova_calmo.roteiro.json").read_text(encoding="utf-8"))
    short.write_text(json.dumps(script | {"decision_ttl_s": 45}), encoding="utf-8")
    code, said, _ = play(tmp_path, "bova_calmo", 2, "14:00:02", f"confirmar 1 {V1}",
                         script=short)
    assert code == 0 and said[2] == f"Confirmada a versão 1 (resumo {V1})."
    other = tmp_path / "t2"
    other.mkdir()
    code, said, _ = play(other, "rapido", 2, "14:00:01", "confirmar 1 9f9a4338253a", steps=2,
                         ticket="T2", day="2026-11-23")
    assert code == 0 and said[1:3] == [
        "T2 · Proposta · versão 1 · resumo 9f9a4338253a · 23/11/2026 14:00:01 UTC · "
        "Pode confirmar", "Confirmada a versão 1 (resumo 9f9a4338253a)."]
    assert issued == [(Action.EXECUTE, "T1", "terminal-1", "14:00:02", "14:00:47"),
                      (Action.EXECUTE, "T2", "terminal-1", "14:00:01", "14:01:01")]


def test_tm16_keyboard_input_ends_at_end_of_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sem linhas injetadas, lê do teclado com o prompt da boleta e para no fim da entrada."""
    prompts: list[str] = []
    typed = iter(["avancar"])

    def keyboard(prompt: str = "") -> str:
        prompts.append(prompt)
        if len(prompts) > 2:
            raise AssertionError("leu depois do fim da entrada")
        try:
            return next(typed)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr(builtins, "input", keyboard)
    said: list[str] = []
    code = main(["--replay", str(FIXTURES / "bova_calmo.replay.json"),
                 "--roteiro", str(FIXTURES / "bova_calmo.roteiro.json"), "--passos", "1",
                 "--avanca-ate", "2", "--boleta", "T1", "--instante", "2026-11-25T14:00:02Z",
                 "--tela", str(tmp_path / "tela.html")], say=said.append)
    assert code == 0 and prompts == ["boleta> ", "boleta> "]
    assert said[2:] == ["Fita no evento 3.", HEAD.format("Proposta", 1, V1, "04",
                                                         "Pode confirmar")]


def test_tm17_only_execute_and_cancel_decisions_reach_the_engine_whatever_is_typed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O efeito, não a grafia: do teclado ao motor só chegam «confirmar» e «cancelar <ordem>»."""
    reached: list[tuple[str, str]] = []
    for name in ("confirm", "discard", "arm", "disarm", "cancel", "resume", "pause",
                 "reconcile"):
        original = getattr(TicketEngine, name)

        def spy(self: TicketEngine, *args: object, _name: str = name,
                _original: object = original) -> object:
            actions = [arg.action.value for arg in args if isinstance(arg, HumanDecision)]
            reached.append((_name, ",".join(actions)))
            return _original(self, *args)  # type: ignore[operator]

        monkeypatch.setattr(TicketEngine, name, spy)
    typed = ["descartar", "descartar 1 " + V1, "discard", "armar", "armar 1 " + V1, "arm",
             "desarmar", "disarm", "cancelar", "cancelar T1:BOVAA1500:1", "cancel", "retomar",
             "resume", "pausar", "pause", "reconciliar", "negar", "negar 1 " + V1, "recusar",
             "executar", "executar 1 " + V1, f"confirmar 1 {V1}", "descartar", "cancelar",
             "cancelar T1:BOVAA1500:1", "pausar", "retomar", "avancar", "descartar", "avancar"]
    code, said, _ = play(tmp_path, "bova_calmo", 2, "14:00:02", *typed)
    assert code == 0 and reached == [("confirm", "EXECUTE"), ("cancel", "CANCEL_ORDER")]
    assert said.count(HELP) == len(typed) - 5 + 1
    assert said.count(f"Ordem desconhecida nesta boleta. {UNSENT}") == 1
    stopped = "Parada · montagem parcial"
    assert said[-4:] == [
        HEAD.format(stopped, 1, V1, "05", f"Não se aplica: {stopped}"),
        leg(BUY, 100, 100, 0, 0, "4,2000"), leg(SELL, 100, 0, 0, 100),
        orders("totalmente executada")]


PARTIAL = "43bcfec16c15"
P_BUY = leg(BUY, 200, 200, 0, 0, "4,2000")
P_ORDERS = "totalmente executada; T1:BOVAA1550:1, Ordem "


def test_tm18_execution_is_said_leg_by_leg_only_after_confirmation(tmp_path: Path) -> None:
    """Depois de confirmar, cada estado diz assinada, executada, aberta e restante por perna."""
    head = "T1 · {} · versão 1 · resumo 43bcfec16c15 · 25/11/2026 14:00:{} UTC · Não se aplica: {}"
    busy = [head.format("Em execução", clock, "Em execução") for clock in ("02", "04", "05", "07")]
    half = [P_BUY, leg(SELL, 200, 100, 100, 0, "2,1000"), orders(P_ORDERS + "parcialmente executada")]
    code, said, _ = play(tmp_path, "bova_parcial", 2, "14:00:02", f"confirmar 1 {PARTIAL}",
                         "avancar", "avancar", "avancar")
    assert code == 0 and said == [
        HELP, "T1 · Proposta · versão 1 · resumo 43bcfec16c15 · 25/11/2026 14:00:02 UTC · "
        "Pode confirmar", f"Confirmada a versão 1 (resumo {PARTIAL}).",
        busy[0], leg(BUY, 200, 0, 200, 0), leg(SELL, 200, 0, 0, 200), orders(SENT),
        "Fita no evento 3.",
        busy[1], P_BUY, leg(SELL, 200, 0, 200, 0), orders(P_ORDERS + "aberta"),
        "Fita no evento 4.",
        busy[2], "Mercado para esta boleta: Cautela: pouca profundidade", *half,
        "Fita no evento 5.", busy[3], *half]
    stopped = tmp_path / "parada"
    stopped.mkdir()
    code, said, tela = play(stopped, "bova_parcial", 7, "14:00:11", "confirmar 1 " + PARTIAL,
                            steps=3)
    label = "Parada · montagem parcial"
    state = [head.format(label, "11", label), P_BUY, leg(SELL, 200, 100, 0, 100, "2,1000"),
             orders(P_ORDERS + "cancelada")]
    assert code == 0 and said == [HELP, *state, "Recusada pelo motor: estado incompatível.",
                                  *state]
    page = tela.read_text(encoding="utf-8")
    assert '<td data-campo="pernas.1.execucao.restante" class="num">100</td>' in page
    assert "T1:BOVAA1550:1, Ordem cancelada." in page
    calm = Desk()
    assert calm.type("alterar limite 205") and calm.said[1] == OPEN
    assert not any(line.startswith(("Compra", "Venda", "Ordens")) for line in calm.said)


ASKED = "Cancelamento pedido para a ordem {}; vale quando o simulador confirmar."
LOST = "O cancelamento da ordem {} não valeu: ela está «Ordem totalmente executada»."
B_ORDER, S_ORDER = "T1:BOVAA1500:1", "T1:BOVAA1550:1"
P_HEAD = "T1 · {} · versão 1 · resumo 43bcfec16c15 · 25/11/2026 14:00:{} UTC · Não se aplica: {}"
STOPPED = "Parada · montagem parcial"


def test_tm19_cancel_stops_the_ticket_in_the_middle_and_says_when_it_took_effect() -> None:
    """Parar no meio: a venda pela metade é cancelada, e o terminal diz quando valeu."""
    desk = Desk("bova_parcial")
    desk.type(f"confirmar 1 {PARTIAL}", "avancar", "avancar")
    caution = "Mercado para esta boleta: Cautela: pouca profundidade"
    half = leg(SELL, 200, 100, 100, 0, "2,1000")
    asked = [P_HEAD.format("Em execução", "05", "Em execução"), caution, P_BUY, half,
             f"Ordens: {B_ORDER}, Ordem totalmente executada; {S_ORDER}, Cancelamento solicitado."]
    assert desk.type("cancelar t1:bovaa1550:1", f"cancelar {S_ORDER}") == [
        ASKED.format(S_ORDER), *asked, "Recusada pelo motor: ordem não cancelável.", *asked]
    assert desk.revoked == [(S_ORDER, 2), (S_ORDER, 3)] and desk.decided == [(1, 1)]
    done = [P_HEAD.format(STOPPED, "07", STOPPED), P_BUY, leg(SELL, 200, 100, 0, 100, "2,1000"),
            orders(P_ORDERS + "cancelada")]
    assert desk.type("avancar", f"cancelar {S_ORDER}", f"cancelar {B_ORDER}", "avancar") == [
        "Fita no evento 5.", f"Cancelamento confirmado: ordem {S_ORDER}.", *done,
        "Recusada pelo motor: ordem não cancelável.", *done,
        "Recusada pelo motor: ordem não cancelável.", *done,
        "Fita no evento 6.", P_HEAD.format(STOPPED, "08", STOPPED), *done[1:]]
    engine = desk.session.engine("T1")
    assert [(row.signed, row.executed, row.live) for row in engine.legs()] == [
        (200, 200, 0), (200, 100, 0)]
    kinds = [event.kind for event in desk.session.receipt("T1").events]
    assert kinds.count(Event.REQUEST_CANCEL) == 1
    asked_event = next(json.loads(event.payload) for event in desk.session.receipt("T1").events
                       if event.kind is Event.REQUEST_CANCEL)
    assert (asked_event["decision"]["nonce"], asked_event["decision"]["action"],
            asked_event["decision"]["order_id"]) == ("terminal-2", "CANCEL_ORDER", S_ORDER)


def test_tm20_a_cancel_that_loses_the_race_is_said_and_the_ticket_keeps_what_executed() -> None:
    """Cancelar é pedido: se a ordem executa antes, o terminal diz, e nada é desfeito."""
    buy = Desk()
    assert buy.type(f"cancelar {B_ORDER}") == [
        f"Ordem desconhecida nesta boleta. {UNSENT}", OPEN]
    assert buy.revoked == []
    buy.type(f"confirmar 1 {V1}")
    assert buy.type(f"cancelar {B_ORDER}")[0] == ASKED.format(B_ORDER)
    head = HEAD.format(STOPPED, 1, V1, "04", f"Não se aplica: {STOPPED}")
    kept = [leg(BUY, 100, 100, 0, 0, "4,2000"), leg(SELL, 100, 0, 0, 100),
            orders("totalmente executada")]
    assert buy.type("avancar", "avancar", f"confirmar 1 {V1}")[:9] == [
        "Fita no evento 3.", LOST.format(B_ORDER), head, *kept,
        "Fita no evento 4.", head.replace("14:00:04", "14:00:05"), kept[0]]
    assert buy.said[-5:] == ["Recusada pelo motor: estado incompatível.",
                             head.replace("14:00:04", "14:00:05"), *kept]
    assert list(buy.session.engine("T1").orders) == [B_ORDER]
    sell = Desk()
    sell.type(f"confirmar 1 {V1}", "avancar")
    assert sell.type(f"cancelar {S_ORDER}", "avancar", "avancar") == [
        ASKED.format(S_ORDER), HEAD.format("Em execução", 1, V1, "04", "Não se aplica: Em execução"),
        leg(BUY, 100, 100, 0, 0, "4,2000"), leg(SELL, 100, 0, 100, 0),
        f"Ordens: {B_ORDER}, Ordem totalmente executada; {S_ORDER}, Cancelamento solicitado.",
        "Fita no evento 4.", LOST.format(S_ORDER),
        HEAD.format("Concluída", 1, V1, "05", "Não se aplica: Concluída"), *END,
        "A fita acabou.", HEAD.format("Concluída", 1, V1, "05", "Não se aplica: Concluída"), *END]


def test_tm21_cancel_names_exactly_one_order_of_this_ticket() -> None:
    """Só o identificador exato de uma ordem desta boleta chega ao motor."""
    desk = Desk()
    desk.type(f"confirmar 1 {V1}")
    state = [HEAD.format("Em execução", 1, V1, "02", "Não se aplica: Em execução"), *START]
    unknown = [f"Ordem desconhecida nesta boleta. {UNSENT}", *state]
    typed = ("cancelar T1:XPTO:1", "cancelar T2:BOVAA1500:1", "cancelar T1:BOVAA1500:2",
             "cancelar 1", "cancelar BOVAA1500", "cancelar T1:BOVAA1500", "cancelar T1:BOVAA1550:1",
             "cancelar T1:BOVAA1500:1:", "cancelar T１:BOVAA1500:1", "cancelar *")
    assert desk.type(*typed) == unknown * len(typed)
    assert desk.type("cancelar", f"cancelar {B_ORDER} agora", "cancelar tudo já") == [HELP] * 3
    assert desk.revoked == [] and desk.session.engine("T1").orders[B_ORDER].value == "LIVE"
    assert "cancelar <ordem>" in HELP and desk.type("CANCELAR T1:bovaA1500:1")[0] == ASKED.format(
        B_ORDER)
    assert desk.revoked == [(B_ORDER, 2)]


@pytest.mark.parametrize("refusal", [EngineRefusal, DecisionRefusal, SequenceRefusal,
                                     DeadlineRefusal])
def test_tm22_cancel_says_engine_refusals_and_lets_defects_rise(
    monkeypatch: pytest.MonkeyPatch, refusal: type[ValueError],
) -> None:
    """As quatro recusas do motor viram frase no cancelar; o resto sobe, e nada fica pendente."""
    desk = Desk()
    desk.type(f"confirmar 1 {V1}")

    def refuse(*_: object) -> None:
        raise refusal("prazo de envio vencido")

    monkeypatch.setattr(TicketEngine, "cancel", refuse)
    state = [HEAD.format("Em execução", 1, V1, "02", "Não se aplica: Em execução"), *START]
    assert desk.type(f"cancelar {B_ORDER}") == [
        "Recusada pelo motor: prazo de envio vencido.", *state]
    for defect in (RuntimeError, ValueError, KeyError, InvalidTransition, VenueRefusal):
        def broken(*_: object, kind: type[Exception] = defect) -> None:
            raise kind("defeito")

        monkeypatch.setattr(TicketEngine, "cancel", broken)
        with pytest.raises(defect, match="defeito"):
            desk.type(f"cancelar {B_ORDER}")
    monkeypatch.undo()
    assert desk.type("avancar")[:2] == ["Fita no evento 3.", HEAD.format(
        "Em execução", 1, V1, "04", "Não se aplica: Em execução")]


def test_tm23_script_issues_a_cancel_decision_bound_to_the_typed_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pelo script: uma decisão CANCEL_ORDER por tentativa, com a ordem, sem prévia."""
    issued: list[tuple[object, ...]] = []

    def spy(action: Action, **kw: object) -> HumanDecision:
        issued.append((action, kw["ticket"], kw["nonce"], kw.get("order_id"),
                       "preview" in kw, str(kw["issued_at"])[11:19], str(kw["expires_at"])[11:19]))
        return issue(action, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(opener, "issue", spy)
    code, said, tela = play(tmp_path, "bova_parcial", 2, "14:00:02", f"confirmar 1 {PARTIAL}",
                            "cancelar T1:XPTO:1", "avancar", "avancar", f"cancelar {S_ORDER}",
                            "avancar")
    assert code == 0 and issued == [
        (Action.EXECUTE, "T1", "terminal-1", None, True, "14:00:02", "14:01:02"),
        (Action.CANCEL_ORDER, "T1", "terminal-2", S_ORDER, False, "14:00:05", "14:01:05")]
    assert said[-5:] == [f"Cancelamento confirmado: ordem {S_ORDER}.",
                         P_HEAD.format(STOPPED, "07", STOPPED), P_BUY,
                         leg(SELL, 200, 100, 0, 100, "2,1000"), orders(P_ORDERS + "cancelada")]
    page = tela.read_text(encoding="utf-8")
    assert f"{S_ORDER}, Ordem cancelada." in page and "Parada · montagem parcial" in page


KEPT = "O cancelamento da ordem {} não valeu: ela está «{}»."
TAKEN = "Cancelamento confirmado: ordem {}."
REFUSED = "Recusada pelo motor: ordem não cancelável."
OUTCOME = ("O cancelamento da ordem", "Cancelamento confirmado")


def quote(seq: int, clock: str, symbol: str, bid: str, ask: str) -> Row:
    """Cotação contínua com 500 de cada lado, no dia das fitas BOVA."""
    return {"seq": seq, "ts": f"2026-11-25T{clock}Z", "type": "quote", "symbol": symbol,
            "bid": bid, "bid_size": 500, "ask": ask, "ask_size": 500, "phase": "CONTINUOUS"}


def rejection(seq: int, clock: str, order: str) -> Row:
    """Recusa explícita do simulador a um pedido de cancelamento."""
    return {"seq": seq, "ts": f"2026-11-25T{clock}Z", "type": "cancel_rejected", "order": order}


def outcomes(said: list[str]) -> list[str]:
    """Só as frases de desfecho de cancelamento, na ordem em que foram ditas."""
    return [line for line in said if line.startswith(OUTCOME)]


def test_tm24_a_cancel_the_simulator_refuses_is_said_with_the_state_the_order_is_in() -> None:
    """Recusa com a ordem aberta: «não valeu», com o rótulo dela; o pedido pode ser refeito."""
    def refuse(events: list[Row], _: Row) -> None:
        events[2] = rejection(3, "14:00:04", B_ORDER)
        events.append(quote(5, "14:00:06", "BOVAA1500", "4.15", "4.30"))

    desk = Desk(rig=refuse)
    desk.type(f"confirmar 1 {V1}")
    assert desk.type(f"cancelar {B_ORDER}")[0] == ASKED.format(B_ORDER)
    working = HEAD.format("Em execução", 1, V1, "{}", "Não se aplica: Em execução")
    assert desk.type("avancar") == [
        "Fita no evento 3.", KEPT.format(B_ORDER, "Ordem aberta"), working.format("04"), *START]
    assert desk.session.engine("T1").orders[B_ORDER].value == "LIVE"
    asked = [leg(BUY, 100, 0, 100, 0), leg(SELL, 100, 0, 0, 100),
             f"Ordens: {B_ORDER}, Cancelamento solicitado."]
    assert desk.type(f"cancelar {B_ORDER}", "avancar") == [
        ASKED.format(B_ORDER), working.format("04"), *asked,
        "Fita no evento 4.", working.format("05"), *asked]
    assert desk.type("avancar", "avancar")[:2] == ["Fita no evento 5.", TAKEN.format(B_ORDER)]
    assert outcomes(desk.said) == [TAKEN.format(B_ORDER)]
    assert desk.revoked == [(B_ORDER, 2), (B_ORDER, 3)]
    assert [row.live for row in desk.session.engine("T1").legs()] == [0, 0]


def test_tm25_a_refused_cancel_on_a_partial_order_names_the_partial_state() -> None:
    """Recusa com execução parcial: «não valeu», a ordem segue parcial e aberta."""
    def refuse(events: list[Row], _: Row) -> None:
        events[4] = rejection(5, "14:00:07", S_ORDER)

    desk = Desk("bova_parcial", rig=refuse)
    desk.type(f"confirmar 1 {PARTIAL}", "avancar", "avancar")
    assert desk.type(f"cancelar {S_ORDER}")[0] == ASKED.format(S_ORDER)
    state = [P_HEAD.format("Em execução", "07", "Em execução"),
             "Mercado para esta boleta: Cautela: pouca profundidade", P_BUY,
             leg(SELL, 200, 100, 100, 0, "2,1000"),
             orders(P_ORDERS + "parcialmente executada")]
    assert desk.type("avancar") == [
        "Fita no evento 5.", KEPT.format(S_ORDER, "Ordem parcialmente executada"), *state]
    assert desk.type("avancar")[:2] == ["Fita no evento 6.",
                                        P_HEAD.format("Em execução", "08", "Em execução")]
    assert outcomes(desk.said) == [] and desk.revoked == [(S_ORDER, 2)]
    assert desk.session.engine("T1").orders[S_ORDER].value == "PARTIAL"


def test_tm26_a_cancel_overtaken_by_the_session_close_names_the_expired_order() -> None:
    """Fechamento com o pedido em voo: a ordem expira, e o terminal diz que o pedido não valeu."""
    def close(events: list[Row], _: Row) -> None:
        events[2]["ts"], events[3]["ts"] = "2026-11-25T21:00:00Z", "2026-11-25T21:00:01Z"

    desk = Desk(rig=close)
    desk.type(f"confirmar 1 {V1}")
    assert desk.type(f"cancelar {B_ORDER}")[0] == ASKED.format(B_ORDER)
    stopped = HEAD.replace("14:00", "21:00").format("Parada", 1, V1, "{}",
                                                    "Não se aplica: Parada")
    unfilled = [leg(BUY, 100, 0, 0, 100), leg(SELL, 100, 0, 0, 100), orders("expirada")]
    assert desk.type("avancar") == [
        "Fita no evento 3.", KEPT.format(B_ORDER, "Ordem expirada"), stopped.format("00"),
        "Mercado para esta boleta: Cautela: cotação antiga", *unfilled]
    assert desk.type("avancar") == ["Fita no evento 4.", stopped.format("01"), *unfilled]
    assert desk.revoked == [(B_ORDER, 2)]
    assert desk.session.engine("T1").orders[B_ORDER].value == "EXPIRED"


def test_tm27_every_cancel_attempt_spends_a_decision_number_even_when_refused() -> None:
    """Depois de uma recusa do motor, o próximo cancelar aceito sai com o número seguinte."""
    desk = Desk()
    desk.type(f"confirmar 1 {V1}", "avancar")
    said = desk.type(f"cancelar {B_ORDER}", f"cancelar {S_ORDER}")
    assert (said[0], said[5]) == (REFUSED, ASKED.format(S_ORDER)) and len(said) == 10
    assert desk.revoked == [(B_ORDER, 2), (S_ORDER, 3)] and desk.decided == [(1, 1)]
    asked = [json.loads(event.payload)["decision"]
             for event in desk.session.receipt("T1").events if event.kind is Event.REQUEST_CANCEL]
    assert [(row["nonce"], row["order_id"]) for row in asked] == [("terminal-3", S_ORDER)]


@pytest.mark.parametrize("typed", [(B_ORDER, S_ORDER), (S_ORDER, B_ORDER)])
def test_tm28_two_cancels_in_flight_each_get_their_own_outcome_once(
    typed: tuple[str, str],
) -> None:
    """Duas ordens com pedido em voo: cada desfecho é dito no evento dele, uma vez só."""
    def two_buys(events: list[Row], draft: Row) -> None:
        draft["legs"][1].update(side="BUY", limit_price="2.15")
        draft.update(net_limit="635.00", gross_cap="635.00")
        events[2]["ask_size"] = 40
        events.append(quote(5, "14:00:06", "BOVAA1500", "4.15", "4.30"))
        events.append(quote(6, "14:00:07", "BOVAA1550", "2.10", "2.15"))

    both = "7c67620d1eea"
    desk = Desk(rig=two_buys)
    desk.type(f"confirmar 1 {both}", "avancar")
    said = desk.type(f"cancelar {typed[0]}", f"cancelar {typed[1]}")
    assert [line for line in said if line.startswith("Cancelamento pedido")] == [
        ASKED.format(typed[0]), ASKED.format(typed[1])]
    assert said[-1] == (f"Ordens: {B_ORDER}, Cancelamento solicitado; {S_ORDER}, "
                        "Cancelamento solicitado.")
    first, second, third = desk.type("avancar"), desk.type("avancar"), desk.type("avancar")
    assert first[:2] == ["Fita no evento 4.", LOST.format(S_ORDER)]
    assert first[-1] == (f"Ordens: {B_ORDER}, Cancelamento solicitado; {S_ORDER}, "
                         "Ordem totalmente executada.")
    assert second[:2] == ["Fita no evento 5.", TAKEN.format(B_ORDER)]
    assert outcomes(first + second + third) == [LOST.format(S_ORDER), TAKEN.format(B_ORDER)]
    assert desk.revoked == [(typed[0], 2), (typed[1], 3)]
    assert [(row.signed, row.executed, row.live) for row in desk.session.engine("T1").legs()] == [
        (100, 40, 0), (100, 100, 0)]


def test_tm29_the_watcher_gets_each_view_right_after_the_screen_is_redrawn(
    tmp_path: Path,
) -> None:
    """Quem observa recebe a visão que a tela acabou de mostrar e a sessão dela, por redesenho."""
    tela = tmp_path / "tela.html"
    seen: list[tuple[TicketView, bool]] = []
    sessions: list[ReplaySession] = []

    def watch(view: TicketView, session: ReplaySession) -> None:
        seen.append((view, tela.read_text(encoding="utf-8") == render_ticket(view)))
        sessions.append(session)
        assert ticket_view(session, "T1", view.instante) == view

    said: list[str] = []
    code = main(["--replay", str(FIXTURES / "bova_calmo.replay.json"),
                 "--roteiro", str(FIXTURES / "bova_calmo.roteiro.json"), "--passos", "1",
                 "--avanca-ate", "2", "--boleta", "T1", "--instante", "2026-11-25T14:00:02Z",
                 "--tela", str(tela)],
                lines=iter(["avancar", "ajuda", "alterar limite 205", "sair"]),
                say=said.append, watch=watch)
    assert code == 0 and [same for _, same in seen] == [True, True, True]
    assert len(sessions) == 3 and sessions[0] is sessions[1] is sessions[2]
    assert [(view.versao, view.instante.second) for view, _ in seen] == [(1, 2), (1, 4), (2, 4)]
    heads = [text.rsplit(" · ", 1)[0] for text in said if text.startswith("T1 · ")]
    assert heads == [f"T1 · Proposta · versão {view.versao} · resumo {view.resumo[:12]} · "
                     f"25/11/2026 14:00:{view.instante.second:02d} UTC" for view, _ in seen]
