# BestBattleshipintheWest
## Installing dependencies to access Reinforcement Learning AI
Create a virtual environment:
```bash
python3 -m venv .venv
source .venv/bin/activate
```
Install required packages:
```bash
python -m pip install numpy gymnasium stable-baselines3 sb3-contrib torch
```

## Web UI

A browser version of the game. Needs Python 3.10 or newer and nothing else.

### Run it

From the project folder:

*Note: if you want to compete against the reinforcement learning ai you must run this from the virtual environemnt
```
python ui/server.py
```

Then open http://localhost:8000. Use `--port 8001` if 8000 is taken.

There is one game per server, so every tab shows the same match.

## Google Colab (not tested on Colab yet)

`colab/BattleshipUI.ipynb` holds all the code, so nothing needs to be pushed or cloned. In Colab choose **File > Upload notebook**, pick that file, then **Runtime > Run all**.

After any code change, rebuild it:

```
python colab/build_notebook.py
```

## Playing

- Click your board to place each ship. Click a placed ship to pick it up.
- `R` rotates. Arrow keys move around a board, Enter places or fires.
- **Classic** is 10x10 with five ships. **Study** is 8x8 with four ships of random length 2 to 5, matching the shape of the study dataset (its 18 actual boards are not included).

## Adding a computer player

Give the class `choose_attack()` or `backtrack()`, a `tried_positions` set and `update(row, column, hit, sunk)`, optionally with a fifth argument named `ship` or `board`. Then list it in `STRATEGIES` in `opponents.py`. `CheckerboardAI.py` and `MonteCarlo.py` appear in the menu automatically once those files are in the project folder. Monte Carlo also needs the matching `cpu.py`.

If a player crashes or picks an illegal square, the UI fires a random legal one instead and prints a warning in the server window. Do not use the UI to measure an algorithm's strength.

## Tests

```
python -m unittest discover -s tests
```

