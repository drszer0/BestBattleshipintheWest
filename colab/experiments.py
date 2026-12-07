# %% [markdown]
# ## Experiments
#
# Every player shoots at the **same boards** until all five ships are sunk.
# Fewer shots is better.
#
# - **Tuning boards**: use these while changing the algorithms.
# - **Test boards**: kept back. Set `FINAL_RUN = True` only when the code is finished.
#
# To compare a change: run once with `RUN_NAME = "before"`, change one thing in a
# file above, then set `RUN_NAME = "after"` and `COMPARE_WITH = "before"` and
# choose **Runtime > Run all** again.

# %%
RUN_NAME = "before"
COMPARE_WITH = None      # for example "before"
FINAL_RUN = False        # True adds the held-back test boards

GAMES = 1000             # boards in each of the tuning and test sets
SHAPE_GAMES = 500        # boards for each unusual layout
SWEEP_GAMES = 200        # boards for each Monte Carlo sample size

# %%
import contextlib
import csv
import os
import random
import statistics
import sys
import time

import matplotlib.pyplot as plt

# Reload the team's files so edits made above take effect.
for name in ("game_env", "cpu", "CheckerboardAI", "MonteCarlo"):
    sys.modules.pop(name, None)

import game_env
from CheckerboardAI import CheckerboardAI
from cpu import CPU
from MonteCarlo import MonteCarloCPU, best_cell, monte_carlo_counts
from cpu import random_hunt

SIZE = game_env.BOARD_SIZE
ALL_CELLS = [(row, column) for row in range(SIZE) for column in range(SIZE)]
os.makedirs("results", exist_ok=True)

# %% [markdown]
# ### Players
#
# `Random` and `Hunt-and-target + pattern` are defined here, not in the team files.
# The second one is the proposal's "combination" experiment: hunt-and-target, but
# hunting only on every Nth square, where N is the shortest ship still afloat.


# %%
class RandomPlayer:
    def __init__(self):
        self.order = random.sample(ALL_CELLS, len(ALL_CELLS))
        self.tried_positions = set()

    def choose_attack(self):
        return self.order.pop()

    def update(self, row, column, hit, sunk, ship=None):
        pass


def pattern_hunt(cpu):
    step = cpu.smallest_remaining_ship()
    open_cells = cpu.available_cells()
    pattern = [(r, c) for r, c in open_cells if (r + c) % step == 0]
    return random.choice(pattern or open_cells)


PLAYERS = {
    "Random": RandomPlayer,
    "Checkerboard": CheckerboardAI,
    "Hunt-and-target": CPU,
    "Monte Carlo": MonteCarloCPU,
    "Hunt-and-target + pattern": lambda: CPU(hunt_mode=pattern_hunt),
}
# One fixed color per player (checked for color-blind separation).
COLORS = dict(zip(PLAYERS, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]))

# %% [markdown]
# ### Boards and the game loop
#
# If a player crashes, repeats a square or fires off the board, a random legal
# shot is used instead and the game is counted under **bad-move games**.


# %%
def random_layout(seed):
    random.seed(seed)
    board = game_env.create_board()
    game_env.place_random_ships(board)
    return board


def shaped_layout(seed, allowed):
    """Random layout where every ship also satisfies allowed(board, cells)."""
    rng = random.Random(seed)
    while True:
        board = game_env.create_board()
        for symbol, length in game_env.SHIPS.values():
            options = [
                (r, c, o)
                for r, c in ALL_CELLS
                for o in ("H", "V")
                if game_env.is_valid_placement(board, r, c, length, o)
                and allowed(board, game_env.get_ship_cells(r, c, length, o))
            ]
            if not options:
                break  # boxed in, start the layout again
            r, c, o = rng.choice(options)
            game_env.place_ship(board, r, c, symbol, length, o)
        else:
            return board


def on_edge(board, cells):
    edge = (0, SIZE - 1)
    return all(r in edge for r, _ in cells) or all(c in edge for _, c in cells)


