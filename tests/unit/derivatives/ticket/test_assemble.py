"""Montar uma perna (MESA-04B): série, lado e preço-limite trocados numa versão só.

Os valores em reais deste arquivo foram calculados à mão a partir da sessão `mesa_montagem`:
100 unidades por perna; compra conta a favor do débito, venda contra.
"""
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.derivatives.ticket.engine import EngineRefusal
from backend.derivatives.ticket import models as ticket_models
from backend.derivatives.ticket.models import (
    EditableField, FieldRef, Side, TicketDraft, apply_human_edit,
)
from backend.derivatives.ticket.state import Event
from backend.derivatives.ticket.terminal import HELP, Terminal
from backend.derivatives.ticket.view import Advance, TicketView
from tests.unit.derivatives.ticket.test_terminal import play
from tests.unit.derivatives.ticket.test_view import official

NAME = "mesa_montagem"
V1 = "f152e5844b86"
ACCEPTED = "Montagem aceita: versão nova; a confirmação anterior não vale."
SHAPE = "Montagem recusada: perna, lado ou preço inválido."
OPEN = [("BOVAK1500", Side.BUY, D("3.09")), ("BOVAK1550", Side.SELL, D("1.05"))]
SYMBOL, SIDE, PRICE = EditableField.SYMBOL, EditableField.SIDE, EditableField.LIMIT_PRICE


def apply_human_edits(old: TicketDraft, changes: dict[FieldRef, object]) -> TicketDraft:
    """A função nova, buscada na hora: no vermelho ela ainda não existe e o teste falha, não quebra."""
    return ticket_models.apply_human_edits(old, changes)


def at(clock: str) -> datetime:
    """Instante UTC do pregão sintético da cadeia."""
    return datetime.fromisoformat(f"2026-11-05T{clock}+00:00").astimezone(UTC)


def never(*_: object) -> None:
    """Nenhum teste de montagem emite decisão por este caminho."""
    raise AssertionError("decisão pedida num teste que só monta")


def desk(*lines: str, clock: str = "20:00:10", upto: int = 8) -> tuple[list[str], list[TicketView]]:
    """Abre a boleta T1 da sessão e aplica as linhas; devolve as falas e as visões desenhadas."""
    session = official(NAME, 1)
    session.advance_to(upto)
    said: list[str] = []
    views: list[TicketView] = []
    Terminal(session, "T1", at(clock), decide=never, revoke=never,  # type: ignore[arg-type]
             seq=upto, tape=(), say=said.append, draw=views.append).run(lines)
    return said, views


def legs(view: TicketView) -> list[tuple[str, Side, D]]:
    """Série, lado e preço-limite de cada perna, na ordem da boleta."""
    return [(leg.serie, leg.lado, leg.preco_limite) for leg in view.pernas]


def draft() -> TicketDraft:
    """O rascunho de abertura da sessão, escrito à mão a partir do roteiro."""
    return TicketDraft.model_validate({
        "legs": tuple({"symbol": s, "side": side, "quantity": 100, "limit_price": price,
                       "lot_size": 100} for s, side, price in OPEN),
        "net_limit": D("204.00"), "gross_cap": D("600.00"),
        "send_deadline": at("20:30:00"), "order_validity": at("21:00:00"),
        "quote_snapshot_id": "mesa-montagem-8"})


def test_ta1_many_edits_make_one_version_and_lock_exactly_what_changed() -> None:
    """Três campos da perna 1 mudam juntos: uma versão a mais, três travas, o resto igual."""
    old = draft()
    changes = {FieldRef(SYMBOL, 1): "BOVAK1540", FieldRef(SIDE, 1): Side.SELL,
               FieldRef(PRICE, 1): D("1.33")}
    new = apply_human_edits(old, changes)
    assert (old.version, new.version) == (1, 2) and new.locked == frozenset(changes)
    assert new.legs[0] == old.legs[0] and old.legs[1].symbol == "BOVAK1550"
    assert (new.legs[1].symbol, new.legs[1].side, new.legs[1].limit_price,
            new.legs[1].quantity, new.legs[1].lot_size) == ("BOVAK1540", Side.SELL, D("1.33"),
                                                            100, 100)
    assert (new.net_limit, new.gross_cap, new.quote_snapshot_id) == (
        old.net_limit, old.gross_cap, old.quote_snapshot_id)
    one_by_one = old
    for ref, value in changes.items():
        one_by_one = apply_human_edit(one_by_one, ref, value)
    assert one_by_one.version == 4 and one_by_one.legs == new.legs
    assert apply_human_edit(old, FieldRef(PRICE, 0), D("3.10")) == apply_human_edits(
        old, {FieldRef(PRICE, 0): D("3.10")})


