import contextlib
import io
import json
import random
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ui.opponents import STRATEGIES, Opponent  # noqa: E402
from ui.server import start_in_background  # noqa: E402
from ui.session import MODES, GameSession  # noqa: E402


def new_game(mode="classic", strategy="hunt", seed=1):
    return GameSession(mode, strategy, random.Random(seed))


def cells(size):
    return [(row, column) for row in range(size) for column in range(size)]


class PlacementTests(unittest.TestCase):
    def test_cannot_start_until_every_ship_is_down(self):
        game = new_game()
        with self.assertRaises(ValueError):
            game.start()
        game.randomize()
        game.start()
        self.assertEqual(game.phase, "playing")

    def test_moving_a_ship_replaces_it(self):
        game = new_game()
        game.place("C", 0, 0, "H")
        game.place("C", 2, 0, "V")
        placed = game.state()["playerFleet"][0]["cells"]
        self.assertEqual(placed, [(2, 0), (3, 0), (4, 0), (5, 0), (6, 0)])

    def test_a_rejected_move_keeps_the_old_position(self):
        game = new_game()
        game.place("C", 0, 0, "H")
        with self.assertRaises(ValueError):
            game.place("C", 0, 8, "H")
        self.assertEqual(game.state()["playerFleet"][0]["cells"][0], (0, 0))

    def test_ships_cannot_overlap(self):
        game = new_game()
        game.place("C", 0, 0, "H")
        with self.assertRaises(ValueError):
            game.place("B", 0, 0, "V")

    def test_study_board_edge_is_enforced(self):
        game = new_game("study")
        ship = game.fleet[0]
        with self.assertRaises(ValueError):
            game.place(ship["id"], 0, 9 - ship["length"], "H")
        game.place(ship["id"], 0, 8 - ship["length"], "H")


class PlayTests(unittest.TestCase):
    def started(self, **kwargs):
        game = new_game(**kwargs)
        game.randomize()
        game.start()
        return game

    def test_enemy_ships_are_not_sent_to_the_page(self):
        state = self.started().state()
        self.assertEqual({c for row in state["enemyBoard"] for c in row}, {"water"})
        self.assertEqual([s["cells"] for s in state["enemyFleet"]], [[]] * 5)

    def test_turns_alternate_and_repeat_shots_are_refused(self):
        game = self.started()
        game.fire(0, 0)
        with self.assertRaises(ValueError):
            game.fire(0, 1)
        game.enemy_turn()
        with self.assertRaises(ValueError):
            game.fire(0, 0)

    def test_bad_coordinates_are_refused(self):
        game = self.started(mode="study")
        for bad in ((8, 0), (-1, 0), ("1", 0), (None, 0), (True, 0)):
            with self.assertRaises(ValueError, msg=bad):
                game.fire(*bad)

    def test_every_mode_and_opponent_plays_to_a_winner(self):
        for mode, size in MODES.items():
            for strategy in STRATEGIES:
                for seed in range(30):
                    game = self.started(mode=mode, strategy=strategy, seed=seed)
                    targets = iter(cells(size))
                    while game.phase == "playing":
                        if game.turn == "player":
                            game.fire(*next(targets))
                        else:
                            game.enemy_turn()
                    self.assertIn(game.winner, ("player", "enemy"))
                    for entry in game.log:
                        self.assertTrue(entry["row"] < size > entry["column"])


class OpponentTests(unittest.TestCase):
    def test_an_illegal_move_is_replaced_with_a_legal_one(self):
        opponent = Opponent("random", 8, random.Random(1))
        opponent.strategy.choose_attack = lambda: (11, 0)
        with contextlib.redirect_stdout(io.StringIO()):
            shots = {opponent.choose_attack() for _ in range(64)}
        self.assertEqual(shots, set(cells(8)))


class BrokenStrategy:
    def __init__(self):
        self.tried_positions = set()

    def choose_attack(self):
        raise KeyError("boom")

    def update(self, row, column, hit, sunk):
        raise KeyError("boom")


class CrashTests(unittest.TestCase):
    def test_a_crashing_strategy_does_not_stop_the_game(self):
        STRATEGIES["broken"] = ("Broken", BrokenStrategy)
        self.addCleanup(STRATEGIES.pop, "broken")
        opponent = Opponent("broken", 10, random.Random(1))
        with contextlib.redirect_stdout(io.StringIO()):
            with contextlib.redirect_stderr(io.StringIO()):
                row, column = opponent.choose_attack()
                opponent.update(row, column, False, None)
        self.assertTrue(0 <= row < 10 and 0 <= column < 10)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = start_in_background(0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post(self, path, body, content_type="application/json"):
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": content_type},
        )
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def test_a_game_can_be_started_over_http(self):
        status, state = self.post("/api/new", {"mode": "study"})
        self.assertEqual((status, state["size"]), (200, 8))
        self.post("/api/randomize", {})
        status, state = self.post("/api/start", {})
        self.assertEqual(state["phase"], "playing")

    def test_errors_come_back_as_messages(self):
        self.post("/api/new", {})
        status, data = self.post("/api/fire", {"row": 0, "column": 0})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_non_json_posts_are_refused(self):
        self.assertEqual(self.post("/api/new", {}, "text/plain")[0], 415)

    def test_only_the_page_files_are_served(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(self.base + "/../server.py")
        caught.exception.close()


if __name__ == "__main__":
    unittest.main()