def touching(board, cells):
    if all(board[r][c] == game_env.EMPTY_SYMBOL for r, c in ALL_CELLS):
        return True  # the first ship has nothing to touch
    return any(
        0 <= r + dr < SIZE and 0 <= c + dc < SIZE
        and board[r + dr][c + dc] != game_env.EMPTY_SYMBOL
        for r, c in cells
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
    )


def play(factory, board, seed):
    random.seed(seed * 7919 + 1)  # same luck for every run of this board
    player = factory()
    move = getattr(player, "backtrack", player.choose_attack)
    shots = game_env.create_board()
    order, first_hit, finish = [], {}, {}
    bad_moves = 0

    while not game_env.all_ships_sunk(board, shots):
        try:
            cell = move()
        except Exception:
            cell = None
        if cell not in ALL_CELLS or shots[cell[0]][cell[1]] != game_env.EMPTY_SYMBOL:
            bad_moves += 1
            cell = random.choice(
                [(r, c) for r, c in ALL_CELLS if shots[r][c] == game_env.EMPTY_SYMBOL]
            )
            player.tried_positions.add(cell)

        row, column = cell
        symbol = board[row][column]
        result = game_env.attack(board, shots, row, column)
        order.append(cell)

        if result["hit"]:
            first_hit.setdefault(symbol, len(order))
        if result["sunk"]:
            length = game_env.SHIPS[result["ship"]][1]
            finish.setdefault(length, []).append(len(order) - first_hit[symbol] + 1)

        # The players expect different fifth arguments.
        extra = board if isinstance(player, CheckerboardAI) else (
            result["ship"] if result["sunk"] else None
        )
        player.update(row, column, result["hit"], result["sunk"], extra)

    return {"shots": len(order), "order": order, "finish": finish, "bad": bad_moves}


def run(players, boards):
    """boards is a list of (seed, board). Returns {player: [game, ...]}."""
    results = {}
    with open(os.devnull, "w") as quiet:
        for name, factory in players.items():
            start = time.time()
            with contextlib.redirect_stdout(quiet):
                games = [play(factory, board, seed) for seed, board in boards]
            seconds = time.time() - start
            for game in games:
                game["ms"] = 1000 * seconds / len(games)
            results[name] = games
    return results


def report(title, results):
    boards = len(next(iter(results.values())))
    wins = dict.fromkeys(results, 0.0)
    for i in range(boards):
        best = min(games[i]["shots"] for games in results.values())
        winners = [n for n, games in results.items() if games[i]["shots"] == best]
        for name in winners:
            wins[name] += 1 / len(winners)

    print(f"\n{title} ({boards} boards)")
    print(f"{'Player':27}{'Mean':>7}{'Median':>8}{'Std':>7}{'Best':>6}{'Worst':>7}"
          f"{'Wins':>7}{'Bad-move games':>16}{'ms/game':>9}")
    for name, games in results.items():
        shots = [g["shots"] for g in games]
        print(f"{name:27}{statistics.mean(shots):7.1f}{statistics.median(shots):8.1f}"
              f"{statistics.pstdev(shots):7.1f}{min(shots):6}{max(shots):7}"
              f"{100 * wins[name] / boards:6.1f}%{sum(g['bad'] > 0 for g in games):16}"
              f"{games[0]['ms']:9.1f}")


# %% [markdown]
# ### 1. All players on the same boards

# %%
tuning_boards = [(seed, random_layout(seed)) for seed in range(GAMES)]
tuning = run(PLAYERS, tuning_boards)
report("Tuning boards", tuning)

main_results, main_label = tuning, "tuning boards"
if FINAL_RUN:
    test_boards = [(s, random_layout(s)) for s in range(1_000_000, 1_000_000 + GAMES)]
    test = run(PLAYERS, test_boards)
    report("Test boards", test)
    main_results, main_label = test, "test boards"

