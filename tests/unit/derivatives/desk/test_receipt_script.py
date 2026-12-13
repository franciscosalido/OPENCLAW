"""Visor de recibo salvo (MESA-05.2): íntegro, adulterado e o limite sem âncora, na página."""
import importlib
import json
from pathlib import Path
from types import ModuleType

import pytest
from loguru import logger

from scripts.derivatives_ticket_replay import main as replay_main
from tests.unit.derivatives.ticket.test_session import FIXTURES


def rs() -> ModuleType:
    """O script sob teste, importado dentro do teste: no vermelho falha o teste, não a coleta."""
    return importlib.import_module("scripts.derivatives_desk_receipt")


def saved(tmp_path: Path, roteiro: Path = FIXTURES / "bova_parcial.roteiro.json") -> Path:
    """Saída de uma rodada do replay de `bova_parcial`: um recibo por boleta e o resumo."""
    out = tmp_path / "rodada"
    assert replay_main(["--replay", str(FIXTURES / "bova_parcial.replay.json"),
                        "--roteiro", str(roteiro), "--out", str(out)]) == 0
    return out


def run(*args: str) -> tuple[int, list[str]]:
    """Código de saída e mensagens registradas pelo visor."""
    said: list[str] = []
    module = rs()
    sink = logger.add(lambda message: said.append(message.record["message"]), level="INFO",
                      filter=module.__name__)
    try:
        return module.main(list(args)), said
    finally:
        logger.remove(sink)


def field(page: str, name: str) -> str:
    """Texto do parágrafo da verificação da cadeia."""
    start = page.index(f'data-campo="{name}"')
    return page[page.index(">", start) + 1:page.index("</p>", start)]


def test_rs1_a_saved_receipt_with_its_summary_is_intact_and_anchored(tmp_path: Path) -> None:
    """Recibo e resumo da mesma rodada: íntegro, igual à âncora, dez eventos na página."""
    out = saved(tmp_path)
    page = tmp_path / "recibo.html"
    code, said = run("--recibo", str(out / "recibo_T1.jsonl"), "--boleta", "T1",
                     "--resumo", str(out / "resumo.json"), "--out", str(page))
    head = json.loads((out / "resumo.json").read_text(encoding="utf-8"))["boletas"]["T1"][
        "recibo_hash"]
    text = page.read_text(encoding="utf-8")
    assert code == 0 and said == [f"Recibo gravado em {page}: INTEGRO"]
    assert field(text, "recibo.integridade") == (
        f"Cadeia íntegra e igual à âncora do resumo: 10 eventos, cabeça {head[:12]}.")
    assert text.count('data-campo="recibo.') == 1 + 10 * 11 and "<script" not in text


def test_rs2_one_changed_byte_is_tampered_and_shows_no_event(tmp_path: Path) -> None:
    """Uma quantidade trocada no arquivo: adulterado, o motivo literal, nenhum evento."""
    out = saved(tmp_path)
    receipt = out / "recibo_T1.jsonl"
    lines = receipt.read_text(encoding="utf-8").splitlines()
    old, new = '\\"quantity\\":200', '\\"quantity\\":300'
    assert lines[4].count(old) == 1
    changed = [*lines[:4], lines[4].replace(old, new), *lines[5:]]
    receipt.write_text("\n".join(changed) + "\n", encoding="utf-8")
    for summary in (("--resumo", str(out / "resumo.json")), ()):
        page = tmp_path / f"adulterado{len(summary)}.html"
        code, said = run("--recibo", str(receipt), "--boleta", "T1", *summary, "--out", str(page))
        text = page.read_text(encoding="utf-8")
        assert code == 0 and said == [f"Recibo gravado em {page}: ADULTERADO"]
        assert field(text, "recibo.integridade").startswith(
            "Recibo adulterado: recibo vazio, adulterado ou incompleto. Nenhum evento é mostrado.")
        assert 'class="integridade alerta"' in text and "<table" not in text


