"""Quadro da Mesa D0: o último miolo publicado e o documento que se atualiza sozinho."""

STATE_FORMAT = 1
POLL_MS, DEAD_S = 0, 0
ALIVE = STOPPED = NEVER = SCRIPT = CSP = STYLE = ""


def shell(title: str, notice: str, style: str) -> tuple[str, str]:
    """Começo e fim do documento vivo; o miolo publicado entra entre os dois."""
    return "", ""


class Board:
    """Guarda o último miolo publicado; quem serve só lê daqui, nunca da sessão."""

    def __init__(self, head: str, tail: str, boot: str) -> None:
        self._parts = head, tail, boot

    def publish(self, body: str) -> None:
        """Troca o miolo; a marca só muda quando o miolo muda."""

    def document(self) -> bytes:
        """O documento inteiro, com o miolo corrente."""
        return b""

    def state(self) -> bytes:
        """O estado que a página busca: formato, marca e miolo."""
        return b"{}"
