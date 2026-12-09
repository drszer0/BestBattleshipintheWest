# %% [markdown]
# ## Human study data (BattleshipQA)
#
# From Grand, Pepe, Tenenbaum and Andreas, *Shoot First, Ask Questions Later?*
# (arXiv 2510.20886), with data from github.com/gabegrand/battleship (MIT license).
#
# 42 people played 126 games in pairs on 18 pre-made 8x8 boards, each with four
# ships of length 2 to 5. The shooter had at most 40 shots and 15 yes/no
# questions. The other player saw the ships and answered.

# %%
STUDY_SEEDS = 100        # games per board for each computer player

# %%
import collections
import hashlib
import urllib.request

from MonteCarlo import PLACEMENTS, to_mask

# One fixed version of the files, so a rerun gets the same data.
SOURCE = ("https://raw.githubusercontent.com/gabegrand/battleship/"
          "b98a4ba1c55be1bd5aa8038d42ad0070c41cabcb/")
FILES = {
    "battleship-qa.csv": (
        "data/battleship-qa.csv",
        "f582da3960c7787207058c069c73dc33ef8fc571d7fb81fca640fa2981f62a8a",
    ),
    "battleship-boards.json": (
        "experiments/collaborative/contexts/battleship-full-v1-boards.json",
        "1c5adcb64937a5fc1bbf4734914e29d5973b6b8284a787591e977a05adddcf38",
    ),
}
os.makedirs("data", exist_ok=True)
for name, (path, checksum) in FILES.items():
    if not os.path.exists(f"data/{name}"):
        urllib.request.urlretrieve(SOURCE + path, f"data/{name}")
    with open(f"data/{name}", "rb") as file:
        found = hashlib.sha256(file.read()).hexdigest()
    assert found == checksum, f"data/{name} is not the expected file"

# %% [markdown]
# ### Pre-processing: from an event log to one row per game
#
# 1. The file logs events, not games. Drop the tutorial rows and group by round.
# 2. Check for repeated events.
# 3. Take each game's shots from the saved board snapshots. The shot messages do
#    not always agree with the board: some shots are missing, and some read
#    "(firing timed out)" although a square opened.
# 4. Skip snapshots with more than 40 open squares, the shot limit.
# 5. No column says which board a game used, so match each game to the one board
#    that agrees with every square it opened.
# 6. Keep lost games. Dropping them would make people look better than they were.

# %%
STUDY_SIZE = 8
SHOT_LIMIT = 40
STUDY_CELLS = [(r, c) for r in range(STUDY_SIZE) for c in range(STUDY_SIZE)]
COORDINATES = {f"{'ABCDEFGH'[r]}{c + 1}": (r, c) for r, c in STUDY_CELLS}

csv.field_size_limit(10**9)
with open("data/battleship-qa.csv", encoding="utf-8", newline="") as file:
    events = list(csv.DictReader(file))
with open("data/battleship-boards.json", encoding="utf-8") as file:
    study_boards = dict(sorted(json.load(file)["boards"].items()))


def score(shots, hits, ship_squares):
    """The paper's targeting score: opened squares as guesses of ship squares."""
    return {
        "precision": hits / shots,
        "recall": hits / ship_squares,
        "f1": 2 * hits / (shots + ship_squares),
        "won": hits == ship_squares,
    }


repeated = collections.Counter(
    (e["roundID"], e["index"], e["messageType"], e["messageText"], e["messageTime"],
     e["occTiles"])
    for e in events if e["messageType"]
)
rounds = collections.defaultdict(list)
for event in events:
    if event["name"] != "instructions":
        rounds[event["roundID"]].append(event)

