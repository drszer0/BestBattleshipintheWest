"""The computer players the UI can pick from.

To add one, give it choose_attack() or backtrack(), a tried_positions set and
update(row, column, hit, sunk), then list it in STRATEGIES. update may also
take a fifth argument named `ship` (name of the sunk ship) or `board`.
"""

import inspect
import random
import traceback
from pathlib import Path

import game_env
from cpu import CPU
from game_env import BOARD_SIZE

try:
    from sb3_contrib import MaskablePPO
    from rl_env import BattleshipEnv
except ImportError:
    MaskablePPO = None
    BattleshipEnv = None

# These appear in the menu once their files are in the project folder.
try:
    from CheckerboardAI import CheckerboardAI
except ImportError:
    CheckerboardAI = None

try:
    from MonteCarlo import MonteCarloCPU
except ImportError:
    MonteCarloCPU = None

try:
    from PlacementDensity import PlacementDensityCPU
except ImportError:
    PlacementDensityCPU = None


class RandomShooter:
    def __init__(self, rng=random):
        self.rng = rng
        self.size = BOARD_SIZE
        self.tried_positions = set()

    def choose_attack(self):
        available = [
            (row, column)
            for row in range(self.size)
            for column in range(self.size)
            if (row, column) not in self.tried_positions
        ]
        if not available:
            return None
        choice = self.rng.choice(available)
        self.tried_positions.add(choice)
        return choice

    def update(self, row, column, hit, sunk):
        pass


class RLShooter:
    """Use the trained PPO model as a web-game opponent."""

    _model = None

    def __init__(self, size=BOARD_SIZE, fleet=None):
        if MaskablePPO is None or BattleshipEnv is None:
            raise RuntimeError("Install the RL dependencies first.")

        model_path = Path(__file__).resolve().parent.parent / "battleship_ppo"
        if RLShooter._model is None:
            RLShooter._model = MaskablePPO.load(str(model_path))
        self.model = RLShooter._model
        self.size = size
        self.tried_positions = set()
        self.attacks = game_env.create_board()
        self.sunk_cells = set()
        self.observer = BattleshipEnv()
        self.ship_lengths = {
            ship["name"]: ship["length"] for ship in (fleet or [])
        }

        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                if row >= size or column >= size:
                    self.tried_positions.add((row, column))
                    self.attacks[row][column] = game_env.MISS_SYMBOL

    def choose_attack(self):
        self.observer.attacks = self.attacks
        self.observer.sunk_cells = self.sunk_cells
        observation = self.observer._observation()
        action, _ = self.model.predict(
            observation,
            action_masks=self.observer.action_masks(),
            deterministic=True,
        )
        row, column = divmod(int(action), BOARD_SIZE)
        self.tried_positions.add((row, column))
        return row, column

    def update(self, row, column, hit, sunk, ship=None):
        self.attacks[row][column] = (
            game_env.HIT_SYMBOL if hit else game_env.MISS_SYMBOL
        )
        if sunk and ship:
            length = self.ship_lengths.get(ship)
            if length:
                self._mark_sunk_component(row, column, length)

    def _mark_sunk_component(self, row, column, length):
        hits = {
            (r, c)
            for r in range(self.size)
            for c in range(self.size)
            if self.attacks[r][c] == game_env.HIT_SYMBOL
        }
        component = set()
        pending = [(row, column)]
        while pending:
            cell = pending.pop()
            if cell in component or cell not in hits:
                continue
            component.add(cell)
            r, c = cell
            pending.extend(((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)))

        if len(component) == length:
            self.sunk_cells.update(component)


# id -> (label shown in the menu, class)
STRATEGIES = {
    "hunt": ("Deputy: hunt and target", CPU),
    "random": ("Greenhorn: random shots", RandomShooter),
}
if CheckerboardAI is not None:
    STRATEGIES["checkerboard"] = ("Sheriff: checkerboard", CheckerboardAI)
if MonteCarloCPU is not None:
    STRATEGIES["montecarlo"] = ("Marshal: Monte Carlo", MonteCarloCPU)
if PlacementDensityCPU is not None:
    STRATEGIES["placement_density"] = ("Placement Density", PlacementDensityCPU)
if MaskablePPO is not None and BattleshipEnv is not None:
    STRATEGIES["rl"] = ("RL agent: PPO", RLShooter)


class Opponent:
    """Wraps a strategy so a bad move or a crash can never stop a game."""

    def __init__(self, strategy_id, size, rng=random, fleet=None):
        if strategy_id not in STRATEGIES:
            raise ValueError("Unknown opponent.")
        self.size = size
        self.rng = rng
        self.fired = set()
        strategy_class = STRATEGIES[strategy_id][1]
        if strategy_id == "rl":
            self.strategy = strategy_class(size=size, fleet=fleet)
        else:
            self.strategy = strategy_class()
        # The strategies assume a 10x10 board. On a smaller one, mark the
        # cells outside it as already tried so they are never chosen.
        self.strategy.tried_positions.update(
            (row, column)
            for row in range(BOARD_SIZE)
            for column in range(BOARD_SIZE)
            if row >= size or column >= size
        )
        # Strategies that track the ships still afloat need this game's fleet.
        if fleet and hasattr(self.strategy, "remaining_ships"):
            self.strategy.remaining_ships = {
                ship["name"]: ship["length"] for ship in fleet
            }

    def choose_attack(self):
        try:
            # Some strategies make their move through backtrack().
            move = getattr(self.strategy, "backtrack", None)
            choice = (move or self.strategy.choose_attack)()
        except Exception:
            traceback.print_exc()
            choice = None
        if choice is None or not self._is_open(*choice):
            print(f"Opponent chose an illegal shot {choice}; firing randomly.")
            choice = self.rng.choice([
                (row, column)
                for row in range(self.size)
                for column in range(self.size)
                if self._is_open(row, column)
            ])
            self.strategy.tried_positions.add(choice)
        self.fired.add(choice)
        return choice

    def update(self, row, column, hit, sunk_ship):
        """sunk_ship is the fleet entry this shot sank, or None."""
        sunk = sunk_ship is not None
        extra = {}
        parameters = inspect.signature(self.strategy.update).parameters
        if "ship" in parameters:
            extra["ship"] = sunk_ship["name"] if sunk else None
        elif "board" in parameters:
            extra["board"] = _clue_board(row, column, sunk_ship)
        try:
            self.strategy.update(row, column, hit, sunk, **extra)
        except Exception:
            traceback.print_exc()

    def _is_open(self, row, column):
        return (
            0 <= row < self.size
            and 0 <= column < self.size
            and (row, column) not in self.fired
        )


def _clue_board(row, column, sunk_ship):
    """A board that reveals only the length of the ship just sunk.

    The strategy never sees the player's real board.
    """
    board = game_env.create_board()
    if sunk_ship is not None:
        board[row][column] = next(
            symbol
            for symbol, length in game_env.SHIPS.values()
            if length == sunk_ship["length"]
        )
    return board
