"""Gera a tela HTML estática da cadeia espelhada a partir da captura sintética fixada."""
import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.derivatives.cli import run_chain
from backend.derivatives.desk.chain_screen import render_chain
from backend.derivatives.desk.chain_view import ChainViewRefusal, chain_view


def _no_clock() -> datetime:
    """A cadeia sintética tem instante próprio; o relógio nunca é consultado."""
    raise RuntimeError("relógio consultado na cadeia sintética")


def main(argv: list[str] | None = None) -> int:
    """Monta a cadeia sintética do ativo e do vencimento e grava um único arquivo novo."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ativo", required=True)
    parser.add_argument("--vencimento", required=True)
    parser.add_argument("--strikes", type=int, default=None,
                        help="strikes de cada lado do preço do ativo; sem a opção, todos")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        response = asyncio.run(run_chain(args.ativo, args.vencimento, "offline_fixture",
                                         _no_clock))
        if response.get("ok") is not True:
            raise ValueError(f"cadeia sintética indisponível ({response.get('error')})")
        page = render_chain(chain_view(response.get("data"), around=args.strikes))
        try:
            with args.out.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(page)
        except OSError as exc:
            raise ValueError(str(exc)) from exc
    except (ChainViewRefusal, ValueError) as exc:
        logger.error("Cadeia não gerada: {}", exc)
        return 2
    logger.info("Cadeia gravada em {}", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
