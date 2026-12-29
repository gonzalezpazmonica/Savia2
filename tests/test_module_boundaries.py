"""Where each part of memory lives, and that the modules do not import each other in a circle."""

import ast
import importlib
import subprocess
import sys
import unittest

from s2.base import ROOT

HOMES = {
    "recall": ("rid", "get", "view", "search", "foreign", "owned", "recall", "experience"),
    "copies": ("backup", "bundle", "raw_copy", "daily_copies", "safety_copies", "restore"),
    "demo": ("probe", "demo"),
    "memory": (
        "instant",
        "references",
        "text_field",
        "normalize",
        "key_for",
        "check",
        "confirm",
        "change",
        "history",
        "label",
        "remember",
        "tag",
        "deliver",
        "flush",
        "learn",
    ),
}
# Callers keep reaching these through the module they used before.
KEPT = {
    "memory": {
        "recall": ("rid", "get", "view", "search", "foreign", "owned", "recall", "experience"),
        "copies": HOMES["copies"] + ("KEEP",),
    },
    "start": {"demo": HOMES["demo"]},
}


def load(name):
    return importlib.import_module("s2." + name)


def imported(path, modules):
    """The modules of s2 that a file needs in order to load: imports inside functions wait."""
    found, pending = set(), [ast.parse(path.read_text(encoding="utf-8"))]
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            found |= {node.module} if node.module else {a.name for a in node.names}
        pending.extend(ast.iter_child_nodes(node))
    return found & modules


class Boundaries(unittest.TestCase):
    def test_each_function_lives_in_its_module(self):
        for module, names in HOMES.items():
            for name in names:
                with self.subTest(f"{module}.{name}"):
                    self.assertEqual(getattr(load(module), name).__module__, "s2." + module)

    def test_former_names_still_work(self):
        for module, sources in KEPT.items():
            for source, names in sources.items():
                for name in names:
                    with self.subTest(f"{module}.{name}"):
                        self.assertIs(getattr(load(module), name), getattr(load(source), name))
        for name in ("KINDS", "OUTBOX", "space"):
            self.assertTrue(hasattr(load("memory"), name), name)

    def test_each_module_loads_on_its_own(self):
        for path in sorted((ROOT / "s2").glob("*.py")):
            with self.subTest(path.stem):
                done = subprocess.run(
                    [sys.executable, "-B", "-c", f"import s2.{path.stem}"],
                    cwd=ROOT,
                    capture_output=True,
                    timeout=120,
                )
                self.assertEqual(done.returncode, 0, done.stderr.decode())

    def test_no_circular_imports(self):
        files = {p.stem: p for p in (ROOT / "s2").glob("*.py") if p.stem != "__init__"}
        self.assertLessEqual(set(HOMES), set(files))
        graph = {name: imported(path, set(files)) for name, path in files.items()}
        while graph:
            leaves = [name for name, needs in graph.items() if not needs & set(graph)]
            self.assertTrue(leaves, f"Circular imports among {sorted(graph)}")
            for name in leaves:
                del graph[name]


if __name__ == "__main__":
    unittest.main()
