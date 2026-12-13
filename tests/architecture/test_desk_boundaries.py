"""Fronteiras da Mesa D0 (MESA-01): só leitura, sem motor, sem rede, sem relógio."""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

from tests.architecture.test_ticket_boundaries import FORBIDDEN, _imports

ROOT = Path(__file__).resolve().parents[2]
DESK = ROOT / "backend/derivatives/desk"
SCRIPT = ROOT / "scripts/derivatives_desk_chain.py"
PREFIX = "backend.derivatives."
VIEW_MAY = {"collections", "datetime", "decimal", "typing", "pydantic"}
SCREEN_MAY = {"collections", "datetime", "decimal", "html", "math",
              PREFIX + "desk.chain_view", PREFIX + "format_pt"}
PAGE_MAY = {"html", PREFIX + "desk.chain_screen", PREFIX + "desk.chain_view",
            PREFIX + "desk.ledger", PREFIX + "format_pt", PREFIX + "ticket.screen",
            PREFIX + "ticket.view"}
LEDGER_MAY = {"html", "typing", PREFIX + "format_pt", PREFIX + "ticket.positions_view",
              PREFIX + "ticket.receipt_view", PREFIX + "ticket.screen", PREFIX + "ticket.state"}
RECEIPT_SCRIPT = ROOT / "scripts/derivatives_desk_receipt.py"
RECEIPT_SCRIPT_MAY = {"argparse", "json", "sys", "pathlib", "loguru", PREFIX + "desk.ledger",
                      PREFIX + "ticket.receipt_view"}
PAGE_SCRIPT = ROOT / "scripts/derivatives_desk_page.py"
CHAIN_ONLY = {"backend.derivatives", PREFIX + "desk", PREFIX + "desk.chain_screen",
              PREFIX + "desk.chain_view", PREFIX + "format_pt"}
READERS = ("chain_view.py", "chain_screen.py")  # nunca carregam nada da boleta
DECIDING = ("HumanDecision", "issue(", ".confirm(", ".cancel(", ".propose(", ".edit(",
            ".pause(", ".resume(", ".arm(", ".disarm(", ".discard(", "Action.")
FORMAT = ROOT / "backend/derivatives/format_pt.py"
SCRIPT_MAY = {"argparse", "asyncio", "sys", "datetime", "pathlib", "loguru",
              PREFIX + "cli", PREFIX + "desk.chain_screen", PREFIX + "desk.chain_view"}
PAGE_SCRIPT_MAY = SCRIPT_MAY | {
    "config", "scripts", PREFIX + "desk.ledger", PREFIX + "desk.page",
    PREFIX + "ticket.positions_view", PREFIX + "ticket.receipt_view", PREFIX + "ticket.replay",
    PREFIX + "ticket.session", PREFIX + "ticket.view"}
SERVER_SCRIPT = ROOT / "scripts/derivatives_desk_server.py"
BOARD_MAY = {"base64", "hashlib", "html", "json", "threading"}
SERVER_MAY = {"collections", "hmac", "http", "re", "typing", "loguru", PREFIX + "desk.board",
              PREFIX + "desk.door"}
DOOR_ONLY = {"backend.derivatives", PREFIX + "desk", PREFIX + "desk.door"}
SERVER_SCRIPT_MAY = {
    "argparse", "collections", "pathlib", "secrets", "sys", "threading", "loguru", "scripts",
    PREFIX + "desk.actions", PREFIX + "desk.board", PREFIX + "desk.chain_view",
    PREFIX + "desk.ledger", PREFIX + "desk.page", PREFIX + "desk.server", PREFIX + "desk.turns",
    PREFIX + "ticket.session", PREFIX + "ticket.view"}
ACTIONS_MAY = {"html", PREFIX + "format_pt", PREFIX + "ticket.screen", PREFIX + "ticket.view"}
TURNS_MAY = {"collections", "queue", "threading"}
TICKET_READERS = {  # só estes leem a boleta, e cada um só o que está aqui
    "actions.py": {PREFIX + "ticket.screen", PREFIX + "ticket.view"},
    "page.py": {PREFIX + "ticket.screen", PREFIX + "ticket.view"},
    "ledger.py": {PREFIX + "ticket.positions_view", PREFIX + "ticket.receipt_view",
                  PREFIX + "ticket.screen", PREFIX + "ticket.state"}}
SERVING = {"backend.derivatives", PREFIX + "desk", PREFIX + "desk.board",
           PREFIX + "desk.door", PREFIX + "desk.server"}


