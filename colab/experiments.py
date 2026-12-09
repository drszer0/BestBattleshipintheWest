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
RUN_NAME = "final"
COMPARE_WITH = None      # for example "before"
FINAL_RUN = True         # True adds the held-back test boards

GAMES = 1000             # boards in each of the tuning and test sets
SHAPE_GAMES = 500        # boards for each unusual layout
SWEEP_GAMES = 200        # boards for each Monte Carlo sample size

# %%
import contextlib
import csv
from collections import Counter
import json
import platform
import os
import random
import statistics
import sys
import time

import matplotlib.pyplot as plt

# Reload the team's files so edits made above take effect.
for name in ("game_env", "cpu", "CheckerboardAI", "MonteCarlo", "PlacementDensity"):
    sys.modules.pop(name, None)

import game_env
from CheckerboardAI import CheckerboardAI
from cpu import CPU
from MonteCarlo import MonteCarloCPU, best_cell, monte_carlo_counts
from PlacementDensity import PlacementDensityCPU
from cpu import random_hunt
from ui.opponents import RLShooter

SIZE = game_env.BOARD_SIZE
ALL_CELLS = [(row, column) for row in range(SIZE) for column in range(SIZE)]
os.makedirs("results", exist_ok=True)

# %% [markdown]
# ### Players
# 
# `Random` and `Hunt-and-target + pattern` are defined here, not in the team files.
# The second one is the proposal's "combination" experiment: hunt-and-target, but
# hunting only on every Nth square, where N is the shortest ship still afloat.
#
# Placement Density counts legal positions for each remaining ship individually.
# It shares the same targeting logic as Monte Carlo, which samples entire fleets.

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
    "Placement Density": PlacementDensityCPU,
    "RL PPO": RLShooter,
}
COLORS = dict(zip(
    PLAYERS, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#7950a0",  "#16a085"],
    strict=True,
))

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
    bad_moves = Counter()

    while not game_env.all_ships_sunk(board, shots):
        problem = None
        try:
            cell = move()
        except Exception as error:
            cell = None
            problem = type(error).__name__
        if problem is None and cell not in ALL_CELLS:
            problem = "no move or out-of-bounds move"
        if problem is None and shots[cell[0]][cell[1]] != game_env.EMPTY_SYMBOL:
            problem = "repeated move"
        if problem is not None:
            bad_moves[problem] += 1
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
        # Checkerboard needs only the sunk ship's length. Supply a clue board
        # whose single populated square carries that ship symbol.
        extra = result["ship"] if result["sunk"] else None
        if isinstance(player, CheckerboardAI):
            extra = None
            if result["sunk"]:
                extra = game_env.create_board()
                extra[row][column] = symbol
        player.update(row, column, result["hit"], result["sunk"], extra)

    return {
        "shots": len(order), "order": order, "finish": finish,
        "bad": sum(bad_moves.values()), "bad_reasons": dict(bad_moves),
        "first_hit": min(first_hit.values()),
    }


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
seen_boards = set()


def distinct_boards(generate, first_seed, count):
    boards = []
    seed = first_seed
    while len(boards) < count:
        board = generate(seed)
        fingerprint = tuple(tuple(row) for row in board)
        if fingerprint not in seen_boards:
            seen_boards.add(fingerprint)
            boards.append((seed, board))
        seed += 1
    print(f"Accepted {count:,} boards from seeds {first_seed:,}–{seed - 1:,} "
          f"({seed - first_seed - count} duplicate layouts skipped).")
    return boards


tuning_boards = distinct_boards(random_layout, 0, GAMES)
tuning = run(PLAYERS, tuning_boards)
report("Tuning boards", tuning)

main_results, main_label = tuning, "tuning boards"
if FINAL_RUN:
    test_boards = distinct_boards(random_layout, 1_000_000, GAMES)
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
layout_boards = {"Random": test_boards if FINAL_RUN else tuning_boards}
for label, rule, offset in (("Edges", on_edge, 2_000_000),
                            ("Touching", touching, 3_000_000)):
    boards = distinct_boards(lambda seed: shaped_layout(seed, rule), offset, SHAPE_GAMES)
    layout_boards[label] = boards
    layouts[label] = run(PLAYERS, boards)
    report(f"{label} layouts", layouts[label])