human_games = []
log_disagrees = over_limit = 0
for round_id, items in rounds.items():
    items.sort(key=lambda e: int(float(e["index"])))
    snapshots, everything = [], {}
    for event in items:
        grid = json.loads(event["occTiles"])
        opened = {(r, c): grid[r][c] for r, c in STUDY_CELLS if grid[r][c] != -1}
        snapshots.append(opened)
        everything.update(opened)

    matches = [
        board_id for board_id, grid in study_boards.items()
        if all(grid[r][c] == value for (r, c), value in everything.items())
    ]
    assert len(matches) == 1, f"round {round_id} matches {len(matches)} boards"
    grid = study_boards[matches[0]]
    final = max((s for s in snapshots if len(s) <= SHOT_LIMIT), key=len)

    logged = {
        COORDINATES[e["messageText"].strip()] for e in items
        if e["messageType"] == "move" and e["messageText"].strip() in COORDINATES
    }
    log_disagrees += logged != set(final)
    over_limit += len(everything) > SHOT_LIMIT

    ship_squares = sum(grid[r][c] > 0 for r, c in STUDY_CELLS)
    hits = sum(grid[r][c] > 0 for r, c in final)
    game = {
        "round": round_id, "pair": items[0]["gameID"], "board": matches[0],
        "shots": len(final), "hits": hits, "misses": len(final) - hits,
        "ship_squares": ship_squares,
        "questions": sum(e["messageType"] == "question" for e in items),
        **score(len(final), hits, ship_squares),
    }
    game["outcome"] = ("sank every ship" if game["won"]
                       else "used all 40 shots" if game["shots"] == SHOT_LIMIT
                       else "stopped early")
    human_games.append(game)

with open(f"results/{RUN_NAME}_human_games.csv", "w", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=list(human_games[0]))
    writer.writeheader()
    writer.writerows(human_games)

print(f"Events: {len(events):,}. Repeated events: "
      f"{sum(n - 1 for n in repeated.values() if n > 1)}")
print(f"Games: {len(human_games)} by {len({g['pair'] for g in human_games})} pairs "
      f"on {len({g['board'] for g in human_games})} boards")
print("Games per board:",
      sorted(set(collections.Counter(g["board"] for g in human_games).values())))
print(f"Games where the shot messages disagree with the board: {log_disagrees}")
print(f"Games with a snapshot over the shot limit: {over_limit}")
print("Outcomes:", dict(collections.Counter(g["outcome"] for g in human_games)))

# %% [markdown]
# ### The boards
#
# Each board is an 8x8 grid: 0 is water and 1 to 4 are the four ships. These are
# the features of each one.

# %%
board_features = {}
for board_id, grid in study_boards.items():
    occupied = [(r, c) for r, c in STUDY_CELLS if grid[r][c]]
    board_features[board_id] = {
        "lengths": sorted(collections.Counter(grid[r][c] for r, c in occupied).values()),
        "ship_squares": len(occupied),
        "edge_squares": sum(r in (0, 7) or c in (0, 7) for r, c in occupied),
        "touching_pairs": sum(
            0 < grid[r + dr][c + dc] != grid[r][c]
            for r, c in occupied for dr, dc in ((0, 1), (1, 0))
            if r + dr < STUDY_SIZE and c + dc < STUDY_SIZE
        ),
    }

print(f"{'Board':7}{'Ship lengths':16}{'Ship squares':>13}{'On edge':>9}{'Touching':>10}")
for board_id, info in board_features.items():
    print(f"{board_id:7}{str(info['lengths']):16}{info['ship_squares']:13}"
          f"{info['edge_squares']:9}{info['touching_pairs']:10}")

# %% [markdown]
# ### How people played

# %%
for key, label in (("shots", "Shots"), ("questions", "Questions"), ("f1", "F1"),
                   ("precision", "Precision"), ("recall", "Recall")):
    values = [g[key] for g in human_games]
    print(f"{label:10} mean {statistics.mean(values):7.3f}   "
          f"median {statistics.median(values):7.3f}   "
          f"range {min(values):.3f} to {max(values):.3f}")
print("The paper's table for people: F1 0.615, precision 0.467, recall 0.968, "
      "28.3 shots, 8.2 questions")

by_pair = collections.defaultdict(list)
for game in human_games:
    by_pair[game["pair"]].append(game)
