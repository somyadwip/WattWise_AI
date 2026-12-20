import ast
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
ALLOWED_EXTERNAL = {
    "numpy",
    "pandas",
    "matplotlib",
    "pytest",
    "fastapi",
    "pydantic",
    "sqlalchemy",
    "multipart",
    "python-multipart",
    "uvicorn",
}
LOCAL_MODULES = {"api", "src", "model", "tests"}


def test_source_and_requirements_use_only_allowed_dependencies():
    allowed = set(sys.stdlib_module_names) | ALLOWED_EXTERNAL | LOCAL_MODULES
    for source in ROOT.rglob("*.py"):
        if any(part in {".venv", "venv", "__pycache__"} for part in source.parts):
            continue
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported = [node.module.split(".")[0]]
            else:
                continue
            assert set(imported) <= allowed, f"Unsupported imports in {source}: {imported}"

    requirements = ROOT / "requirements.txt"
    packages = {
        line.strip().split("=", 1)[0].split("<", 1)[0].split(">", 1)[0].lower()
        for line in requirements.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert packages <= ALLOWED_EXTERNAL