with open(f"results/{RUN_NAME}_shots.csv", "w", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["player", "board_set", "board", "shots"])
    sets = [("tuning", tuning)] + ([("test", main_results)] if FINAL_RUN else [])
    for board_set, results in sets:
        for name, games in results.items():
            writer.writerows(
                [name, board_set, i, g["shots"]] for i, g in enumerate(games)
            )

if COMPARE_WITH:
    with open(f"results/{COMPARE_WITH}_shots.csv", newline="") as file:
        old = [row for row in csv.DictReader(file) if row["board_set"] == "tuning"]
    print(f"\nChange in mean shots from '{COMPARE_WITH}' to '{RUN_NAME}' "
          "(negative is better)")
    for name, games in tuning.items():
        before = [int(row["shots"]) for row in old if row["player"] == name]
        if len(before) == len(games):
            change = statistics.mean(g["shots"] for g in games) - statistics.mean(before)
            print(f"{name:27}{change:+7.2f}")
        else:
            print(f"{name:27} not comparable (different number of boards)")


# %%
def new_axes(title, ylabel, xlabel="", size=(10, 5)):
    figure, axes = plt.subplots(figsize=size)
    axes.set_title(title, loc="left")
    axes.set_ylabel(ylabel)
    axes.set_xlabel(xlabel)
    axes.spines[["top", "right"]].set_visible(False)
    axes.grid(axis="y", color="#e7e7e7", linewidth=0.8)
    axes.set_axisbelow(True)
    return figure, axes


def save(figure, name):
    figure.tight_layout()
    figure.savefig(f"results/{RUN_NAME}_{name}.png", dpi=150)
    plt.show()


def short(name):
    return name.replace(" + ", "\n+ ")


figure, axes = new_axes(f"Shots needed to sink the fleet ({main_label})", "Shots")
boxes = axes.boxplot(
    [[g["shots"] for g in games] for games in main_results.values()],
    patch_artist=True, widths=0.5, medianprops={"color": "#191919"},
)
for patch, name in zip(boxes["boxes"], main_results):
    patch.set_facecolor(COLORS[name])
axes.set_xticks(range(1, len(main_results) + 1), [short(n) for n in main_results])
save(figure, "boxplot")

figure, axes = new_axes(
    f"Games finished within a given number of shots ({main_label})",
    "Share of games finished (%)", "Shots",
)
for name, games in main_results.items():
    shots = sorted(g["shots"] for g in games)
    axes.step(shots, [100 * (i + 1) / len(shots) for i in range(len(shots))],
              where="post", linewidth=2, color=COLORS[name], label=name)
axes.legend(frameon=False)
save(figure, "cumulative")

# %% [markdown]
# ### 2. Unusual layouts: ships on the edges, ships touching

# %%
layouts = {
    "Random": main_results,
}
for label, rule, offset in (("Edges", on_edge, 2_000_000),
                            ("Touching", touching, 3_000_000)):
    boards = [(s, shaped_layout(s, rule)) for s in range(offset, offset + SHAPE_GAMES)]
    layouts[label] = run(PLAYERS, boards)
    report(f"{label} layouts", layouts[label])

figure, axes = new_axes("Average shots by layout type", "Mean shots")
width = 0.15
for i, name in enumerate(PLAYERS):
    means = [statistics.mean(g["shots"] for g in r[name]) for r in layouts.values()]
    axes.bar([x + (i - 2) * (width + 0.02) for x in range(len(layouts))], means,
             width, color=COLORS[name], label=name)
axes.set_xticks(range(len(layouts)), list(layouts))
axes.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.08))
save(figure, "layouts")

# %% [markdown]
# ### 3. Monte Carlo: how many sampled layouts are enough?
#
# The team's code keeps 300 layouts per shot.


# %%
def monte_carlo_with(samples):
    def hunt(cpu):
        counts, accepted = monte_carlo_counts(cpu, samples, max_attempts=20 * samples)
        return best_cell(cpu, counts) if accepted else random_hunt(cpu)

    def factory():
        player = MonteCarloCPU()
        player.hunt_mode = hunt
        return player

    return factory