def test_rs3_the_cut_end_is_seen_only_with_the_anchor(tmp_path: Path) -> None:
    """Sem a última linha: com o resumo, adulterado; sem ele, íntegro com o limite escrito."""
    out = saved(tmp_path)
    receipt = out / "recibo_T1.jsonl"
    lines = receipt.read_text(encoding="utf-8").splitlines()
    receipt.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    anchored, loose = tmp_path / "com.html", tmp_path / "sem.html"
    assert run("--recibo", str(receipt), "--boleta", "T1", "--resumo", str(out / "resumo.json"),
               "--out", str(anchored))[0] == 0
    assert run("--recibo", str(receipt), "--boleta", "T1", "--out", str(loose))[0] == 0
    assert field(anchored.read_text(encoding="utf-8"), "recibo.integridade").startswith(
        "Recibo adulterado: ")
    assert field(loose.read_text(encoding="utf-8"), "recibo.integridade").startswith(
        "Cadeia íntegra: 9 eventos conferidos elo a elo, cabeça ")
    assert "Sem âncora externa" in loose.read_text(encoding="utf-8")


@pytest.mark.parametrize("summary", [
    {"boletas": {"T2": {"recibo_hash": "x"}}}, {"boletas": {"T1": {"recibo_hash": 7}}},
    {"boletas": ["T1"]}, [],
])
def test_rs4_a_summary_without_the_ticket_head_is_refused(tmp_path: Path, summary: object) -> None:
    """Resumo que não diz a cabeça da boleta: recusa em palavras, nenhum arquivo gravado."""
    out = saved(tmp_path)
    bad = tmp_path / "resumo.json"
    bad.write_text(json.dumps(summary), encoding="utf-8")
    page = tmp_path / "recibo.html"
    code, said = run("--recibo", str(out / "recibo_T1.jsonl"), "--boleta", "T1",
                     "--resumo", str(bad), "--out", str(page))
    reason = "o resumo não traz a cabeça do recibo da boleta T1"
    assert (code, said) == (2, [f"Recibo não gravado: {reason}"]) and not page.exists()


def test_rs5_refusals_write_nothing_and_never_overwrite(tmp_path: Path) -> None:
    """Fatos externos, arquivo que não é texto, boleta trocada e destino existente: código 2."""
    roteiro = json.loads((FIXTURES / "bova_parcial.roteiro.json").read_text(encoding="utf-8"))
    roteiro["steps"].append({"after_seq": 8, "at": "2026-11-25T14:00:13Z", "do": "external",
                             "account": "sim", "symbol": "BOVAA1500", "fact": "f1",
                             "kind": "exercise", "quantity": -200})
    path = tmp_path / "com_fato.roteiro.json"
    path.write_text(json.dumps(roteiro), encoding="utf-8")
    out = saved(tmp_path, path)
    assert sorted(item.name for item in out.iterdir()) == [
        "fatos_externos.jsonl", "recibo_T1.jsonl", "resumo.json"]
    page = tmp_path / "recibo.html"
    code, said = run("--recibo", str(out / "fatos_externos.jsonl"), "--boleta", "T1",
                     "--out", str(page))
    assert code == 2 and said[0].startswith("Recibo não gravado: campo desconhecido no recibo: ")
    binary = tmp_path / "binario.jsonl"
    binary.write_bytes(b"\xff\xfe\x00")
    assert run("--recibo", str(binary), "--boleta", "T1", "--out", str(page))[0] == 2
    first = sorted(out.glob("recibo_*.jsonl"))[0]
    code, said = run("--recibo", str(first), "--boleta", "T9", "--out", str(page))
    assert (code, said) == (2, ["Recibo não gravado: evento de outra boleta"])
    assert not page.exists()
    page.write_text("meu", encoding="utf-8")
    assert run("--recibo", str(first), "--boleta", first.stem.split("_")[1],
               "--out", str(page))[0] == 2
    assert page.read_text(encoding="utf-8") == "meu"
