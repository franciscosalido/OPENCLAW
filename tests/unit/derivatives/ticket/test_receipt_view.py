"""Contrato da visão de leitura do recibo (MESA-05.1): cadeia conferida e evento traduzido."""
import ast
import importlib
import json
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from backend.derivatives.ticket.models import EditableField, FieldRef
from backend.derivatives.ticket.receipt import Receipt, dump_rows
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.state import Event
from scripts.derivatives_ticket_replay import _read
from tests.unit.derivatives.ticket.test_session import FIXTURES
from tests.unit.derivatives.ticket.test_view import CALM, CREDIT, at, custom, official

ROOT = Path(__file__).resolve().parents[4]
MODULE = "backend/derivatives/ticket/receipt_view.py"
SCHEMA = ROOT / "docs/specs/derivatives/fase4/schemas/recibo.schema.json"
NOTICE = "SIMULADO — dados sintéticos em replay; nenhuma ordem real."
TAMPERED = "recibo vazio, adulterado ou incompleto"
SESSIONS = [("bova_adverso", "T1"), ("bova_calmo", "T1"), ("bova_descoberta", "T1"),
            ("bova_parcial", "T1"), ("bova_vencida", "T1"), ("calmo", "T1"), ("leilao", "T1"),
            ("mesa_antiga", "T1"), ("mesa_trava", "T1"), ("rapido", "T1"), ("rapido", "T2")]
LABELS = [
    "Divergência", "Fato externo", "Pausa", "Retomada", "Prévia", "Gatilho armado",
    "Gatilho atingido", "Confirmação", "Boleta negada", "Início da execução", "Conclusão",
    "Parada", "Boleta expirada", "Estado incerto", "Conciliação", "Pedido de cancelamento",
    "Ordem aberta", "Execução parcial", "Execução total", "Ordem cancelada",
    "Cancelamento recusado, ordem aberta", "Cancelamento recusado, ordem parcial",
    "Ordem expirada", "Ordem rejeitada"]
BUY, SELL = "T1:BOVAA1500:1", "T1:BOVAA1550:1"
# seq, hora, evento, rótulo, estado da boleta, ordem, estado da ordem, execução, quantidade,
# preço, versão, começo do resumo, não exibidos
PARTIAL = [
    (1, "14:00:02", "preview", "Prévia", None, None, None, None, None, None, 1, "43bcfec16c15",
     ("preview",)),
    (2, "14:00:03", "confirm", "Confirmação", "CONFIRMED", None, None, None, None, None, None,
     None, ("decision",)),
    (3, "14:00:03", "start", "Início da execução", "WORKING", None, None, None, None, None,
     None, None, ()),
    (4, "14:00:03", "venue_live", "Ordem aberta", None, BUY, "LIVE", None, None, None, None,
     None, ("request",)),
    (5, "14:00:04", "venue_fill", "Execução total", None, BUY, "FILLED", BUY + "#1", 200,
     "4.20", None, None, ("gross",)),
    (6, "14:00:04", "venue_live", "Ordem aberta", None, SELL, "LIVE", None, None, None, None,
     None, ("protection", "request")),
    (7, "14:00:05", "venue_partial", "Execução parcial", None, SELL, "PARTIAL", SELL + "#1",
     100, "2.10", None, None, ("gross",)),
    (8, "14:00:09", "request_cancel", "Pedido de cancelamento", None, SELL, None, None, None,
     None, None, None, ("decision",)),
    (9, "14:00:10", "venue_cancelled", "Ordem cancelada", None, SELL, "CANCELLED", None, None,
     None, None, None, ()),
    (10, "14:00:10", "stop", "Parada", "STOPPED", None, None, None, None, None, None, None,
     ("gross",)),
]


def rv() -> ModuleType:
    """O módulo sob teste, importado dentro do teste: no vermelho falha o teste, não a coleta."""
    return importlib.import_module("backend.derivatives.ticket.receipt_view")


def played(name: str) -> ReplaySession:
    """Sessão oficial com o roteiro inteiro e a fita até o fim."""
    session = official(name, len(_read(FIXTURES / f"{name}.roteiro.json").steps))
    session.finish()
    return session


