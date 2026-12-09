"""Gera a página estática da Mesa: a cadeia sintética e uma boleta num ponto de um replay D0."""
import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.derivatives.cli import run_chain
from backend.derivatives.desk.chain_view import ChainView, ChainViewRefusal, chain_view
from backend.derivatives.desk.page import DeskRefusal, render_desk
from backend.derivatives.ticket.replay import load_replay
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.view import TicketView, ticket_view
from config.ticket_sim_config_model import load_ticket_sim_config
from scripts.derivatives_ticket_replay import _read
from scripts.derivatives_ticket_screen import _play


def _no_clock() -> datetime:
    """A cadeia sintética tem instante próprio; o relógio nunca é consultado."""
    raise RuntimeError("relógio consultado na cadeia sintética")


def views(args: argparse.Namespace) -> tuple[ChainView, TicketView]:
    """A cadeia e a boleta do ponto pedido; recusa com `DeskRefusal` ou `ChainViewRefusal`."""
    session = ReplaySession(load_replay(args.replay), config=load_ticket_sim_config())
    _play(session, _read(args.roteiro), args.passos)
    session.advance_to(args.avanca_ate)
    try:
        session.engine(args.boleta)
    except KeyError as exc:
        raise DeskRefusal("boleta não aberta neste ponto do roteiro") from exc
    ticket = ticket_view(session, args.boleta, datetime.fromisoformat(args.instante))
    leg = ticket.pernas[0]
    response = asyncio.run(run_chain(leg.ativo, leg.vencimento.isoformat(),
                                     "offline_fixture", _no_clock))
    if response.get("ok") is not True:
        raise ChainViewRefusal(f"cadeia sintética indisponível ({response.get('error')})")
    return chain_view(response.get("data"), around=args.strikes), ticket


def point_options(parser: argparse.ArgumentParser) -> None:
    """Opções que escolhem o ponto do replay e o corte da cadeia."""
    for option in ("replay", "roteiro"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--passos", type=int, required=True)
    parser.add_argument("--avanca-ate", type=int, required=True)
    parser.add_argument("--boleta", required=True)
    parser.add_argument("--instante", required=True)
    parser.add_argument("--strikes", type=int, default=None,
                        help="strikes de cada lado do preço do ativo; sem a opção, todos")


def main(argv: list[str] | None = None) -> int:
    """Projeta a boleta no ponto pedido, busca a cadeia dela e grava um único arquivo novo."""
    parser = argparse.ArgumentParser(description=__doc__)
    point_options(parser)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        page = render_desk(*views(args))
    except (ChainViewRefusal, DeskRefusal) as exc:
        logger.error("Mesa não gerada: {}", exc)
        return 2
    try:
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(page)
    except OSError as exc:
        logger.error("Mesa não gerada: {}", exc)
        return 2
    logger.info("Mesa gravada em {}", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