def _modules(path: Path) -> set[str]:
    """Módulos importados: o pacote de terceiros pela raiz, o do projeto pelo nome inteiro."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                 else [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
        found.update(n if n.startswith("backend.") else n.split(".")[0] for n in names)
    return found


def test_desk_package_is_exactly_the_chain_view_and_screen() -> None:
    """Módulo novo na Mesa precisa de regra própria aqui antes de entrar."""
    assert sorted(p.name for p in DESK.glob("*.py")) == [
        "__init__.py", "actions.py", "board.py", "chain_screen.py", "chain_view.py", "door.py",
        "ledger.py", "page.py", "server.py", "turns.py"]
    assert _modules(DESK / "__init__.py") == set()


@pytest.mark.parametrize(("path", "allowed"), [
    (DESK / "chain_view.py", VIEW_MAY), (DESK / "chain_screen.py", SCREEN_MAY),
    (SCRIPT, SCRIPT_MAY), (DESK / "page.py", PAGE_MAY), (PAGE_SCRIPT, PAGE_SCRIPT_MAY),
    (DESK / "board.py", BOARD_MAY), (DESK / "server.py", SERVER_MAY),
    (SERVER_SCRIPT, SERVER_SCRIPT_MAY), (DESK / "actions.py", ACTIONS_MAY),
    (DESK / "turns.py", TURNS_MAY), (DESK / "door.py", set()),
    (DESK / "ledger.py", LEDGER_MAY), (RECEIPT_SCRIPT, RECEIPT_SCRIPT_MAY),
])
def test_desk_imports_are_an_explicit_allowlist(path: Path, allowed: set[str]) -> None:
    """Cada arquivo da Mesa só importa o que a lista dele permite."""
    assert _modules(path) <= allowed, sorted(_modules(path) - allowed)
    for name in _imports(path):
        assert not any(name == item or name.startswith(item + ".") for item in FORBIDDEN), (
            path.name, name)


def test_only_the_page_reads_the_ticket_and_nothing_in_the_desk_decides() -> None:
    """Da boleta, só página, ações e livros importam, só visões e telas; ninguém decide."""
    for path in DESK.glob("*.py"):
        ticket = {name for name in _modules(path) if name.startswith(PREFIX + "ticket")}
        allowed = TICKET_READERS.get(path.name, set())
        assert ticket <= allowed, (path.name, sorted(ticket - allowed))
    for path in (*DESK.glob("*.py"), SCRIPT, PAGE_SCRIPT, SERVER_SCRIPT, RECEIPT_SCRIPT):
        text = path.read_text(encoding="utf-8")
        assert PREFIX + "ticket.gate" not in _modules(path)
        for word in DECIDING:
            assert word not in text, (path.name, word)


def test_ticket_never_imports_the_desk() -> None:
    """A direção é uma só: a Mesa compõe a boleta, nunca o contrário."""
    for path in (ROOT / "backend/derivatives/ticket").glob("*.py"):
        assert not any(name.startswith(PREFIX + "desk") for name in _imports(path)), path.name


def test_desk_has_no_wall_clock_no_print_and_no_writes_outside_the_script() -> None:
    """Sem relógio de parede, sem print; só o script abre arquivo, e só em modo exclusivo."""
    for path in (*DESK.glob("*.py"), SCRIPT, PAGE_SCRIPT, SERVER_SCRIPT, RECEIPT_SCRIPT):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr not in {"now", "today", "utcnow", "time", "monotonic"}, (
                    path.name, node.attr)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"print", "open", "exec", "eval"}, (
                    path.name, node.func.id)
        writes = [node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call)
                  and isinstance(node.func, ast.Attribute) and node.func.attr in {
                      "open", "write_text", "write_bytes", "mkdir", "unlink", "rename"}]
        writers = (SCRIPT, PAGE_SCRIPT, RECEIPT_SCRIPT)
        assert writes == (["open"] if path in writers else []), (
            path.name, writes)
        for opened in (node for node in ast.walk(tree) if isinstance(node, ast.Call)
                       and isinstance(node.func, ast.Attribute) and node.func.attr == "open"):
            assert isinstance(opened.args[0], ast.Constant) and opened.args[0].value == "x"


@pytest.mark.parametrize("path", [SCRIPT, PAGE_SCRIPT])
def test_script_asks_only_for_the_offline_fixture(path: Path) -> None:
    """A única chamada à CLI pede o provedor offline e entrega o relógio-armadilha."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == "run_chain"]
    (call,) = calls
    assert isinstance(call.args[2], ast.Constant) and call.args[2].value == "offline_fixture"
    assert isinstance(call.args[3], ast.Name) and call.args[3].id == "_no_clock"
    assert call.keywords == []
    assert "live" not in path.read_text(encoding="utf-8")