def lines(name: str = "bova_parcial", ticket: str = "T1") -> list[str]:
    """As linhas do recibo, como o script do replay as grava."""
    return list(dump_rows(played(name).receipt(ticket)))


def value(entry: Any) -> object:
    """Texto do enum, ou None."""
    return None if entry is None else entry.value


def chain(*events: tuple[Event, Mapping[str, object]]) -> list[str]:
    """Cadeia válida, escrita pelo recibo de verdade, com os eventos dados."""
    receipt = Receipt()
    for second, (kind, payload) in enumerate(events):
        receipt.append(at(f"14:00:{second:02d}"), kind, payload)
    return list(dump_rows(receipt))


def test_rv1_partial_session_literal() -> None:
    """Compra executada, venda parcial e saldo cancelado: as dez linhas, campo a campo."""
    session = played("bova_parcial")
    view = rv().receipt_view(session, "T1")
    seen = [(line.seq, line.instante.isoformat()[11:19], line.evento.value, line.rotulo,
             value(line.estado_boleta), line.ordem, value(line.estado_ordem), line.execucao,
             line.quantidade, None if line.preco is None else str(line.preco), line.versao,
             None if line.resumo is None else line.resumo[:12], line.nao_exibidos)
            for line in view.linhas]
    assert seen == PARTIAL
    assert all(line.motivo is None and line.fato is None for line in view.linhas)
    assert type(view.linhas[4].preco) is D and view.linhas[4].preco == D("4.20")
    body = session.summary()["boletas"]["T1"]  # type: ignore[index]
    assert (view.formato, view.aviso, view.boleta, view.integridade.value, view.motivo,
            view.ancora, view.eventos, view.cabeca) == (
        1, NOTICE, "T1", "INTEGRO", None, None, 10, body["recibo_hash"])
    assert view.linhas[0].resumo == session.engine("T1").preview.digest  # type: ignore[union-attr]


@pytest.mark.parametrize("name,ticket", SESSIONS)
def test_rv2_every_official_receipt_is_read_whole_and_by_the_same_path(
        name: str, ticket: str) -> None:
    """Cada evento vira uma linha, na ordem, com o hash dele; sessão e linhas dão o mesmo."""
    module, session = rv(), played(name)
    events = session.receipt(ticket).events
    view = module.receipt_view(session, ticket)
    assert [(line.seq, line.instante, line.evento, line.hash) for line in view.linhas] == [
        (event.seq, event.ts, event.kind, event.hash) for event in events]
    body = session.summary()["boletas"][ticket]  # type: ignore[index]
    assert (view.eventos, view.cabeca) == (body["recibo_eventos"], body["recibo_hash"])
    rows = list(dump_rows(session.receipt(ticket)))
    assert module.receipt_rows_view(ticket, rows) == view
    anchored = module.receipt_rows_view(ticket, rows, expected_head=view.cabeca)
    assert anchored == view.model_copy(update={"ancora": view.cabeca})
    for line, event in zip(view.linhas, events, strict=True):
        fields = set(json.loads(event.payload))
        assert set(line.nao_exibidos) == (
            {"preview"} if event.kind is Event.PREVIEW else fields - module.SHOWN)
        assert line.rotulo == module.EVENT_LABELS_PT[event.kind]


