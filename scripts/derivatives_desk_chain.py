"""Gera a tela HTML estática da cadeia espelhada a partir da captura sintética fixada."""
import sys
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _no_clock() -> datetime:
    """A cadeia sintética tem instante próprio; o relógio nunca é consultado."""
    raise RuntimeError("relógio consultado na cadeia sintética")


def main(argv: list[str] | None = None) -> int:
    """Monta a cadeia sintética do ativo e do vencimento e grava um único arquivo novo."""
    raise NotImplementedError("MESA-01: esqueleto do passo vermelho")


if __name__ == "__main__":
    raise SystemExit(main())