def _loaded(*modules: str) -> set[str]:
    """Módulos do projeto que ficam carregados depois de importar os indicados, a frio."""
    code = (f"import sys, {', '.join(modules)}\n"
            "print('\\n'.join(sorted(m for m in sys.modules if m.startswith('backend.'))))")
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True,
                          text=True, check=True)
    return set(done.stdout.split())


def test_importing_the_chain_modules_loads_nothing_of_the_ticket() -> None:
    """Fronteira transitiva: a cadeia de leitura não carrega boleta, serviço nem MCP."""
    loaded = _loaded(PREFIX + "desk.chain_screen", PREFIX + "desk.chain_view")
    assert loaded == {"backend.derivatives", PREFIX + "desk", PREFIX + "desk.chain_screen",
                      PREFIX + "desk.chain_view", PREFIX + "format_pt"}


def test_the_chain_script_never_loads_the_ticket_engine_or_gate() -> None:
    """O script carrega a CLI e o que ela compõe, mas nada da boleta."""
    sys_path = "import sys; sys.path.insert(0, '.')\n"
    code = (sys_path + "import scripts.derivatives_desk_chain\n"
            "print('\\n'.join(sorted(m for m in sys.modules if m.startswith('backend.'))))")
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True,
                          text=True, check=True)
    loaded = set(done.stdout.split())
    assert PREFIX + "cli" in loaded and PREFIX + "desk.chain_view" in loaded
    assert not {name for name in loaded if name.startswith(PREFIX + "ticket")}


def test_format_module_is_a_leaf_of_the_standard_library() -> None:
    """O formato compartilhado só importa a biblioteca padrão; quem o usa não herda nada."""
    assert _modules(FORMAT) == {"decimal"}
    assert _loaded(PREFIX + "format_pt") == {"backend.derivatives", PREFIX + "format_pt"}


RUN_THE_CHAIN = """
import sys
from backend.derivatives.desk.chain_screen import render_chain
from backend.derivatives.desk.chain_view import chain_view
side = {"exercise_style": "EUROPEAN", "strike": "150.00", "bid": "3.02", "ask": "3.09",
        "last": None, "supported": True, "greeks": {"delta": 0.5},
        "iv": {"bid": {"sigma": 0.21}, "ask": None}, "quality_flags": ["stale"]}
data = {"schema_version": "quimera-derivatives-chain-v1", "status": "DEMO_TEST_DATA",
        "purpose": "test", "provenance": "synthetic", "as_of": "2026-11-05T17:00:00-03:00",
        "underlying": "BOVA11", "expiry": "2026-11-19", "spot": {"price": "150.0"},
        "time_to_expiry": {"business_days": 10},
        "rows": [{**side, "symbol": "BOVAK1500", "kind": "CALL"},
                 {**side, "symbol": "BOVAW1500", "kind": "PUT", "supported": False},
                 {**side, "symbol": "BOVAK1510", "kind": "CALL", "strike": "151.00"}]}
page = render_chain(chain_view(data, around=1))
assert page.count("<tr") == 4 and "cotação antiga" in page and "sem preço teórico" in page
print("\\n".join(sorted(m for m in sys.modules if m.startswith("backend."))))
"""


def test_running_the_chain_loads_nothing_of_the_ticket() -> None:
    """Fronteira por execução: montar e desenhar uma cadeia não carrega nada além da Mesa."""
    done = subprocess.run([sys.executable, "-B", "-c", RUN_THE_CHAIN], cwd=ROOT,
                          capture_output=True, text=True, check=True)
    assert set(done.stdout.split()) == {
        "backend.derivatives", PREFIX + "desk", PREFIX + "desk.chain_screen",
        PREFIX + "desk.chain_view", PREFIX + "format_pt"}