figure, axes = new_axes("Average shots by layout type", "Mean shots")
width = 0.8 / len(PLAYERS)
offsets = [(i - (len(PLAYERS) - 1) / 2) * (width + 0.02) for i in range(len(PLAYERS))]
for offset, name in zip(offsets, PLAYERS):
    means = [statistics.mean(g["shots"] for g in r[name]) for r in layouts.values()]
    axes.bar([x + offset for x in range(len(layouts))], means,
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
sample_means = [statistics.mean(g["shots"] for g in sweep[n]) for n in sample_sizes]

print(f"{'Samples':>8}{'Mean shots':>12}{'ms/game':>10}")
for n, mean in zip(sample_sizes, sample_means):
    print(f"{n:>8}{mean:12.1f}{sweep[n][0]['ms']:10.1f}")

# Two measures with different units get two charts, not two y-axes.
for values, ylabel, name in (
    (sample_means, "Mean shots", "samples_shots"),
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
for offset, (name, games) in zip(offsets, main_results.items()):
    means = [
        statistics.mean(v for g in games for v in g["finish"].get(n, []))
        for n in lengths
    ]
    print(f"{name:27}" + "".join(f"{m:9.1f}" for m in means))
    axes.bar([x + offset for x in range(len(lengths))], means,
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
    panel.set_xticks(range(SIZE), range(1, SIZE + 1), fontsize=7)
    panel.set_yticks(range(SIZE), "ABCDEFGHIJ"[:SIZE], fontsize=7)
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

# %% [markdown]
# ### Dataset checks, exploratory plots, and reproducibility
# 
# The following cells validate each fleet, show where ships are actually placed,
# and report paired shot differences and any fallback moves. All figures and the
# summary are produced from the same simulation run.

# %%
def placement_stats(boards):
    occupancy = [[0] * SIZE for _ in range(SIZE)]
    edge_cells = orientation_h = contacts = 0
    edge_counts = Counter()
    contact_counts = Counter()
    fingerprints = set()

    for _, board in boards:
        occupied = {(row, col) for row, col in ALL_CELLS
                    if board[row][col] != game_env.EMPTY_SYMBOL}
        assert len(board) == SIZE and all(len(row) == SIZE for row in board)
        assert len(occupied) == sum(length for _, length in game_env.SHIPS.values())
        fingerprints.add(tuple(tuple(row) for row in board))

        for symbol, length in game_env.SHIPS.values():
            cells = sorted((row, col) for row, col in occupied if board[row][col] == symbol)
            assert len(cells) == length
            horizontal = len({row for row, _ in cells}) == 1
            assert cells == game_env.get_ship_cells(*cells[0], length, "H" if horizontal else "V")
            orientation_h += horizontal

        board_edge = board_contacts = 0
        for row, col in occupied:
            occupancy[row][col] += 1
            board_edge += row in (0, SIZE - 1) or col in (0, SIZE - 1)
            for neighbor in ((row + 1, col), (row, col + 1)):
                if neighbor in occupied and board[neighbor[0]][neighbor[1]] != board[row][col]:
                    board_contacts += 1
        edge_cells += board_edge
        contacts += board_contacts
        edge_counts[board_edge] += 1
        contact_counts[board_contacts] += 1

    n = len(boards)
    return {
        "n": n, "unique": len(fingerprints),
        "seed_start": boards[0][0], "seed_end": boards[-1][0],
        "duplicates_skipped": boards[-1][0] - boards[0][0] + 1 - n,
        "occupancy_pct": [[100 * count / n for count in row] for row in occupancy],
        "mean_edge_cells": edge_cells / n,
        "mean_contact_pairs": contacts / n,
        "contact_free_pct": 100 * contact_counts[0] / n,
        "horizontal_pct": 100 * orientation_h / (len(game_env.SHIPS) * n),
        "edge_counts": dict(edge_counts), "contact_counts": dict(contact_counts),
    }, fingerprints

exploratory = {}
fingerprints = set()
analysis_boards = {"Tuning": tuning_boards, **layout_boards}
if not FINAL_RUN:
    analysis_boards.pop("Tuning")
for label, boards in analysis_boards.items():
    exploratory[label], current = placement_stats(boards)
    assert len(current) == len(boards), f"Duplicate layout in {label}"
    assert not fingerprints.intersection(current), f"Overlapping splits at {label}"
    fingerprints.update(current)

print("Board placement diagnostics")
for label, info in exploratory.items():
    print(f"{label:8} {info['n']:4} distinct boards | "
          f"{info['mean_edge_cells']:.2f} border ship cells per board | "
          f"{info['contact_free_pct']:.1f}% with no orthogonal contact | "
          f"{info['horizontal_pct']:.1f}% ships horizontal")

figure, panels = plt.subplots(1, 3, figsize=(10, 3.1), layout="constrained")
for label, panel in zip(layout_boards, panels):
    info = exploratory[label]
    image = panel.imshow(info["occupancy_pct"], cmap="Blues", vmin=0, vmax=65)
    panel.set_title(f"{label} ({info['n']:,})", fontsize=11)
    panel.set_xticks(range(SIZE), range(1, SIZE + 1), fontsize=8)
    panel.set_yticks(range(SIZE), "ABCDEFGHIJ"[:SIZE], fontsize=8)
figure.colorbar(image, ax=panels, shrink=0.82, extend="max",
                label="Boards with a ship in this cell (%)")
figure.savefig(f"results/{RUN_NAME}_occupancy.png", dpi=210, bbox_inches="tight")
plt.show()

figure, panels = plt.subplots(1, 2, figsize=(9, 3.0), layout="constrained", sharey=True)
for panel, field, xlabel in zip(
    panels, ("edge_counts", "contact_counts"),
    ("Ship cells on the border", "Orthogonally adjacent cells from different ships"),
):
    for label, color in zip(layout_boards, ("#273f66", "#b74e2f", "#0b8069")):
        info = exploratory[label]
        top = max(max(exploratory[layout][field]) for layout in layout_boards)
        x = range(top + 1)
        panel.plot(x, [100 * info[field].get(k, 0) / info["n"] for k in x],
                   marker="o", markersize=3, linewidth=1.4, label=label, color=color)
    panel.set_xlabel(xlabel, fontsize=9)
    panel.spines[["top", "right"]].set_visible(False)
    panel.grid(axis="y", color="#e7e7e7")
panels[0].set_ylabel("Boards (%)")
panels[1].legend(frameon=False)
figure.savefig(f"results/{RUN_NAME}_board_features.png", dpi=210, bbox_inches="tight")
plt.show()

# %%
def summarize(results):
    output = {}
    for name, games in results.items():
        shots = [g["shots"] for g in games]
        reasons = Counter()
        for game in games:
            reasons.update(game["bad_reasons"])
        wins = sum(
            1 / sum(other[i]["shots"] == game["shots"] for other in results.values())
            for i, game in enumerate(games)
            if game["shots"] == min(other[i]["shots"] for other in results.values())
        )
        output[name] = {
            "mean": statistics.mean(shots), "median": statistics.median(shots),
            "std": statistics.pstdev(shots), "best": min(shots), "worst": max(shots),
            "win_share_pct": 100 * wins / len(games),
            "ms": games[0]["ms"], "first_hit": statistics.mean(g["first_hit"] for g in games),
            "bad_games": sum(g["bad"] > 0 for g in games),
            "bad_moves": sum(g["bad"] for g in games), "bad_reasons": dict(reasons),
            "finish": {n: statistics.mean(v for g in games for v in g["finish"][n]) for n in lengths},
        }
    return output

paired = {}
for other in PLAYERS:
    if other == "Monte Carlo":
        continue
    difference = [g["shots"] - m["shots"]
                  for g, m in zip(main_results[other], main_results["Monte Carlo"])]
    mean = statistics.mean(difference)
    margin = 1.96 * statistics.stdev(difference) / len(difference) ** 0.5
    paired[other] = [mean, mean - margin, mean + margin]

summary = {
    "python": platform.python_version(),
    "metrics": {"Tuning": summarize(tuning),
                **{label: summarize(results) for label, results in layouts.items()}},
    "eda": exploratory,
    "sample_sizes": {n: {"shots": mean, "ms": sweep[n][0]["ms"]}
                     for n, mean in zip(sample_sizes, sample_means, strict=True)},
    "paired_shots_saved_by_monte_carlo": paired,
}
with open(f"results/{RUN_NAME}_summary.json", "w") as output:
    json.dump(summary, output, indent=2)

print("Mean shots saved by Monte Carlo on the shared random boards (95% CI)")
for name, (mean, low, high) in paired.items():
    print(f"{name:27} {mean:5.2f} ({low:.2f} to {high:.2f})")

# %%
import shutil

shutil.make_archive("battleship_results", "zip", "results")
print("Plots and per-game numbers are in battleship_results.zip (Files panel on the left).")
