"""Script que grava a tela da cadeia espelhada (MESA-01)."""
from pathlib import Path

import pytest
from loguru import logger

from pydantic import ValidationError

from backend.derivatives.desk.chain_screen import render_chain
from backend.derivatives.desk.chain_view import ChainView, chain_view
from scripts import derivatives_desk_chain as script
from tests.unit.derivatives.desk.test_chain_view import DATA


def run(*args: str) -> tuple[int, list[str]]:
    """Código de saída e mensagens de erro ou sucesso registradas pelo script."""
    said: list[str] = []
    sink = logger.add(lambda message: said.append(message.record["message"]), level="INFO",
                      filter=script.__name__)
    try:
        return script.main(list(args)), said
    finally:
        logger.remove(sink)


def test_sc1_writes_exactly_the_page_of_the_view(tmp_path: Path) -> None:
    """O arquivo é a página da visão da cadeia sintética, com o corte pedido."""
    out, cut = tmp_path / "cadeia.html", tmp_path / "corte.html"
    assert run("--ativo", "BOVA11", "--vencimento", "2026-11-19", "--out", str(out)) == (
        0, [f"Cadeia gravada em {out}"])
    assert out.read_text(encoding="utf-8") == render_chain(chain_view(DATA))
    assert run("--ativo", "bova11", "--vencimento", "2026-11-19", "--strikes", "5",
               "--out", str(cut))[0] == 0
    assert cut.read_bytes() == render_chain(chain_view(DATA, around=5)).encode("utf-8")
    assert b"\r" not in cut.read_bytes()
    assert sorted(path.name for path in tmp_path.iterdir()) == ["cadeia.html", "corte.html"]


def test_sc2_never_overwrites_a_file(tmp_path: Path) -> None:
    """Arquivo existente não é tocado; pasta inexistente não é criada."""
    out = tmp_path / "cadeia.html"
    out.write_text("minha", encoding="utf-8")
    code, said = run("--ativo", "BOVA11", "--vencimento", "2026-11-19", "--out", str(out))
    assert code == 2 and said[0].startswith("Cadeia não gerada: ") and len(said) == 1
    assert out.read_text(encoding="utf-8") == "minha"
    code, _ = run("--ativo", "BOVA11", "--vencimento", "2026-11-19",
                  "--out", str(tmp_path / "nova" / "cadeia.html"))
    assert code == 2 and not (tmp_path / "nova").exists()


@pytest.mark.parametrize(("args", "reason"), [
    (("--ativo", "PETR4", "--vencimento", "2026-11-19"),
     "cadeia sintética indisponível (DEMO_SYMBOL_NOT_IN_FIXTURE)"),
    (("--ativo", "BOVA11", "--vencimento", "2026-12-19"), "cadeia sem séries"),
    (("--ativo", "BOVA11", "--vencimento", "ontem"),
     "cadeia sintética indisponível (INVALID_ARGUMENTS)"),
    (("--ativo", "", "--vencimento", "2026-11-19"),
     "cadeia sintética indisponível (INVALID_ARGUMENTS)"),
    (("--ativo", "BOVA11", "--vencimento", "2026-11-19", "--strikes", "-1"),
     "número de strikes inválido"),
])
def test_sc3_refusals_say_why_and_write_nothing(
    tmp_path: Path, args: tuple[str, ...], reason: str,
) -> None:
    """Ativo fora da captura, vencimento vazio, argumento inválido: código 2, nada gravado."""
    out = tmp_path / "cadeia.html"
    assert run(*args, "--out", str(out)) == (2, [f"Cadeia não gerada: {reason}"])
    assert list(tmp_path.iterdir()) == []


def test_sc4_the_clock_is_never_read() -> None:
    """O relógio entregue à cadeia sintética é uma armadilha, e ela nunca dispara."""
    with pytest.raises(RuntimeError, match="relógio consultado"):
        script._no_clock()


def test_sc5_a_defect_is_not_dressed_as_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Erro que não é recusa nem falha de arquivo sobe com rastro; nada é gravado."""
    args = ("--ativo", "BOVA11", "--vencimento", "2026-11-19", "--out",
            str(tmp_path / "cadeia.html"))

    def broken(*_: object, **__: object) -> ChainView:
        return ChainView.model_validate({})

    monkeypatch.setattr(script, "chain_view", broken)
    with pytest.raises(ValidationError):
        run(*args)
    monkeypatch.undo()

    def crash(_: ChainView) -> str:
        raise RuntimeError("defeito de tela")

    monkeypatch.setattr(script, "render_chain", crash)
    with pytest.raises(RuntimeError, match="defeito de tela"):
        run(*args)
    monkeypatch.undo()
    monkeypatch.setattr(script, "render_chain", lambda _: (_ for _ in ()).throw(ValueError("x")))
    with pytest.raises(ValueError, match="x"):
        run(*args)
    monkeypatch.undo()

    def disk(_: ChainView) -> str:
        raise OSError("disco de tela")

    monkeypatch.setattr(script, "render_chain", disk)
    with pytest.raises(OSError, match="disco de tela"):
        run(*args)
    assert list(tmp_path.iterdir()) == []