def test_the_page_may_load_the_engine_to_read_and_the_chain_modules_still_may_not() -> None:
    """Quem pode carregar o motor: só a página. A visão e a tela da cadeia seguem nos cinco."""
    assert _loaded(*(PREFIX + "desk." + name[:-3] for name in READERS)) == CHAIN_ONLY
    page = _loaded(PREFIX + "desk.page")
    assert PREFIX + "ticket.view" in page and PREFIX + "ticket.screen" in page
    assert {name for name in page if not name.startswith(PREFIX + "ticket")} == CHAIN_ONLY | {
        PREFIX + "desk.ledger", PREFIX + "desk.page", PREFIX + "pricing",
        PREFIX + "pricing.expiry_payoff"}


def _calls(path: Path, name: str) -> list[ast.Call]:
    """Chamadas a uma função ou método com esse nome."""
    return [node for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, ast.Call) and name == (
                node.func.id if isinstance(node.func, ast.Name) else
                node.func.attr if isinstance(node.func, ast.Attribute) else None)]


def test_serving_loads_nothing_of_the_ticket_the_chain_or_the_page() -> None:
    """O quadro e o servidor só conhecem texto pronto: não carregam boleta, cadeia nem página."""
    assert _loaded(PREFIX + "desk.server") == SERVING
    assert _loaded(PREFIX + "desk.board") == SERVING - {PREFIX + "desk.server",
                                                        PREFIX + "desk.door"}


def test_the_door_is_a_leaf_and_the_server_hands_it_out_without_reading_the_board() -> None:
    """A porta não carrega nada; o servidor a usa num ponto só, e lê o quadro nos dois de sempre."""
    assert _modules(DESK / "door.py") == set() and _loaded(PREFIX + "desk.door") == DOOR_ONLY
    source = (DESK / "server.py").read_text(encoding="utf-8")
    assert source.count("DOOR") == 2 and source.count("import DOOR\n") == 1
    assert source.count("board.document()") == 1 and source.count("board.state()") == 1
    assert source.count("return Reply(403, HTML, door)") == 2
    assert source.count('return Reply(403, HTML, b"")') == 1
    assert source.index('return Reply(403, HTML, b"")') < source.index("door = DOOR")
    for path in DESK.glob("*.py"):
        if path.name not in ("door.py", "server.py"):
            assert "desk.door" not in path.read_text(encoding="utf-8"), path.name
    assert "desk.door" not in SERVER_SCRIPT.read_text(encoding="utf-8")


def test_only_the_server_module_listens_and_only_on_loopback() -> None:
    """Um único ponto abre porta, e o endereço é a constante do laço local."""
    from backend.derivatives.desk import server

    assert server.LOOPBACK == "127.0.0.1" and server.NAMES == ("127.0.0.1", "localhost")
    for path in (*DESK.glob("*.py"), SCRIPT, PAGE_SCRIPT, SERVER_SCRIPT, RECEIPT_SCRIPT):
        listens = {"http", "socket", "socketserver", "asyncio"} & _modules(path)
        assert listens == ({"http"} if path.name == "server.py" else
                           {"asyncio"} if path in (SCRIPT, PAGE_SCRIPT) else set()), path.name
        assert "0.0.0.0" not in path.read_text(encoding="utf-8"), path.name
    (opened,) = _calls(DESK / "server.py", "ThreadingHTTPServer")
    (address,) = opened.args[:1]
    assert isinstance(address, ast.Tuple) and [
        item.id for item in address.elts if isinstance(item, ast.Name)] == ["LOOPBACK", "port"]
    assert _calls(SERVER_SCRIPT, "ThreadingHTTPServer") == []


def test_the_server_reads_the_board_and_only_the_script_publishes() -> None:
    """Quem serve nunca publica; quem publica é o script, a partir do que o terminal mostrou."""
    assert [len(_calls(path, "publish")) for path in sorted(DESK.glob("*.py"))] == [0] * 10
    assert len(_calls(SERVER_SCRIPT, "publish")) == 2
    source = (DESK / "server.py").read_text(encoding="utf-8")
    assert 'if name.startswith("do_"):\n            return self._reply' in source \
        and source.count("def do_") == 0 and source.count("do_GET") == 0
    assert len(_calls(DESK / "server.py", "answer")) == 1


