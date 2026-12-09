"""Abre a Mesa D0 no navegador: o terminal decide, a página local só lê e se atualiza."""
import argparse
import secrets
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

from loguru import logger

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.derivatives.desk.board import Board, shell
from backend.derivatives.desk.chain_view import ChainViewRefusal
from backend.derivatives.desk.page import DESK_STYLE, DeskRefusal, desk_body, desk_title
from backend.derivatives.desk.server import LOOPBACK, serve
from backend.derivatives.ticket.view import TicketView
from scripts.derivatives_desk_page import point_options, views
from scripts.derivatives_ticket_terminal import main as terminal


def main(argv: list[str] | None = None, *, lines: Iterator[str] | None = None,
         say: Callable[[str], None] | None = None, boot: str | None = None) -> int:
    """Publica a Mesa do ponto pedido em `127.0.0.1` e entrega o teclado ao terminal.

    `boot` identifica esta partida nas marcas do estado; sem ele, é sorteado.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    point_options(parser)
    parser.add_argument("--tela", type=Path, required=True)
    parser.add_argument("--porta", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        chain, first = views(args)
        board = Board(*shell(desk_title(chain), first.aviso, DESK_STYLE),
                      boot or secrets.token_hex(4))
        board.publish(desk_body(chain, first))
    except (ChainViewRefusal, DeskRefusal) as exc:
        logger.error("Mesa não aberta: {}", exc)
        return 2
    try:
        server = serve(board, args.porta)
    except (OSError, OverflowError) as exc:
        logger.error("Mesa não aberta: {}", exc)
        return 2

    def watch(view: TicketView) -> None:
        board.publish(desk_body(chain, view))

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    logger.info("Mesa em http://{}:{}/ enquanto este terminal estiver aberto",
                LOOPBACK, server.server_port)
    try:
        return terminal(
            ["--replay", str(args.replay), "--roteiro", str(args.roteiro),
             "--passos", str(args.passos), "--avanca-ate", str(args.avanca_ate),
             "--boleta", args.boleta, "--instante", args.instante, "--tela", str(args.tela)],
            lines=lines, say=say, watch=watch)
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
        logger.info("Mesa encerrada: a página deixa de receber resposta")


if __name__ == "__main__":
    raise SystemExit(main())
