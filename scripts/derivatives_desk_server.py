"""Abre a Mesa D0 no navegador: a página pede linhas e o terminal, numa fila só, decide."""
import argparse
import secrets
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

from loguru import logger

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.derivatives.desk.actions import ACTIONS_STYLE, actions, drafting
from backend.derivatives.desk.board import FROZEN, Board, shell
from backend.derivatives.desk.chain_view import ChainViewRefusal
from backend.derivatives.desk.ledger import LEDGER_STYLE
from backend.derivatives.desk.page import (
    DESK_STYLE, OFFER_STYLE, DeskRefusal, desk_body, desk_title,
)
from backend.derivatives.desk.server import LOOPBACK, serve
from backend.derivatives.desk.turns import Turns
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.view import TicketView
from scripts.derivatives_desk_page import point_options, readings, views
from scripts.derivatives_ticket_terminal import _typed
from scripts.derivatives_ticket_terminal import main as terminal

def main(argv: list[str] | None = None, *, lines: Iterator[str] | None = None,
         say: Callable[[str], None] | None = None, boot: str | None = None) -> int:
    """Publica a Mesa do ponto pedido em `127.0.0.1` e entrega o teclado ao terminal.

    Teclado e página põem linhas na mesma fila; um só executor, o terminal, as atende.
    `boot` identifica esta partida nas marcas do estado; sem ele, é sorteado.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    point_options(parser)
    parser.add_argument("--tela", type=Path, required=True)
    parser.add_argument("--porta", type=int, required=True)
    args = parser.parse_args(argv)

    def out(text: str) -> None:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()

    try:
        chain, first, books = views(args)
        secret = secrets.token_urlsafe(32)
        style = DESK_STYLE + OFFER_STYLE + ACTIONS_STYLE + LEDGER_STYLE
        board = Board(*shell(desk_title(chain), first.aviso, style, secret),
                      boot or secrets.token_hex(4))
        board.publish(desk_body(chain, first, FROZEN, actions(first), drafting(first),
                                ledger=books))
    except (ChainViewRefusal, DeskRefusal) as exc:
        logger.error("Mesa não aberta: {}", exc)
        return 2
    try:
        turns = Turns(lines if lines is not None else _typed(), say or out, board.mark)
        server = serve(board, args.porta, secret, turns.ask)
    except (OSError, OverflowError) as exc:
        logger.error("Mesa não aberta: {}", exc)
        return 2

    def watch(view: TicketView, session: ReplaySession) -> None:
        board.publish(desk_body(chain, view, FROZEN, actions(view), drafting(view),
                                ledger=readings(session, view)))

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    logger.info("Mesa em http://{}:{}/ enquanto este terminal estiver aberto",
                LOOPBACK, server.server_port)
    try:
        code = terminal(
            ["--replay", str(args.replay), "--roteiro", str(args.roteiro),
             "--passos", str(args.passos), "--avanca-ate", str(args.avanca_ate),
             "--boleta", args.boleta, "--instante", args.instante, "--tela", str(args.tela)],
            lines=turns.lines, say=turns.speak, watch=watch)
    except DeskRefusal as exc:
        logger.error("Mesa encerrada: {}", exc)
        code = 2
    finally:
        turns.close()
        server.shutdown()
        thread.join()
        server.server_close()
        logger.info("Mesa encerrada: a página deixa de receber resposta")
    if turns.broken:
        raise turns.broken[0]
    return code


if __name__ == "__main__":
    raise SystemExit(main())
