"""Abre o terminal de uma boleta num ponto de um replay D0, com a tela ao lado."""
import argparse
import os
import sys
import tempfile
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path

from loguru import logger
from pydantic import ValidationError

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.derivatives.ticket.gate import Action, HumanDecision, issue
from backend.derivatives.ticket.models import Preview
from backend.derivatives.ticket.replay import load_replay
from backend.derivatives.ticket.screen import render_ticket
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.terminal import Terminal
from backend.derivatives.ticket.view import TicketView
from config.ticket_sim_config_model import load_ticket_sim_config
from scripts.derivatives_ticket_replay import _read
from scripts.derivatives_ticket_screen import _play


def _typed() -> Iterator[str]:
    while True:
        try:
            yield input("boleta> ")
        except EOFError:
            return


def main(argv: list[str] | None = None, *, lines: Iterator[str] | None = None,
         say: Callable[[str], None] | None = None,
         watch: Callable[[TicketView, ReplaySession], None] | None = None) -> int:
    """Reproduz o roteiro até o ponto pedido e passa a obedecer ao que o humano digitar.

    `watch`, se dado, recebe cada visão e a sessão logo depois de a tela ser redesenhada; só lê.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("replay", "roteiro", "tela"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--passos", type=int, required=True)
    parser.add_argument("--avanca-ate", type=int, required=True)
    parser.add_argument("--boleta", required=True)
    parser.add_argument("--instante", required=True)
    args = parser.parse_args(argv)

    def typed(text: str) -> None:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()

    speak = say or typed

    def draw(view: TicketView) -> None:
        handle, staged = tempfile.mkstemp(dir=args.tela.parent, prefix=args.tela.name + ".",
                                          suffix=".novo")
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as page:
            page.write(render_ticket(view))
        os.replace(staged, args.tela)
        if watch is not None:
            watch(view, session)

    try:
        try:
            script = _read(args.roteiro)
            replay = load_replay(args.replay)
            session = ReplaySession(replay, config=load_ticket_sim_config())
            now = datetime.fromisoformat(args.instante)
            _play(session, script, args.passos)
            session.advance_to(args.avanca_ate)
            session.check_time(now)
            try:
                session.engine(args.boleta)
            except KeyError as exc:
                raise ValueError("boleta não aberta neste ponto do roteiro") from exc
            with args.tela.open("x", encoding="utf-8"):
                pass
        except FileExistsError as exc:
            raise ValueError("arquivo da tela já existe; escolha um nome novo") from exc
        except (OSError, OverflowError) as exc:
            raise ValueError(str(exc)) from exc
    except ValueError as exc:
        reason = exc.errors()[0]["type"] if isinstance(exc, ValidationError) else str(exc)
        logger.error("Terminal encerrado: {}", reason)
        return 2
    ttl = timedelta(seconds=script.decision_ttl_s)

    def decide(preview: Preview, at: datetime, n: int) -> HumanDecision:
        """Uma decisão por comando «confirmar», presa à prévia que o humano digitou."""
        return issue(Action.EXECUTE, ticket=args.boleta, nonce=f"terminal-{n}",
                     issued_at=at, expires_at=at + ttl, preview=preview)

    def revoke(order: str, at: datetime, n: int) -> HumanDecision:
        """Uma decisão por comando «cancelar», presa à ordem que o humano digitou."""
        return issue(Action.CANCEL_ORDER, ticket=args.boleta, nonce=f"terminal-{n}",
                     issued_at=at, expires_at=at + ttl, order_id=order)

    terminal = Terminal(session, args.boleta, now, decide=decide, revoke=revoke,
                        seq=args.avanca_ate, tape=replay.events, say=speak, draw=draw)
    terminal.run(lines if lines is not None else _typed())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
