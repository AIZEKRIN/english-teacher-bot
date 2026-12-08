"""Архитектурные ограничения Clean Architecture."""
import ast
from pathlib import Path

DOMAIN_DIR = Path(__file__).resolve().parents[1] / "src" / "domain"


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def test_domain_does_not_import_infrastructure():
    offenders = []
    for path in sorted(DOMAIN_DIR.glob("*.py")):
        for module in _imported_modules(path):
            if module == "src.infrastructure" or module.startswith("src.infrastructure."):
                offenders.append(f"{path.name} -> {module}")
    assert not offenders, f"domain не должен зависеть от infrastructure: {offenders}"