def test_rv3_a_broken_chain_shows_no_event_and_says_why() -> None:
    """Byte trocado, linha a menos, a mais ou fora de ordem, lixo e formato: adulterado."""
    module, good = rv(), lines()
    head = json.loads(good[-1])["hash"]
    forged = good[4].replace('\\"price\\":\\"4.20\\"', '\\"price\\":\\"4.21\\"')
    assert forged != good[4]
    cases: list[tuple[list[str], str | None, str]] = [
        ([*good[:4], forged, *good[5:]], None, TAMPERED),
        (good[1:], None, TAMPERED),
        ([good[1], good[0], *good[2:]], None, TAMPERED),
        ([*good[:3], good[2], *good[3:]], None, TAMPERED),
        ([*good, good[-1]], None, TAMPERED),
        ([], None, TAMPERED),
        (good[:-1], head, TAMPERED),
        (good, "0" * 64, TAMPERED),
        (good, head[:-1], TAMPERED),
        (["x"], None, "linha de recibo inválida"),
        ([*good[:5], "{}", *good[5:]], None, "linha de recibo inválida"),
        ([good[0].replace('"formato":1', '"formato":2'), *good[1:]], None,
         "formato de recibo desconhecido"),
    ]
    for rows, anchor, reason in cases:
        view = module.receipt_rows_view("T1", rows, expected_head=anchor)
        assert (view.integridade.value, view.motivo, view.linhas, view.eventos, view.cabeca,
                view.ancora, view.boleta, view.formato, view.aviso) == (
            "ADULTERADO", reason, (), None, None, anchor, "T1", 1, NOTICE)
    whole = module.receipt_rows_view("T1", good, expected_head=head)
    assert (whole.integridade.value, whole.ancora, whole.cabeca, whole.eventos) == (
        "INTEGRO", head, head, 10)
    assert module.receipt_rows_view("T1", [row + "\n" for row in good]) == (
        module.receipt_rows_view("T1", good))


def test_rv4_without_an_anchor_a_cut_or_rebuilt_chain_still_closes() -> None:
    """O limite da conferência, dito por teste: sem âncora, cortar o fim ou refazer tudo passa.

    Com a âncora (a cabeça guardada fora do arquivo), os dois casos viram adulterado.
    """
    module, good = rv(), lines()
    head = json.loads(good[-1])["hash"]
    cut = module.receipt_rows_view("T1", good[:-1])
    assert (cut.integridade.value, cut.eventos, cut.cabeca) == (
        "INTEGRO", 9, json.loads(good[-2])["hash"])
    source = played("bova_parcial").receipt("T1")
    rebuilt = Receipt()
    for event in source.events:
        if event.kind is Event.PREVIEW:
            rebuilt.append_preview(event.ts, event.read_preview())
        else:
            payload = json.loads(event.payload)
            rebuilt.append(event.ts, event.kind, payload | (
                {"price": "4.21"} if payload.get("price") == "4.20" else {}))
    remade = list(dump_rows(rebuilt))
    view = module.receipt_rows_view("T1", remade)
    assert (view.integridade.value, view.eventos, view.linhas[4].preco) == (
        "INTEGRO", 10, D("4.21"))
    assert view.cabeca != head
    for rows in (good[:-1], remade):
        assert module.receipt_rows_view("T1", rows, expected_head=head).integridade.value == (
            "ADULTERADO")


