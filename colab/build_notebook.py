"""Builds the two Colab notebooks. Each one runs by itself.

- BattleshipUI.ipynb: play the game
- BattleshipExperiments.ipynb: compare the computer players (experiments.py, dataset.py)


Run it again after any code change:  python colab/build_notebook.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Team files are included when present.
GAME_FILES = [
    "game_env.py", "cpu.py", "CheckerboardAI.py", "MonteCarlo.py", "PlacementDensity.py"
]
UI_FILES = [
    "ui/__init__.py",
    "ui/opponents.py",
    "ui/session.py",
    "ui/server.py",
    "ui/static/index.html",
    "ui/static/style.css",
    "ui/static/app.js",
]

RUN = """import sys

# Safe to run again: stop the old server and reload the files just written.
if "server" in globals():
    server.shutdown()
    server.server_close()
for name in list(sys.modules):
    if name.split(".")[0] in ("ui", "game_env", "cpu", "CheckerboardAI", "MonteCarlo", "PlacementDensity"):
        del sys.modules[name]

from ui.server import start_in_background
server = start_in_background(8000)

from google.colab import output
output.serve_kernel_port_as_iframe(8000, height=1100)
"""


def cell(kind, text):
    data = {"cell_type": kind, "metadata": {}, "source": text.splitlines(True)}
    if kind == "code":
        data.update(execution_count=None, outputs=[])
    return data


def file_cell(path):
    source = (ROOT / path).read_text(encoding="utf-8")
    return cell("code", f"%%writefile {path}\n{source}")


def ui_cells():
    return [
        cell("markdown", "## Best Battleship in the West: web interface\n\n"
             "Choose **Runtime > Run all**. The game appears under the last cell."),
        cell("code", "!mkdir -p ui/static"),
        cell("markdown", "### Game rules and computer players"),
        *[file_cell(name) for name in GAME_FILES if (ROOT / name).exists()],
        cell("markdown", "### Interface"),
        *[file_cell(name) for name in UI_FILES],
        cell("markdown", "### Play"),
        cell("code", RUN),
    ]


def script_cells(name):
    """A script in colab/, split into cells at its `# %%` markers."""
    cells = []
    script = (ROOT / "colab" / name).read_text(encoding="utf-8")
    for block in script.split("# %%")[1:]:
        header, _, body = block.partition("\n")
        body = body.strip("\n")
        if "[markdown]" in header:
            lines = [line[2:] for line in body.splitlines() if line.startswith("#")]
            cells.append(cell("markdown", "\n".join(lines)))
        else:
            cells.append(cell("code", body))
    return cells


def experiment_cells():
    """Team files, then experiments.py with dataset.py before its last cell."""
    cells = [
        cell("markdown", "## Best Battleship in the West: experiments\n\n"
             "Choose **Runtime > Run all**. It takes a few minutes."),
        cell("markdown", "### Game rules and computer players"),
        *[file_cell(name) for name in GAME_FILES if (ROOT / name).exists()],
    ]
    experiments = script_cells("experiments.py")
    # The last experiments cell zips the results, so it stays at the end.
    return cells + experiments[:-1] + script_cells("dataset.py") + experiments[-1:]


def write(name, cells):
    notebook = {
        "nbformat": 4,
        "nbformat_minor": 0,
        "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"}},
        "cells": cells,
    }
    (ROOT / "colab" / name).write_text(json.dumps(notebook, indent=1), encoding="utf-8")
    print(f"Wrote colab/{name} with {len(cells)} cells")


def build():
    write("BattleshipUI.ipynb", ui_cells())
    write("BattleshipExperiments.ipynb", experiment_cells())


if __name__ == "__main__":
    build()
