"""Gera a página estática da Mesa: a cadeia sintética e uma boleta num ponto de um replay D0."""
import sys
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _no_clock() -> datetime:
    """A cadeia sintética tem instante próprio; o relógio nunca é consultado."""
    raise RuntimeError("relógio consultado na cadeia sintética")


def main(argv: list[str] | None = None) -> int:
    """Projeta a boleta no ponto pedido, busca a cadeia dela e grava um único arquivo novo."""
    raise NotImplementedError("MESA-02B: esqueleto do passo vermelho")


if __name__ == "__main__":
    raise SystemExit(main())