asked = [statistics.mean(g["questions"] for g in games) for games in by_pair.values()]
scored = [statistics.mean(g["f1"] for g in games) for games in by_pair.values()]
rho = statistics.correlation(asked, scored, method="ranked")
print(f"Rank correlation of questions asked with F1, across pairs: {rho:.3f}")

figure, axes = new_axes("F1 of the 126 human games", "Games", "F1", size=(8, 4))
axes.hist([g["f1"] for g in human_games], bins=[i / 20 for i in range(4, 21)],
          color="#257de0", edgecolor="white", linewidth=2)
save(figure, "human_f1")

figure, axes = new_axes("Pairs who asked more questions scored higher",
                        "Mean F1", "Mean questions per game", size=(8, 4))
axes.scatter(asked, scored, s=50, color="#257de0", edgecolor="white", linewidth=1)
save(figure, "human_questions")

# %% [markdown]
# ### Computer players on the same 18 boards
#
# Same boards and 40-shot limit as the study, scored the same way. The team's
# players were written for 10x10, so the squares outside the 8x8 board are marked
# as already tried.
#
# It is not a perfectly even match. People could ask questions and saw which ship
# each hit belonged to. Computer players are told when a ship sinks. Monte Carlo,
# Placement Density and the pattern player also use the ship lengths from the
# start. **Monte Carlo, lengths unknown** (defined here) guesses them instead.
#
# The last column of the table is how far people are ahead of each player. If its
# range includes 0, these 18 boards cannot tell the two apart.


# %%
class StudyRandom(RandomPlayer):
    def __init__(self):
        self.order = random.sample(STUDY_CELLS, len(STUDY_CELLS))
        self.tried_positions = set()


def blind_monte_carlo(cpu):
    """The team's Monte Carlo, guessing the lengths of the ships still afloat."""
    true_ships = cpu.remaining_ships
    blocked = to_mask(
        (cpu.tried_positions - cpu.hits) | (cpu.hits - cpu.unresolved_hits)
    )
    possible = [n for n in range(2, 6)
                if any(not mask & blocked for mask, _ in PLACEMENTS[n])]
    if not possible:
        return random.choice(cpu.available_cells())
    totals = [0] * (SIZE * SIZE)
    for _ in range(30):  # 30 guesses of 10 layouts each, 300 in all
        cpu.remaining_ships = {name: random.choice(possible) for name in true_ships}
        counts, _ = monte_carlo_counts(cpu, samples=10, max_attempts=200)
        totals = [a + b for a, b in zip(totals, counts)]
    cpu.remaining_ships = true_ships
    return best_cell(cpu, totals)


def play_study(factory, grid, seed):
    random.seed(seed)
    ships = {n: {(r, c) for r, c in STUDY_CELLS if grid[r][c] == n} for n in (1, 2, 3, 4)}
    player = factory()
    player.tried_positions.update(
        (r, c) for r, c in ALL_CELLS if r >= STUDY_SIZE or c >= STUDY_SIZE
    )
    if hasattr(player, "remaining_ships"):
        player.remaining_ships = {f"ship {n}": len(cells) for n, cells in ships.items()}
    move = getattr(player, "backtrack", player.choose_attack)
    ship_squares = sum(len(cells) for cells in ships.values())
    fired, found, bad = set(), set(), 0

    while len(fired) < SHOT_LIMIT and len(found) < ship_squares:
        try:
            cell = move()
        except Exception:
            cell = None
        if cell not in STUDY_CELLS or cell in fired:
            bad += 1
            cell = random.choice([c for c in STUDY_CELLS if c not in fired])
            player.tried_positions.add(cell)
        fired.add(cell)

        row, column = cell
        number = grid[row][column]
        sunk = False
        if number:
            found.add(cell)
            sunk = ships[number] <= found
        extra = f"ship {number}" if sunk else None
        if isinstance(player, CheckerboardAI) and sunk:
            # Checkerboard reads the sunk ship's length from a board symbol.
            extra = game_env.create_board()
            extra[row][column] = next(
                symbol for symbol, length in game_env.SHIPS.values()
                if length == len(ships[number])
            )
        player.update(row, column, bool(number), sunk, extra)

    return {"shots": len(fired), "bad": bad,
            **score(len(fired), len(found), ship_squares)}


