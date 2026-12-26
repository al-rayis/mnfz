"""Every local module the server imports must ship in each deployment."""
import ast
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def local_imports(start="app.py"):
    seen, queue = set(), [start]
    while queue:
        name = queue.pop()
        if name in seen:
            continue
        seen.add(name)
        for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
            queue += [f"{n}.py" for n in names if (ROOT / f"{n}.py").is_file()]
    return seen


class Packaging(unittest.TestCase):
    def test_modal_docker_and_desktop_ship_every_module(self):
        for target in ("modal_app.py", "Dockerfile", "macos/build.py"):
            text = (ROOT / target).read_text(encoding="utf-8")
            missing = sorted(m for m in local_imports() if m not in text)
            self.assertEqual(missing, [], target)


if __name__ == "__main__":
    unittest.main()