def test_the_queue_knows_only_text_and_the_server_only_a_function() -> None:
    """A fila não carrega nada do projeto; o servidor não conhece a fila nem as ações."""
    assert _loaded(PREFIX + "desk.turns") == {
        "backend.derivatives", PREFIX + "desk", PREFIX + "desk.turns"}
    assert _loaded(PREFIX + "desk.server") == SERVING
    for name in ("actions", "turns", "page"):
        assert PREFIX + "desk." + name not in _modules(DESK / "server.py")
    source = (DESK / "server.py").read_text(encoding="utf-8")
    assert source.count("self.ask(") == 1 and source.count(".ask") == 2
    assert source.count("self.rfile.read(") == 1
    assert source.index("status = barrier(") < source.index("self.rfile.read(") < source.index(
        "self.ask(")
    actions = _loaded(PREFIX + "desk.actions")
    assert PREFIX + "ticket.view" in actions and PREFIX + "ticket.screen" in actions
    assert {name for name in actions if not name.startswith(PREFIX + "ticket")} == {
        "backend.derivatives", PREFIX + "desk", PREFIX + "desk.actions", PREFIX + "format_pt",
        PREFIX + "pricing", PREFIX + "pricing.expiry_payoff"}
    assert PREFIX + "ticket.terminal" not in actions


def test_one_queue_feeds_the_terminal_and_the_page_asks_through_it() -> None:
    """O script cria uma fila só; o terminal lê dela e fala por ela; o servidor pede a ela."""
    assert len(_calls(SERVER_SCRIPT, "Turns")) == 1
    (served,) = _calls(SERVER_SCRIPT, "serve")
    assert [ast.unparse(arg) for arg in served.args] == [
        "board", "args.porta", "secret", "turns.ask"] and served.keywords == []
    (opened,) = _calls(SERVER_SCRIPT, "terminal")
    assert {word.arg: ast.unparse(word.value) for word in opened.keywords} == {
        "lines": "turns.lines", "say": "turns.speak", "watch": "watch"}
    (made,) = _calls(SERVER_SCRIPT, "Turns")
    assert ast.unparse(made.args[-1]) == "board.mark"
    for path in (DESK / "turns.py", DESK / "server.py", DESK / "board.py"):
        assert not {name for name in _modules(path) if name.startswith(PREFIX + "ticket")}
    text = SERVER_SCRIPT.read_text(encoding="utf-8")
    assert text.count("token_urlsafe(32)") == 1 and "logger" not in text.split("secret =")[1][:60]
    assert "secret" not in "".join(
        ast.unparse(call) for call in _calls(SERVER_SCRIPT, "info") + _calls(
            SERVER_SCRIPT, "error"))


def test_the_ledger_draws_only_the_two_reading_views_and_never_the_session() -> None:
    """Os livros da Mesa recebem as visões prontas: não carregam sessão, porta nem servidor."""
    source = (DESK / "ledger.py").read_text(encoding="utf-8")
    for word in ("session", "ReplaySession", "dump_rows", "load_rows", "engine("):
        assert word not in source, word
    loaded = _loaded(PREFIX + "desk.ledger")
    assert not {name for name in loaded if name.startswith(PREFIX + "desk.")} - {
        PREFIX + "desk.ledger"}
    assert PREFIX + "ticket.gate" not in _modules(DESK / "ledger.py")


def test_the_server_script_only_hands_the_session_to_the_readings() -> None:
    """A sessão que o terminal entrega só vai para `readings`; o script não a chama."""
    tree = ast.parse(SERVER_SCRIPT.read_text(encoding="utf-8"))
    used = [node for node in ast.walk(tree)
            if isinstance(node, ast.Name) and node.id == "session"]
    passed = [arg for call in _calls(SERVER_SCRIPT, "readings") for arg in call.args
              if isinstance(arg, ast.Name) and arg.id == "session"]
    assert len(used) == len(passed) == 1
    watch = [node for node in ast.walk(tree)
             if isinstance(node, ast.FunctionDef) and node.name == "watch"]
    assert [arg.arg for arg in watch[0].args.args] == ["view", "session"]


def test_the_receipt_script_only_reads_and_writes_one_new_file() -> None:
    """O visor de recibo lê o recibo e o resumo, grava só em modo exclusivo e não abre porta."""
    tree = ast.parse(RECEIPT_SCRIPT.read_text(encoding="utf-8"))
    reads = sorted(ast.unparse(node.func.value) for node in ast.walk(tree)
                   if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                   and node.func.attr == "read_text")
    assert reads == ["args.recibo", "summary"]
    assert len(_calls(RECEIPT_SCRIPT, "receipt_rows_view")) == 1
    assert len(_calls(RECEIPT_SCRIPT, "render_receipt")) == 1
    assert not {name for name in _modules(RECEIPT_SCRIPT) if name.startswith(PREFIX + "ticket.")}\
        - {PREFIX + "ticket.receipt_view"}