def test_ta2_a_set_of_edits_is_applied_whole_or_not_at_all() -> None:
    """Conjunto vazio, perna que não existe ou um valor inválido: nada muda no rascunho."""
    old = draft()
    with pytest.raises(ValueError, match="^edição vazia$"):
        apply_human_edits(old, {})
    with pytest.raises(ValueError, match="perna ausente"):
        apply_human_edits(old, {FieldRef(SYMBOL, 2): "BOVAK1540"})
    with pytest.raises(ValidationError):
        apply_human_edits(old, {FieldRef(SYMBOL, 1): "BOVAK1540", FieldRef(PRICE, 1): D("0")})
    with pytest.raises(ValidationError, match="série duplicada"):
        apply_human_edits(old, {FieldRef(SYMBOL, 1): "bovak1500"})
    assert old == draft() and old.version == 1 and old.locked == frozenset()


def test_ta3_the_engine_records_one_preview_for_the_whole_set_and_none_when_it_refuses() -> None:
    """`edit_many`: um evento de prévia por pedido aceito; recusa não deixa rastro de versão."""
    session = official(NAME, 1)
    engine, now = session.engine("T1"), at("20:00:10")

    def previews() -> int:
        return sum(event.kind is Event.PREVIEW for event in session.receipt("T1").events)

    before = engine.preview
    assert before is not None and previews() == 1
    engine.edit_many({FieldRef(SYMBOL, 1): "BOVAK1540", FieldRef(PRICE, 1): D("1.33")}, now)
    after = engine.preview
    assert after is not None and (after.version, previews()) == (2, 2)
    assert [(leg.symbol, leg.limit_price) for leg in after.legs] == [
        ("BOVAK1500", D("3.09")), ("BOVAK1540", D("1.33"))]
    assert after.partial_exposure == D("309.00") and after.digest != before.digest
    for bad in ({FieldRef(SYMBOL, 1): "BOVAK1510"}, {FieldRef(SYMBOL, 1): "BOVAW1450"}, {}):
        with pytest.raises(ValueError):
            engine.edit_many(bad, now)
    assert engine.preview == after and previews() == 2
    engine.edit(FieldRef(PRICE, 0), D("3.10"), now)
    assert engine.preview is not None and (engine.preview.version, previews()) == (3, 3)