sample_sizes = [10, 30, 100, 300, 1000]
sweep = run({n: monte_carlo_with(n) for n in sample_sizes},
            tuning_boards[:SWEEP_GAMES])
means = [statistics.mean(g["shots"] for g in sweep[n]) for n in sample_sizes]

print(f"{'Samples':>8}{'Mean shots':>12}{'ms/game':>10}")
for n, mean in zip(sample_sizes, means):
    print(f"{n:>8}{mean:12.1f}{sweep[n][0]['ms']:10.1f}")

# Two measures with different units get two charts, not two y-axes.
for values, ylabel, name in (
    (means, "Mean shots", "samples_shots"),
    ([sweep[n][0]["ms"] for n in sample_sizes], "Milliseconds per game", "samples_time"),
):
    figure, axes = new_axes(f"Monte Carlo: {ylabel.lower()} by sample count",
                            ylabel, "Layouts sampled per shot", (8, 4))
    axes.plot(sample_sizes, values, marker="o", markersize=8, linewidth=2,
              color=COLORS["Monte Carlo"])
    axes.set_xscale("log")
    axes.set_xticks(sample_sizes, [str(n) for n in sample_sizes])
    save(figure, name)

# %% [markdown]
# ### 4. Error analysis

# %%
lengths = sorted({length for _, length in game_env.SHIPS.values()})
print("Average shots from first hit on a ship until it sinks")
print(f"{'Player':27}" + "".join(f"{f'{n} long':>9}" for n in lengths))
figure, axes = new_axes("Shots from first hit until the ship sinks", "Mean shots",
                        "Ship length")
for i, (name, games) in enumerate(main_results.items()):
    means = [
        statistics.mean(v for g in games for v in g["finish"].get(n, []))
        for n in lengths
    ]
    print(f"{name:27}" + "".join(f"{m:9.1f}" for m in means))
    axes.bar([x + (i - 2) * (width + 0.02) for x in range(len(lengths))], means,
             width, color=COLORS[name], label=name)
axes.set_xticks(range(len(lengths)), [str(n) for n in lengths])
axes.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.12))
save(figure, "finishing")

# %%
# Where does each player look first?
FIRST_SHOTS = 20
shares = {}
for name, games in main_results.items():
    grid = [[0.0] * SIZE for _ in range(SIZE)]
    for game in games:
        for row, column in game["order"][:FIRST_SHOTS]:
            grid[row][column] += 100 / len(games)
    shares[name] = grid

top = max(max(map(max, grid)) for grid in shares.values())
figure, panels = plt.subplots(1, len(shares), figsize=(16, 3.8), layout="constrained")
for panel, (name, grid) in zip(panels, shares.items()):
    image = panel.imshow(grid, cmap="Blues", vmin=0, vmax=top)
    panel.set_title(short(name), fontsize=10)
    panel.set_xticks(range(SIZE), "ABCDEFGHIJ"[:SIZE], fontsize=7)
    panel.set_yticks(range(SIZE), range(1, SIZE + 1), fontsize=7)
figure.colorbar(image, ax=panels, shrink=0.8,
                label=f"Games with this square in the first {FIRST_SHOTS} shots (%)")
figure.savefig(f"results/{RUN_NAME}_heatmaps.png", dpi=150)
plt.show()

# %%
# The hardest board for each player: look at what these layouts have in common.
boards_used = test_boards if FINAL_RUN else tuning_boards
for name, games in main_results.items():
    worst = max(range(len(games)), key=lambda i: games[i]["shots"])
    seed, board = boards_used[worst]
    print(f"\n{name}: {games[worst]['shots']} shots on board seed {seed}")
    for row in board:
        print("   " + " ".join(row))

# %%
import shutil

shutil.make_archive("battleship_results", "zip", "results")
print("Plots and per-game numbers are in battleship_results.zip (Files panel on the left).")
