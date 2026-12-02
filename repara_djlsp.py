r"""Fixes Ctrl+click in Django templates on Windows (django-template-lsp, the VS Code extension's server).

Run it once, with the project's .venv active:   python repara_djlsp.py
Run it again after upgrading django-template-lsp: an upgrade brings back the original file.

The server (version 1.3.1, and the newest code on GitHub) writes file addresses as "file://" + path.
On Linux and macOS that gives file:///home/..., a valid address. On Windows it gives file://d:\..., and
VS Code reads "d:" as the name of a network computer ("UNC host 'd:' access is not allowed").
pathlib's as_uri() writes file:///d:/... instead, which is correct everywhere.

It also counts lines from 1 where VS Code counts from 0, so every jump landed one line below the
definition; the line numbers are lowered by one.
"""
import importlib.util
import sys
from pathlib import Path

MARCAJ = "# patched by repara_djlsp.py"

INLOCUIRI = [
    # (what the original says, what it becomes)
    ("import time\n", f"import time\nfrom pathlib import Path  {MARCAJ}\n"),
    # templates, views ({% url %}), tags and filters
    ('uri=f"file://{root_path}/{path}",', "uri=Path(root_path, path).as_uri(),"),
    (
        "start=Position(line=int(line), character=0),\n                end=Position(line=int(line), character=0),",
        "start=Position(line=max(int(line) - 1, 0), character=0),\n"
        "                end=Position(line=max(int(line) - 1, 0), character=0),",
    ),
    # variables: fields, properties, classes
    ('uri=f"file://{goto.module_path}",', "uri=Path(goto.module_path).as_uri(),"),
    (
        "start=Position(line=goto.line, character=goto.column),\n"
        "                    end=Position(line=goto.line, character=goto.column),",
        "start=Position(line=goto.line - 1, character=goto.column),\n"
        "                    end=Position(line=goto.line - 1, character=goto.column),",
    ),
]

spec = importlib.util.find_spec("djlsp")
if spec is None:
    sys.exit("django-template-lsp isn't installed in this Python. Activate the .venv, then: pip install django-template-lsp")

fisier = Path(spec.origin).parent / "parser.py"
text = fisier.read_text(encoding="utf-8")

if MARCAJ in text:
    sys.exit(f"Already fixed: {fisier}")

lipsa = [vechi for vechi, _ in INLOCUIRI if text.count(vechi) != 1]
if lipsa:
    sys.exit(
        "This version of django-template-lsp is different from the one this script knows (1.3.1), "
        f"so nothing was changed. Lines not found:\n{lipsa}"
    )

for vechi, nou in INLOCUIRI:
    text = text.replace(vechi, nou)
fisier.write_text(text, encoding="utf-8")
print(f"Fixed {fisier}\nReload VS Code (Ctrl+Shift+P, then Reload Window).")
