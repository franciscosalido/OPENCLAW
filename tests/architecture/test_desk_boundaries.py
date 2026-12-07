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
SCREEN_MAY = {"datetime", "decimal", "html", "math", PREFIX + "desk.chain_view",
              PREFIX + "format_pt"}
FORMAT = ROOT / "backend/derivatives/format_pt.py"
SCRIPT_MAY = {"argparse", "asyncio", "sys", "datetime", "pathlib", "loguru",
              PREFIX + "cli", PREFIX + "desk.chain_screen", PREFIX + "desk.chain_view"}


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
        "__init__.py", "chain_screen.py", "chain_view.py"]
    assert _modules(DESK / "__init__.py") == set()


@pytest.mark.parametrize(("path", "allowed"), [
    (DESK / "chain_view.py", VIEW_MAY), (DESK / "chain_screen.py", SCREEN_MAY),
    (SCRIPT, SCRIPT_MAY),
])
def test_desk_imports_are_an_explicit_allowlist(path: Path, allowed: set[str]) -> None:
    """A visão só conhece o contrato; a tela, a visão e o formato da boleta; o script, a CLI."""
    assert _modules(path) <= allowed, sorted(_modules(path) - allowed)
    for name in _imports(path):
        assert not any(name == item or name.startswith(item + ".") for item in FORBIDDEN), (
            path.name, name)


def test_desk_never_reaches_the_engine_the_gate_or_a_decision() -> None:
    """Nada na Mesa de leitura importa motor, portão, sessão, terminal, venue ou gatilho."""
    acting = {"engine", "gate", "session", "terminal", "venue", "paper_venue", "trigger",
              "sequencing", "replay", "receipt", "guards", "models", "state", "view", "digest"}
    for path in (*DESK.glob("*.py"), SCRIPT):
        for name in _imports(path):
            parts = name.removeprefix(PREFIX + "ticket.").split(".")
            assert not (name.startswith(PREFIX + "ticket.") and parts[0] in acting), (
                path.name, name)
        text = path.read_text(encoding="utf-8")
        for word in ("HumanDecision", "issue(", ".confirm(", ".cancel(", ".propose("):
            assert word not in text, (path.name, word)


def test_ticket_never_imports_the_desk() -> None:
    """A direção é uma só: a Mesa compõe a boleta, nunca o contrário."""
    for path in (ROOT / "backend/derivatives/ticket").glob("*.py"):
        assert not any(name.startswith(PREFIX + "desk") for name in _imports(path)), path.name


def test_desk_has_no_wall_clock_no_print_and_no_writes_outside_the_script() -> None:
    """Sem relógio de parede, sem print; só o script abre arquivo, e só em modo exclusivo."""
    for path in (*DESK.glob("*.py"), SCRIPT):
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
        assert writes == (["open"] if path == SCRIPT else []), (path.name, writes)
    (opened,) = [node for node in ast.walk(ast.parse(SCRIPT.read_text(encoding="utf-8")))
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and node.func.attr == "open"]
    assert isinstance(opened.args[0], ast.Constant) and opened.args[0].value == "x"


def test_script_asks_only_for_the_offline_fixture() -> None:
    """A única chamada à CLI pede o provedor offline e entrega o relógio-armadilha."""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == "run_chain"]
    (call,) = calls
    assert isinstance(call.args[2], ast.Constant) and call.args[2].value == "offline_fixture"
    assert isinstance(call.args[3], ast.Name) and call.args[3].id == "_no_clock"
    assert call.keywords == []
    assert "live" not in SCRIPT.read_text(encoding="utf-8")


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