def test_rv5_an_intact_receipt_the_view_cannot_read_is_refused_in_words() -> None:
    """Campo desconhecido, evento de outra boleta e campo de tipo errado: recusa, nunca palpite."""
    module = rv()
    fill = {"ticket": "T1", "order_id": "T1:A:1", "state": "FILLED", "execution": "T1:A:1#1",
            "quantity": 3, "price": "1.50"}
    good = module.receipt_rows_view("T1", chain((Event.VENUE_FILL, fill))).linhas[0]
    assert (good.quantidade, good.preco, good.execucao) == (3, D("1.50"), "T1:A:1#1")
    cases: list[tuple[Event, Mapping[str, object], str]] = [
        (Event.PAUSE, {"ticket": "T1", "novo": 1, "outro": 2},
         "campo desconhecido no recibo: novo, outro"),
        (Event.EXTERNAL, {"account": "sim", "symbol": "A", "fact": "f1", "kind": "exercise",
                          "quantity": 1}, "campo desconhecido no recibo: account, kind, symbol"),
        (Event.PAUSE, {"ticket": "T2"}, "evento de outra boleta"),
        (Event.PAUSE, {"ticket": "t1"}, "evento de outra boleta"),
        (Event.PAUSE, {}, "evento de outra boleta"),
        (Event.VENUE_FILL, fill | {"quantity": True}, "campo quantity não é inteiro"),
        (Event.VENUE_FILL, fill | {"quantity": "3"}, "campo quantity não é inteiro"),
        (Event.VENUE_FILL, fill | {"quantity": 3.0}, "campo quantity não é inteiro"),
        (Event.VENUE_FILL, fill | {"price": 1.5}, "campo price não é texto"),
        (Event.VENUE_FILL, fill | {"price": ""}, "campo price não é texto"),
        (Event.VENUE_FILL, fill | {"order_id": 7}, "campo order_id não é texto"),
        (Event.VENUE_FILL, fill | {"execution": ["x"]}, "campo execution não é texto"),
        (Event.VENUE_FILL, fill | {"state": 1}, "campo state não é texto"),
        (Event.DIVERGENCE, {"ticket": "T1", "order_id": "T1:A:1", "reason": 5},
         "campo reason não é texto"),
        (Event.EXTERNAL, {"ticket": "T1", "fact": None, "series": ["A"]} | {"fact": 0},
         "campo fact não é texto"),
    ]
    unexpected: list[tuple[Event, Mapping[str, object]]] = [
        (Event.VENUE_FILL, fill | {"quantity": 0}),
        (Event.VENUE_FILL, fill | {"quantity": -3}),
        (Event.VENUE_FILL, fill | {"price": "NaN"}),
        (Event.VENUE_FILL, fill | {"price": "Infinity"}),
        (Event.VENUE_FILL, fill | {"price": " 1.50"}),
        (Event.VENUE_FILL, fill | {"price": "1,50"}),
        (Event.VENUE_FILL, fill | {"price": "+1.50"}),
        (Event.VENUE_FILL, fill | {"price": "-1.50"}),
        (Event.VENUE_FILL, fill | {"price": "0"}),
        (Event.VENUE_FILL, fill | {"price": "0.00"}),
        (Event.VENUE_FILL, fill | {"price": "1.505"}),
        (Event.VENUE_FILL, fill | {"state": "WORKING"}),
        (Event.VENUE_FILL, {key: item for key, item in fill.items() if key != "execution"}),
        (Event.VENUE_FILL, {key: item for key, item in fill.items() if key != "price"}),
        (Event.VENUE_FILL, {key: item for key, item in fill.items() if key != "quantity"}),
        (Event.VENUE_LIVE, fill),
        (Event.PAUSE, {"ticket": "T1", "quantity": 3}),
        (Event.START, {"ticket": "T1", "state": "LIVE"}),
        (Event.START, {"ticket": "T1", "state": "working"}),
    ]
    for kind, payload, reason in cases:
        with pytest.raises(module.ReceiptViewRefusal) as refusal:
            module.receipt_rows_view("T1", chain((kind, payload)))
        assert str(refusal.value) == reason, payload
    for kind, payload in unexpected:
        rows = chain((Event.PAUSE, {"ticket": "T1"}), (kind, payload))
        with pytest.raises(module.ReceiptViewRefusal) as refusal:
            module.receipt_rows_view("T1", rows)
        assert str(refusal.value) == "evento 2 com conteúdo inesperado", payload
    with pytest.raises(module.ReceiptViewRefusal) as refusal:
        module.receipt_rows_view("T2", lines("rapido", "T1"))
    assert str(refusal.value) == "evento de outra boleta"
    assert issubclass(module.ReceiptViewRefusal, ValueError)
    for price in ("0.01", "1.500", "1E+1"):  # o tipo de preço do motor aceita estas formas
        rows = chain((Event.VENUE_FILL, fill | {"price": price}))
        assert str(module.receipt_rows_view("T1", rows).linhas[0].preco) == price