ACCEPTS = [
    # linhas; pernas esperadas; desembolso se só a compra executar; motivo de não avançar
    (["montar bovak1550 bovak1540 venda 1,33"],
     [OPEN[0], ("BOVAK1540", Side.SELL, D("1.33"))], D("309.00"), None),
    (["montar bovak1550 bovak1525 venda 1,85"],
     [OPEN[0], ("BOVAK1525", Side.SELL, D("1.85"))], D("309.00"), None),
    (["montar bovak1500 bovak1475 compra 4,68"],
     [("BOVAK1475", Side.BUY, D("4.68")), OPEN[1]], D("468.00"), "limites assinados"),
    (["montar bovak1500 bovak1475 compra 4,68", "alterar limite 363"],
     [("BOVAK1475", Side.BUY, D("4.68")), OPEN[1]], D("468.00"), None),
    (["montar bovak1500 bovak1475 compra 4,68", "alterar limite 362,99"],
     [("BOVAK1475", Side.BUY, D("4.68")), OPEN[1]], D("468.00"), "limites assinados"),
    (["montar bovak1500 bovak1475 compra 4,68", "montar bovak1550 bovak1525 venda 1,85",
      "alterar limite 283"],
     [("BOVAK1475", Side.BUY, D("4.68")), ("BOVAK1525", Side.SELL, D("1.85"))], D("468.00"),
     "limites assinados"),
    (["montar bovak1550 bovak1550 compra 1,08"],
     [OPEN[0], ("BOVAK1550", Side.BUY, D("1.08"))], D("417.00"), "limites assinados"),
    (["montar bovak1550 bovaw1500 compra 2,26", "montar bovak1500 bovaw1450 venda 0,67"],
     [("BOVAW1450", Side.SELL, D("0.67")), ("BOVAW1500", Side.BUY, D("2.26"))], D("226.00"), None),
    (["montar bovak1550 bovak1545 venda 1,18"],
     [OPEN[0], ("BOVAK1545", Side.SELL, D("1.18"))], D("309.00"), "sem cotação"),
    (["MONTAR BOVAK1550 BOVAK1540 Venda 1.33", "alterar limite 176"],
     [OPEN[0], ("BOVAK1540", Side.SELL, D("1.33"))], D("309.00"), None),
    (["MONTAR BOVAK1550 BOVAK1540 Venda 1.33", "alterar limite 175,99"],
     [OPEN[0], ("BOVAK1540", Side.SELL, D("1.33"))], D("309.00"), "limites assinados"),
]
IDS = ["vende_1540_liquido_176", "vende_1525_liquido_124", "compra_1475_passa_do_limite",
       "limite_363_exato_libera", "um_centavo_a_menos_nao", "teto_bruto_653_passa_de_600",
       "duas_compras", "trava_de_puts_em_dois_passos", "serie_sem_cotacao_na_fita",
       "maiusculas_e_ponto_limite_176", "limite_175_99_nao"]


@pytest.mark.parametrize(("lines", "expected", "outlay", "blocked"), ACCEPTS, ids=IDS)
def test_ta4_an_accepted_assembly_changes_one_leg_and_the_engine_says_if_it_can_go(
    lines: list[str], expected: list[tuple[str, Side, D]], outlay: D, blocked: str | None,
) -> None:
    """Cada linha aceita é uma versão; quem diz se pode confirmar é o motor, com o motivo dele.

    Contas, com 100 unidades por perna e limite líquido de abertura 204,00 (teto bruto 600,00):
    176 = 309 − 133; 124 = 309 − 185; 363 = 468 − 105; 283 = 468 − 185 com bruto 653 = 468 + 185;
    417 = 309 + 108 (duas compras); trava de puts 159 = 226 − 67, com bruto 293 = 226 + 67.
    """
    said, views = desk(*lines, "sair")
    first, last = views[0], views[-1]
    assert legs(first) == OPEN and first.versao == 1 and first.resumo.startswith(V1)
    assert legs(last) == expected and last.versao == 1 + len(lines)
    assert [leg.quantidade for leg in last.pernas] == [100, 100]
    assert [leg.lote for leg in last.pernas] == [100, 100]
    assert last.risco.exposicao_montagem == outlay
    limits = [D(line.split()[-1].replace(",", ".")) for line in lines if "limite" in line]
    assert (last.custo.bruto_teto, last.custo.liquido_assinado) == (
        D("600.00"), limits[-1] if limits else D("204.00"))
    if blocked is None:
        assert last.avanco.situacao is Advance.CAN_CONFIRM and last.avanco.motivo is None
    else:
        assert (last.avanco.situacao, last.avanco.motivo) == (Advance.BLOCKED, blocked)
    assert said.count(ACCEPTED) == sum(line.casefold().startswith("montar") for line in lines)
    assert not any("recusada" in text for text in said)


