"""Gymnasium environment for training a Battleship targeting agent."""

import numpy as np
import gymnasium as gym
from gymnasium import spaces

from game_env import (
    BOARD_SIZE,
    EMPTY_SYMBOL,
    HIT_SYMBOL,
    MISS_SYMBOL,
    SHIPS,
    all_ships_sunk,
    attack,
    create_board,
    get_ship_name,
    is_valid_placement,
    place_ship,
)


class BattleshipEnv(gym.Env):
    """One episode is one attempt to sink a randomly placed fleet."""

    metadata = {"render_modes": []}

    def __init__(self):
        super().__init__()
        self.action_space = spaces.Discrete(BOARD_SIZE * BOARD_SIZE)
        self.observation_space = spaces.Box(
            low=0.0,
            high=1.0,
            shape=(BOARD_SIZE, BOARD_SIZE, 4),
            dtype=np.float32,
        )
        self.enemy_board = None
        self.attacks = None
        self.sunk_cells = set()

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.enemy_board = create_board()
        self._place_random_ships()
        self.attacks = create_board()
        self.sunk_cells = set()
        return self._observation(), {}

    def step(self, action):
        row, column = divmod(int(action), BOARD_SIZE)

        if self.attacks[row][column] != EMPTY_SYMBOL:
            return self._observation(), -2.0, False, False, {"invalid": True}

        result = attack(self.enemy_board, self.attacks, row, column)
        reward = 1.0 if result["hit"] else -0.25

        if result["sunk"]:
            reward += 3.0
            self._remember_sunk_ship(result["ship"])

        terminated = all_ships_sunk(self.enemy_board, self.attacks)
        if terminated:
            reward += 20.0

        info = {
            "hit": result["hit"],
            "sunk": result["sunk"],
            "ship": result["ship"],
        }
        return self._observation(), reward, terminated, False, info

    def action_masks(self):
        """Legal-action mask for sb3-contrib's MaskablePPO."""
        return np.array(
            [
                self.attacks[row][column] == EMPTY_SYMBOL
                for row in range(BOARD_SIZE)
                for column in range(BOARD_SIZE)
            ],
            dtype=bool,
        )

    def _place_random_ships(self):
        """Use Gymnasium's seeded generator instead of global random state."""
        for ship_name, (symbol, size) in SHIPS.items():
            while True:
                row = int(self.np_random.integers(0, BOARD_SIZE))
                column = int(self.np_random.integers(0, BOARD_SIZE))
                orientation = "H" if self.np_random.integers(0, 2) == 0 else "V"

                if is_valid_placement(
                    self.enemy_board, row, column, size, orientation
                ):
                    place_ship(
                        self.enemy_board,
                        row,
                        column,
                        symbol,
                        size,
                        orientation,
                    )
                    break

    def _remember_sunk_ship(self, ship_name):
        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                symbol = self.enemy_board[row][column]
                if symbol != EMPTY_SYMBOL and get_ship_name(symbol) == ship_name:
                    self.sunk_cells.add((row, column))

    def _observation(self):
        observation = np.zeros(
            (BOARD_SIZE, BOARD_SIZE, 4), dtype=np.float32
        )

        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                if (row, column) in self.sunk_cells:
                    channel = 3
                elif self.attacks[row][column] == MISS_SYMBOL:
                    channel = 1
                elif self.attacks[row][column] == HIT_SYMBOL:
                    channel = 2
                else:
                    channel = 0

                observation[row, column, channel] = 1.0

        return observation