STUDY_PLAYERS = {
    name: StudyRandom if name == "Random" else factory
    for name, factory in PLAYERS.items()
}
STUDY_PLAYERS["Monte Carlo, lengths unknown"] = lambda: CPU(hunt_mode=blind_monte_carlo)

computer = {}  # player -> board -> games
with open(os.devnull, "w") as quiet, contextlib.redirect_stdout(quiet):
    for name, factory in STUDY_PLAYERS.items():
        computer[name] = {
            board_id: [
                play_study(factory, grid, seed * 1000 + int(board_id[1:]))
                for seed in range(STUDY_SEEDS)
            ]
            for board_id, grid in study_boards.items()
        }

everyone = {
    "People": {b: [g for g in human_games if g["board"] == b] for b in study_boards}
}
everyone.update(computer)


def mean_of(boards, key):
    return statistics.mean(g[key] for games in boards.values() for g in games)


def board_f1(name):
    return [statistics.mean(g["f1"] for g in everyone[name][b]) for b in study_boards]


ranking = sorted(everyone, key=lambda name: mean_of(everyone[name], "f1"), reverse=True)
print(f"{'Player':30}{'F1':>7}{'Prec':>7}{'Recall':>8}{'Shots':>7}{'Sank all':>10}"
      f"   People's F1 lead (95% range over boards)")
for name in ranking:
    boards = everyone[name]
    line = (f"{name:30}{mean_of(boards, 'f1'):7.3f}{mean_of(boards, 'precision'):7.3f}"
            f"{mean_of(boards, 'recall'):8.3f}{mean_of(boards, 'shots'):7.1f}"
            f"{100 * mean_of(boards, 'won'):9.1f}%")
    if name != "People":
        gaps = [p - q for p, q in zip(board_f1("People"), board_f1(name))]
        lead = statistics.mean(gaps)
        # 2.11 is the t value for 18 boards
        margin = 2.11 * statistics.stdev(gaps) / len(gaps) ** 0.5
        line += f"   {lead:+.3f} ({lead - margin:+.3f} to {lead + margin:+.3f})"
    print(line)
print("Bad-move games:", {
    name: sum(g["bad"] > 0 for games in boards.values() for g in games)
    for name, boards in computer.items()
})

# %%
figure, axes = new_axes("Mean F1 on the study's 18 boards", "", "F1", size=(9, 4.5))
values = [mean_of(everyone[name], "f1") for name in ranking]
bar_colors = [
    "#666666" if name == "People" else COLORS.get(name, COLORS["Monte Carlo"])
    for name in ranking
]
bars = axes.barh(range(len(ranking)), values, color=bar_colors, height=0.65)
axes.bar_label(bars, fmt="%.3f", padding=4, fontsize=9)
axes.set_yticks(range(len(ranking)), ranking)
axes.invert_yaxis()
axes.set_xlim(0, 0.72)
axes.grid(False)
save(figure, "human_comparison")

best = next(name for name in ranking if name != "People")
people_f1, best_f1 = board_f1("People"), board_f1(best)
order = sorted(range(len(study_boards)), key=lambda i: people_f1[i])
ids = list(study_boards)
figure, axes = new_axes("Which boards were hard?", "Mean F1",
                        "Board (number of ship squares)", size=(11, 4.5))
for values, label, color, marker, nudge in (
    (people_f1, "People", "#666666", "o", -0.12),
    (best_f1, best, COLORS.get(best, COLORS["Monte Carlo"]), "D", 0.12),
):
    # Side by side, so equal scores do not hide each other.
    axes.scatter([x + nudge for x in range(len(order))], [values[i] for i in order],
                 s=45, color=color, marker=marker, label=label)
axes.set_xticks(
    range(len(order)),
    [f"{ids[i]}\n({board_features[ids[i]]['ship_squares']})" for i in order],
    fontsize=8,
)
axes.legend(frameon=False)
save(figure, "human_boards")