def test_rv6_events_the_official_sessions_do_not_have_are_read_as_the_engine_writes_them() -> None:
    """Divergência, fato externo, conciliação, negação e origem: cada campo no seu lugar."""
    module = rv()
    report = {"event": "venue_fill", "fact": "f9", "quantity": 2, "price": "1.00"}
    rows = chain(
        (Event.DIVERGENCE, {"ticket": "T1", "order_id": "T1:A:1", "reason": "execução a mais",
                            "filled": 3, "report": report}),
        (Event.DIVERGENCE, {"ticket": "T1", "order_id": "T1:A:1"}),
        (Event.EXTERNAL, {"ticket": "T1", "fact": "exercicio-1", "series": ["A", "B"]}),
        (Event.RECONCILE, {"ticket": "T1", "order_id": "T1:A:1", "state": "LIVE",
                           "evidence": "poll"}),
        (Event.RECONCILE, {"ticket": "T1", "state": "WORKING", "evidence": "poll"}),
        (Event.DENY, {"ticket": "T1", "state": "DENIED", "decision": {"action": "DISCARD"}}),
        (Event.VENUE_PARTIAL, {"ticket": "T1", "order_id": "T1:B:1", "state": "PARTIAL",
                               "execution": "T1:B:1#2", "quantity": 1, "price": "0.01",
                               "origin": "T0", "gross": {"executed": "0.01"}}),
        (Event.UNCERTAIN, {"ticket": "T1", "state": "UNCERTAIN"}),
        (Event.PAUSE, {"ticket": "T1"}),
    )
    seen = [(line.evento.value, value(line.estado_boleta), line.ordem, value(line.estado_ordem),
             line.motivo, line.fato, line.nao_exibidos)
            for line in module.receipt_rows_view("T1", rows).linhas]
    assert seen == [
        ("divergence", None, "T1:A:1", None, "execução a mais", None, ("filled", "report")),
        ("divergence", None, "T1:A:1", None, None, None, ()),
        ("external", None, None, None, None, "exercicio-1", ("series",)),
        ("reconcile", None, "T1:A:1", "LIVE", None, None, ("evidence",)),
        ("reconcile", "WORKING", None, None, None, None, ("evidence",)),
        ("deny", "DENIED", None, None, None, None, ("decision",)),
        ("venue_partial", None, "T1:B:1", "PARTIAL", None, None, ("gross", "origin")),
        ("uncertain", "UNCERTAIN", None, None, None, None, ()),
        ("pause", None, None, None, None, None, ()),
    ]


def test_rv7_every_event_has_its_own_label() -> None:
    """Os 24 tipos de evento têm rótulo, todos diferentes, na ordem em que o motor os declara."""
    labels = rv().EVENT_LABELS_PT
    assert [labels[kind] for kind in Event] == LABELS
    assert len(set(LABELS)) == len(Event) == 24 and set(labels) == set(Event)


