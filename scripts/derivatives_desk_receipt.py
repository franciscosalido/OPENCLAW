"""Grava a página estática de um recibo salvo: confere a cadeia e, com o resumo, a âncora."""
import argparse
import json
import sys
from pathlib import Path

from loguru import logger

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.derivatives.desk.ledger import render_receipt
from backend.derivatives.ticket.receipt_view import receipt_rows_view


def anchor(summary: Path, ticket: str) -> str:
    """A cabeça que o resumo da mesma rodada registrou para a boleta; recusa se não houver."""
    head: object = json.loads(summary.read_text(encoding="utf-8"))
    for key in ("boletas", ticket, "recibo_hash"):
        head = head.get(key) if isinstance(head, dict) else None
    if not isinstance(head, str):
        raise ValueError(f"o resumo não traz a cabeça do recibo da boleta {ticket}")
    return head


def main(argv: list[str] | None = None) -> int:
    """Lê o recibo e, se dado, o resumo; grava um único arquivo novo, íntegro ou adulterado.

    Recibo que a visão não sabe ler (outro formato, fatos externos) é recusado: nada é gravado.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recibo", type=Path, required=True)
    parser.add_argument("--boleta", required=True)
    parser.add_argument("--resumo", type=Path, default=None,
                        help="resumo.json da mesma rodada; sem ele, não há âncora")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        expected = None if args.resumo is None else anchor(args.resumo, args.boleta)
        lines = args.recibo.read_text(encoding="utf-8").splitlines()
        view = receipt_rows_view(args.boleta, lines, expected_head=expected)
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(render_receipt(view))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        logger.error("Recibo não gravado: {}", exc)
        return 2
    logger.info("Recibo gravado em {}: {}", args.out, view.integridade.value)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
