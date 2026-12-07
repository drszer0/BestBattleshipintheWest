"""One game of Battleship, as the web page sees it.

The rules come from game_env. Boards are always game_env's 10x10 grid; the
smaller study board uses only the top-left corner of it.
"""

import random

import game_env
from ui.opponents import STRATEGIES, Opponent

STUDY_SHIPS = [("Red", "R"), ("Purple", "P"), ("Green", "G"), ("Orange", "O")]

MODES = {"classic": 10, "study": 8}


def make_fleet(mode, rng):
    if mode == "classic":
        return [
            {"id": symbol, "name": name, "length": length}
            for name, (symbol, length) in game_env.SHIPS.items()
        ]
    # The study dataset uses four ships whose lengths vary from 2 to 5.
    return [
        {"id": symbol, "name": name, "length": rng.randint(2, 5)}
        for name, symbol in STUDY_SHIPS
    ]


class GameSession:
    def __init__(self, mode="classic", strategy="hunt", rng=None):
        if mode not in MODES:
            raise ValueError("Unknown game mode.")
        self.rng = rng or random.Random()
        self.mode = mode
        self.size = MODES[mode]
        self.strategy = strategy
        self.fleet = make_fleet(mode, self.rng)
        self.opponent = Opponent(strategy, self.size, self.rng, self.fleet)

        self.player_board = game_env.create_board()
        self.enemy_board = game_env.create_board()
        self.player_shots = game_env.create_board()
        self.enemy_shots = game_env.create_board()
        self._place_randomly(self.enemy_board)

        self.phase = "placing"
        self.turn = "player"
        self.winner = None
        self.log = []

    # Placement

    def place(self, ship_id, row, column, orientation):
        self._require_phase("placing")
        ship = self._ship(ship_id)
        _require_cell_numbers(row, column)

        # Moving a ship that is already down: lift it, then try the new spot.
        previous = self._cells(self.player_board, ship_id)
        for old_row, old_column in previous:
            self.player_board[old_row][old_column] = game_env.EMPTY_SYMBOL

        if not self._fits(self.player_board, row, column, ship["length"], orientation):
            for old_row, old_column in previous:
                self.player_board[old_row][old_column] = ship_id
            raise ValueError("That ship does not fit there.")

        game_env.place_ship(
            self.player_board, row, column, ship_id, ship["length"], orientation
        )

    def remove(self, ship_id):
        self._require_phase("placing")
        self._ship(ship_id)
        for row, column in self._cells(self.player_board, ship_id):
            self.player_board[row][column] = game_env.EMPTY_SYMBOL

    def randomize(self):
        self._require_phase("placing")
        self.player_board = game_env.create_board()
        self._place_randomly(self.player_board)

    def clear(self):
        self._require_phase("placing")
        self.player_board = game_env.create_board()

    def start(self):
        self._require_phase("placing")
        if any(not self._cells(self.player_board, s["id"]) for s in self.fleet):
            raise ValueError("Place every ship before the showdown.")
        self.phase = "playing"

    # Play

    def fire(self, row, column):
        self._require_turn("player")
        _require_cell_numbers(row, column)
        if not (0 <= row < self.size and 0 <= column < self.size):
            raise ValueError("That shot is off the board.")
        self._shoot("player", self.enemy_board, self.player_shots, row, column)

    def enemy_turn(self):
        self._require_turn("enemy")
        row, column = self.opponent.choose_attack()
        symbol = self.player_board[row][column]
        result = self._shoot(
            "enemy", self.player_board, self.enemy_shots, row, column
        )
        sunk_ship = self._ship(symbol) if result["sunk"] else None
        self.opponent.update(row, column, result["hit"], sunk_ship)

    def _shoot(self, who, board, shots, row, column):
        symbol = board[row][column]
        result = game_env.attack(board, shots, row, column)
        sunk_name = self._ship(symbol)["name"] if result["sunk"] else None
        self.log.append({
            "by": who,
            "row": row,
            "column": column,
            "hit": result["hit"],
            "sunk": sunk_name,
        })

        if all(game_env.is_ship_sunk(board, shots, s["id"]) for s in self.fleet):
            self.phase = "over"
            self.winner = who
        else:
            self.turn = "enemy" if who == "player" else "player"
        return result

    # What the page is allowed to see

    def state(self):
        return {
            "mode": self.mode,
            "size": self.size,
            "strategy": self.strategy,
            "strategies": [
                {"id": key, "label": label}
                for key, (label, _) in STRATEGIES.items()
            ],
            "phase": self.phase,
            "turn": self.turn,
            "winner": self.winner,
            "playerBoard": self._view(self.player_board, self.enemy_shots, True),
            "enemyBoard": self._view(
                self.enemy_board, self.player_shots, self.phase == "over"
            ),
            "playerFleet": self._fleet_view(
                self.player_board, self.enemy_shots, True
            ),
            "enemyFleet": self._fleet_view(
                self.enemy_board, self.player_shots, self.phase == "over"
            ),
            "log": self.log,
            "stats": {who: self._stats(who) for who in ("player", "enemy")},
        }

    def _view(self, board, shots, show_ships):
        sunk = {
            s["id"] for s in self.fleet
            if self._cells(board, s["id"])
            and game_env.is_ship_sunk(board, shots, s["id"])
        }
        view = []
        for row in range(self.size):
            cells = []
            for column in range(self.size):
                ship = board[row][column]
                shot = shots[row][column]
                if shot == game_env.HIT_SYMBOL:
                    cells.append("sunk" if ship in sunk else "hit")
                elif shot == game_env.MISS_SYMBOL:
                    cells.append("miss")
                elif show_ships and ship != game_env.EMPTY_SYMBOL:
                    cells.append("ship")
                else:
                    cells.append("water")
            view.append(cells)
        return view

    def _fleet_view(self, board, shots, show_all):
        fleet = []
        for ship in self.fleet:
            cells = self._cells(board, ship["id"])
            sunk = bool(cells) and game_env.is_ship_sunk(board, shots, ship["id"])
            fleet.append({
                **ship,
                "placed": bool(cells),
                "sunk": sunk,
                # Enemy positions stay hidden until sunk or the game ends.
                "cells": cells if (show_all or sunk) else [],
            })
        return fleet

    def _stats(self, who):
        shots = [entry for entry in self.log if entry["by"] == who]
        return {
            "shots": len(shots),
            "hits": sum(entry["hit"] for entry in shots),
        }

    # Helpers

    def _fits(self, board, row, column, length, orientation):
        if orientation not in ("H", "V"):
            return False
        inside = all(
            0 <= r < self.size and 0 <= c < self.size
            for r, c in game_env.get_ship_cells(row, column, length, orientation)
        )
        return inside and game_env.is_valid_placement(
            board, row, column, length, orientation
        )

    def _place_randomly(self, board):
        for ship in self.fleet:
            spots = [
                (row, column, orientation)
                for row in range(self.size)
                for column in range(self.size)
                for orientation in ("H", "V")
                if self._fits(board, row, column, ship["length"], orientation)
            ]
            row, column, orientation = self.rng.choice(spots)
            game_env.place_ship(
                board, row, column, ship["id"], ship["length"], orientation
            )

    def _cells(self, board, ship_id):
        return [
            (row, column)
            for row in range(self.size)
            for column in range(self.size)
            if board[row][column] == ship_id
        ]

    def _ship(self, ship_id):
        for ship in self.fleet:
            if ship["id"] == ship_id:
                return ship
        raise ValueError("Unknown ship.")

    def _require_phase(self, phase):
        if self.phase != phase:
            raise ValueError("You can't do that right now.")

    def _require_turn(self, who):
        self._require_phase("playing")
        if self.turn != who:
            raise ValueError("It isn't that side's turn.")


def _require_cell_numbers(row, column):
    if type(row) is not int or type(column) is not int:
        raise ValueError("Row and column must be whole numbers.")