def test_rv8_the_view_knows_every_field_the_engine_writes() -> None:
    """Alarme de deriva: todo campo que o motor grava é exibido ou está na lista dos guardados.

    Lê o texto do motor: nomes passados aos três gravadores, chaves postas em `data` e a chave
    da decisão. Campo novo no motor quebra aqui antes de sumir da tela calado.
    """
    module = rv()
    tree = ast.parse((ROOT / "backend/derivatives/ticket/engine.py").read_text(encoding="utf-8"))
    written = {"ticket"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            target = ast.unparse(node.func)
            if target in ("self._record", "self._move", "self._set_state", "data.update"):
                written |= {keyword.arg for keyword in node.keywords if keyword.arg}
        if isinstance(node, ast.Subscript) and ast.unparse(node.value) == "data" and isinstance(
                node.slice, ast.Constant):
            written.add(str(node.slice.value))
        if isinstance(node, ast.AnnAssign) and ast.unparse(node.target) == "data" and isinstance(
                node.value, ast.Dict):
            written |= {str(key.value) for key in node.value.keys
                        if isinstance(key, ast.Constant)}
        if isinstance(node, ast.FunctionDef) and node.name == "_consume":
            written |= {str(key.value) for part in ast.walk(node) if isinstance(part, ast.Dict)
                        for key in part.keys if isinstance(key, ast.Constant)}
    assert written == module.SHOWN | module.KEPT
    assert not module.SHOWN & module.KEPT
    assert module.SHOWN == {"ticket", "state", "order_id", "execution", "quantity", "price",
                            "reason", "fact"}
    assert module.KEPT == {"decision", "request", "protection", "origin", "gross", "report",
                           "filled", "series", "evidence"}


def test_rv9_view_never_changes_the_session_or_the_receipt() -> None:
    """Ler não muda resumo nem recibo; duas leituras dão a mesma visão; a visão é imutável."""
    module = rv()
    for name, ticket in (("bova_parcial", "T1"), ("rapido", "T1")):
        session = played(name)
        before = (session.summary(), list(dump_rows(session.receipt(ticket))))
        first = module.receipt_view(session, ticket)
        assert module.receipt_view(session, ticket) == first
        assert (session.summary(), list(dump_rows(session.receipt(ticket)))) == before
        with pytest.raises(ValueError):
            first.linhas = ()
        with pytest.raises(ValueError):
            first.linhas[0].seq = 9
    with pytest.raises(KeyError):
        module.receipt_view(played("calmo"), "T9")


def test_rv10_json_round_trip_published_schema_and_format() -> None:
    """A saída relê igual, recusa campo a mais, e o esquema gerado é o arquivo publicado."""
    module = rv()
    view = module.receipt_view(played("bova_parcial"), "T1")
    text = view.model_dump_json()
    assert module.ReceiptView.model_validate_json(text) == view
    data = json.loads(text)
    assert list(data) == ["formato", "aviso", "boleta", "integridade", "motivo", "ancora",
                          "eventos", "cabeca", "linhas"]
    assert list(data["linhas"][0]) == [
        "seq", "instante", "evento", "rotulo", "estado_boleta", "ordem", "estado_ordem",
        "execucao", "quantidade", "preco", "versao", "resumo", "motivo", "fato", "nao_exibidos",
        "hash"]
    assert data["linhas"][4] | {"hash": ""} == {
        "seq": 5, "instante": "2026-11-25T14:00:04Z", "evento": "venue_fill",
        "rotulo": "Execução total", "estado_boleta": None, "ordem": BUY,
        "estado_ordem": "FILLED", "execucao": BUY + "#1", "quantidade": 200, "preco": "4.20",
        "versao": None, "resumo": None, "motivo": None, "fato": None,
        "nao_exibidos": ["gross"], "hash": ""}
    assert text.startswith('{"formato":1,')
    for bad in ("true", "1.0", '"1"', "2", "0", "null"):
        with pytest.raises(ValueError):
            module.ReceiptView.model_validate_json(
                text.replace('"formato":1,', f'"formato":{bad},', 1))
    with pytest.raises(ValueError):
        module.ReceiptView.model_validate_json(json.dumps(data | {"extra": 1}))
    broken = module.receipt_rows_view("T1", [])
    assert module.ReceiptView.model_validate_json(broken.model_dump_json()) == broken
    schema = module.ReceiptView.model_json_schema(mode="serialization")
    assert schema["additionalProperties"] is False
    assert all(body["additionalProperties"] is False for body in schema["$defs"].values()
               if body.get("type") == "object")
    generated = (json.dumps(schema, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    assert SCHEMA.read_bytes() == generated
    assert sha256(generated).hexdigest() == (
        "d5b12f4316fe2d108debfc7a492c44b5dff4c43d7c753b5859dfadc14b85b954")


def test_rv11_the_models_refuse_a_view_that_contradicts_itself() -> None:
    """Íntegro sem linha, adulterado com linha, contagem, cabeça, ordem e âncora: recusados."""
    module = rv()
    view = module.receipt_view(played("bova_parcial"), "T1")
    data = json.loads(view.model_dump_json())
    two, head = data["linhas"][:2], data["cabeca"]
    bad_views: list[dict[str, object]] = [
        {"motivo": "x"}, {"linhas": []}, {"eventos": 9}, {"eventos": None}, {"cabeca": None},
        {"cabeca": two[0]["hash"]}, {"linhas": [two[1], two[0], *data["linhas"][2:]]},
        {"linhas": data["linhas"][1:], "eventos": 9}, {"ancora": "0" * 64},
        {"integridade": "ADULTERADO"}, {"integridade": "ADULTERADO", "motivo": "x"},
        {"integridade": "ADULTERADO", "motivo": "x", "linhas": [], "eventos": None},
        {"integridade": "ADULTERADO", "motivo": "x", "linhas": [], "cabeca": None},
        {"integridade": "ADULTERADO", "motivo": "x", "eventos": None, "cabeca": None},
        {"integridade": "ADULTERADO", "motivo": "", "linhas": [], "eventos": None,
         "cabeca": None},
        {"integridade": "ADULTERADO", "motivo": None, "linhas": [], "eventos": None,
         "cabeca": None},
        {"integridade": "TALVEZ"},
    ]
    for change in bad_views:
        with pytest.raises(ValueError):
            module.ReceiptView.model_validate_json(json.dumps(data | change))
    assert module.ReceiptView.model_validate_json(json.dumps(data | {"ancora": head})).ancora == (
        head)
    fill, plain, first = data["linhas"][4], data["linhas"][2], data["linhas"][0]
    bad_lines: list[tuple[dict[str, object], dict[str, object]]] = [
        (fill, {"preco": None}), (fill, {"quantidade": None}), (fill, {"execucao": None}),
        (fill, {"quantidade": 0}), (fill, {"evento": "venue_live"}),
        (fill, {"estado_boleta": "WORKING"}), (fill, {"ordem": None}), (fill, {"seq": 0}),
        (fill, {"versao": 1, "resumo": "x"}), (fill, {"extra": 1}),
        (plain, {"quantidade": 1}), (plain, {"preco": "1.00"}), (plain, {"execucao": "x"}),
        (plain, {"estado_ordem": "LIVE"}), (plain, {"versao": 1}), (plain, {"resumo": "x"}),
        (first, {"versao": None}), (first, {"resumo": None}), (first, {"versao": 0}),
        (first, {"evento": "pause"}),
    ]
    for line, change in bad_lines:
        with pytest.raises(ValueError):
            module.ReceiptEntry.model_validate_json(json.dumps(line | change))
    assert module.ReceiptEntry.model_validate_json(json.dumps(fill)).quantidade == 200


def test_rv12_module_reads_the_ticket_domain_and_draws_nothing() -> None:
    """Só importa a boleta, pydantic, json e tipos: nada de HTML, rede, arquivo ou Mesa."""
    source = (ROOT / MODULE).read_text(encoding="utf-8")
    tree = ast.parse(source)
    names = sorted({alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names}
                   | {node.module or "" for node in ast.walk(tree)
                      if isinstance(node, ast.ImportFrom)})
    assert names == [
        "backend.derivatives.ticket.models", "backend.derivatives.ticket.receipt",
        "backend.derivatives.ticket.session", "backend.derivatives.ticket.state",
        "backend.derivatives.ticket.view", "collections.abc", "decimal", "enum", "json",
        "pydantic", "typing"]
    called = {ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert "open" not in called and not any(name.startswith("json.dump") for name in called)
    assert "session.receipt" in called and source.count("session.") == 1
    assert rv().RECEIPT_VIEW_FORMAT == 1


def test_rv13_clock_of_each_line_is_the_one_in_the_receipt() -> None:
    """O instante da linha é o do evento, em UTC, e a visão não pede relógio a ninguém."""
    view = rv().receipt_view(played("calmo"), "T1")
    stamps = [line.instante for line in view.linhas]
    assert stamps == sorted(stamps) and all(stamp.utcoffset() is not None for stamp in stamps)
    assert stamps[0] == at("14:00:02") and isinstance(stamps[0], datetime)
    assert json.loads(view.model_dump_json())["linhas"][0]["instante"] == "2026-11-23T14:00:02Z"


def test_rv14_each_version_is_a_line_with_its_own_number_and_digest() -> None:
    """Duas edições, três prévias: versões 1, 2 e 3, cada uma com o resumo que o motor deu."""
    session = custom(CALM, CREDIT, net="-5.00", gross="25.00")
    engine, digests = session.engine("T1"), []
    for price in ("0.99", "0.98"):
        assert engine.preview is not None
        digests.append(engine.preview.digest)
        engine.edit(FieldRef(EditableField.LIMIT_PRICE, 0), D(price), at("14:00:02"))
    assert engine.preview is not None
    digests.append(engine.preview.digest)
    view = rv().receipt_view(session, "T1")
    assert [(line.evento, line.versao, line.resumo) for line in view.linhas] == [
        (Event.PREVIEW, number, digest) for number, digest in enumerate(digests, 1)]
    assert len(set(digests)) == 3 and view.eventos == 3
