"""The computer players the UI can pick from.

To add one, give it choose_attack() or backtrack(), a tried_positions set and
update(row, column, hit, sunk), then list it in STRATEGIES. update may also
take a fifth argument named `ship` (name of the sunk ship) or `board`.
"""

import inspect
import random
import traceback

import game_env
from cpu import CPU
from game_env import BOARD_SIZE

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


class Opponent:
    """Wraps a strategy so a bad move or a crash can never stop a game."""

    def __init__(self, strategy_id, size, rng=random, fleet=None):
        if strategy_id not in STRATEGIES:
            raise ValueError("Unknown opponent.")
        self.size = size
        self.rng = rng
        self.fired = set()
        self.strategy = STRATEGIES[strategy_id][1]()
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