REFUSALS = [
    ("montar bovak1550 bovak1510 venda 2,50", "Montagem recusada: posição ausente ou duplicada."),
    ("montar bovak1550 bovak1500 venda 3,02", "Montagem recusada: série duplicada."),
    ("montar bovak1500 bovak1550 compra 1,08", "Montagem recusada: série duplicada."),
    ("montar bovak1550 bovaw1450 venda 0,67", "Montagem recusada: pareamento ausente ou ambíguo."),
    ("montar bovak1550 bovak1475 venda 4,53", "Montagem recusada: pareamento ausente ou ambíguo."),
    ("montar bovak1500 bovaw1500 compra 2,26", "Montagem recusada: pareamento ausente ou ambíguo."),
    ("montar bovak9999 bovak1540 venda 1,33", SHAPE),
    ("montar 2 bovak1540 venda 1,33", SHAPE),
    ("montar bovak1550 bovak1540 vende 1,33", SHAPE),
    ("montar bovak1550 bovak1540 sell 1,33", SHAPE),
    ("montar bovak1550 bovak1540 venda abc", SHAPE),
    ("montar bovak1550 bovak1540 venda 1e1", SHAPE),
    ("montar bovak1550 bovak1540 venda 1,335", "Montagem recusada: dinheiro fora do passo de 0,01."),
    ("montar bovak1550 bovak1540 venda 0", "Montagem recusada: valor fora do permitido."),
    ("montar bovak1550 bovak1540 venda -1", "Montagem recusada: valor fora do permitido."),
    ("montar bovak1550 bov@k venda 1,33",
     "Montagem recusada: identificador da boleta ou símbolo fora do alfabeto permitido."),
    ("montar bovak1550 bovak1540 venda", HELP),
    ("montar bovak1550 bovak1540 venda 1,33 já", HELP),
    ("montar", HELP),
]


@pytest.mark.parametrize(("line", "answer"), REFUSALS, ids=[line for line, _ in REFUSALS])
def test_ta5_a_refused_assembly_says_why_and_leaves_the_ticket_as_it_was(
    line: str, answer: str,
) -> None:
    """Recusa de forma ou do motor: a frase certa, nenhuma versão nova, o mesmo resumo."""
    said, views = desk(line, "sair")
    assert said[0] == HELP and answer in said[1:] and ACCEPTED not in said
    assert len(views) == (1 if answer == HELP else 2)
    assert legs(views[-1]) == OPEN and views[-1].versao == 1 and views[-1] == views[0]
    assert views[-1].avanco.situacao is Advance.CAN_CONFIRM


def test_ta6_the_same_assembly_again_is_a_new_version_with_the_same_digest(
    tmp_path: Path,
) -> None:
    """Montar o que a perna já é: versão 2 com o resumo da 1; a confirmação da 1 não vale mais."""
    code, said, _ = play(
        tmp_path, NAME, 8, "20:00:10", "montar bovak1550 bovak1550 venda 1,05",
        f"confirmar 1 {V1}", f"confirmar 2 {V1}", "montar bovak1550 bovak1540 venda 1,33",
        "sair", day="2026-11-05")
    assert code == 0 and said.count(ACCEPTED) == 1
    assert f"T1 · Proposta · versão 2 · resumo {V1} · 05/11/2026 20:00:10 UTC · Pode confirmar" in said
    assert said.index("Recusada pelo motor: versão divergente.") < said.index(
        f"Confirmada a versão 2 (resumo {V1}).")
    assert f"Você confirmou a versão 1; a boleta está na versão 2 (resumo {V1})." in said
    assert said.count("Montagem recusada: estado incompatível.") == 1


def test_ta7_an_old_quote_warns_and_never_blocks_an_assembly() -> None:
    """Cotações com mais de 15 s: a montagem entra, a cautela aparece e o motor não bloqueia."""
    said, views = desk("montar bovak1550 bovak1540 venda 1,33", "alterar limite 255", "sair",
                       clock="20:00:30", upto=10)
    assert said.count(ACCEPTED) == 1 and views[-1].avanco.situacao is Advance.CAN_CONFIRM
    assert views[-1].mercado.nivel == "CAUTION"
    assert said.count("Mercado para esta boleta: Cautela: cotação antiga, cotação antiga") == 3


def test_ta8_the_engine_decides_who_may_assemble_not_the_terminal() -> None:
    """O terminal não conhece posição, pares nem limites: tudo isso vem do motor como recusa."""
    running = official(NAME, 2).engine("T1")
    with pytest.raises(EngineRefusal, match="^estado incompatível$"):
        running.edit_many({FieldRef(PRICE, 0): D("3.10")}, at("20:00:11"))
    opened = official(NAME, 1).engine("T1")
    assert opened.preview is not None and [leg.symbol for leg in opened.preview.legs] == [
        "BOVAK1500", "BOVAK1550"]
    assert "montar <perna> <série> <compra|venda> <preço>" in HELP
