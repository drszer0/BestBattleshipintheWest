"use strict";

// The Python server owns the game. This file draws its state and sends clicks.

const $ = (id) => document.getElementById(id);
const ENEMY_DELAY_MS = 700;

let state = null;
let selected = null;      // id of the ship being placed
let orientation = "H";
let hovered = null;       // [row, column] under the pointer on your board
let busy = false;         // a request or the enemy's turn is in flight
let gameNumber = 0;       // bumps on New game so old timers stop

const square = (row, column) => String.fromCharCode(65 + column) + (row + 1);

// Relative addresses keep this working behind Colab's port proxy.
async function api(path, body) {
  const response = await fetch(`api/${path}`, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

async function act(path, body) {
  if (busy) return false;
  busy = true;
  try {
    state = await api(path, body);
    render();
    return true;
  } catch (error) {
    showError(error);
    return false;
  } finally {
    busy = false;
  }
}

function showError(error) {
  const message = $("message");
  message.textContent = error instanceof TypeError
    ? "Can't reach the game server. Is it still running?"
    : error.message;
  message.classList.add("error");
}

// ---------- Boards ----------

function buildBoard(element, size, onCell) {
  if (element.dataset.size === String(size)) return;
  element.dataset.size = size;
  element.replaceChildren();
  element.style.gridTemplateColumns = `1.4rem repeat(${size}, minmax(0, 1fr))`;

  const label = (text) => {
    const span = document.createElement("span");
    span.className = "label";
    span.textContent = text;
    return span;
  };
  element.append(label(""));
  for (let c = 0; c < size; c++) element.append(label(String.fromCharCode(65 + c)));

  for (let r = 0; r < size; r++) {
    const row = document.createElement("div");
    row.setAttribute("role", "row");
    row.append(label(r + 1));
    for (let c = 0; c < size; c++) {
      const cell = document.createElement("button");
      cell.type = "button";
      cell.dataset.row = r;
      cell.dataset.column = c;
      cell.tabIndex = r === 0 && c === 0 ? 0 : -1;
      cell.addEventListener("click", () => onCell(r, c));
      cell.addEventListener("keydown", (event) => moveFocus(event, element, r, c));
      cell.addEventListener("focus", () => {
        element.querySelector('[tabindex="0"]').tabIndex = -1;
        cell.tabIndex = 0;
      });
      row.append(cell);
    }
    element.append(row);
  }
}

const cellAt = (board, r, c) =>
  board.querySelector(`[data-row="${r}"][data-column="${c}"]`);

function moveFocus(event, board, r, c) {
  const steps = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
  const step = steps[event.key];
  if (!step) return;
  event.preventDefault();
  cellAt(board, r + step[0], c + step[1])?.focus();
}

function paintBoard(board, grid, lastShot, disabled) {
  grid.forEach((cells, r) => cells.forEach((kind, c) => {
    const cell = cellAt(board, r, c);
    const isLast = lastShot && lastShot.row === r && lastShot.column === c;
    cell.className = `cell ${kind}${isLast ? " last" : ""}`;
    cell.setAttribute("aria-label", `${square(r, c)}, ${kind}`);
    cell.setAttribute("aria-disabled", String(disabled(kind)));
  }));
}

// ---------- Placement ----------

function shipCells(r, c, length) {
  return Array.from({ length }, (_, i) =>
    orientation === "H" ? [r, c + i] : [r + i, c]);
}

function paintPreview() {
  const board = $("player-board");
  board.querySelectorAll(".preview-ok, .preview-bad").forEach((cell) =>
    cell.classList.remove("preview-ok", "preview-bad"));
  if (!state || state.phase !== "placing" || !hovered || !selected) return;

  const ship = state.playerFleet.find((s) => s.id === selected);
  const cells = shipCells(hovered[0], hovered[1], ship.length);
  const own = new Set(ship.cells.map(String));
  const fits = cells.every(([r, c]) =>
    r < state.size && c < state.size &&
    (state.playerBoard[r][c] === "water" || own.has(String([r, c]))));
  cells.forEach(([r, c]) =>
    cellAt(board, r, c)?.classList.add(fits ? "preview-ok" : "preview-bad"));
}

async function onPlayerCell(r, c) {
  if (state.phase !== "placing") return;

  // Clicking a ship that is already down picks it up.
  const here = state.playerFleet.find((s) =>
    s.cells.some(([row, column]) => row === r && column === c));
  if (here) {
    selected = here.id;
    await act("remove", { ship: here.id });
    return;
  }
  if (!selected) return;
  if (await act("place", { ship: selected, row: r, column: c, orientation })) {
    // Move on to the next ship that still needs a spot.
    selected = state.playerFleet.find((s) => !s.placed)?.id ?? null;
    renderTray();
    paintPreview();
  }
}

function rotate() {
  orientation = orientation === "H" ? "V" : "H";
  renderTray();
  paintPreview();
}

function renderTray() {
  const unplaced = state.playerFleet.find((s) => !s.placed);
  if (!selected && unplaced) selected = unplaced.id;

  $("ship-tray").replaceChildren(...state.playerFleet.map((ship) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = `${ship.name} (${ship.length})${ship.placed ? " ✓" : ""}`;
    button.classList.toggle("placed", ship.placed);
    button.setAttribute("aria-pressed", String(ship.id === selected));
    button.addEventListener("click", () => { selected = ship.id; renderTray(); });
    return button;
  }));
  $("rotate").textContent =
    `Rotate (R): ${orientation === "H" ? "across ↔" : "down ↕"}`;
  $("start").disabled = Boolean(unplaced);
}

// ---------- Play ----------

async function onEnemyCell(r, c) {
  if (state.phase !== "playing" || state.turn !== "player") return;
  if (state.enemyBoard[r][c] !== "water") return;
  if (await act("fire", { row: r, column: c })) enemyTurn();
}

async function enemyTurn() {
  if (state.phase !== "playing" || state.turn !== "enemy") return;
  const game = gameNumber;
  busy = true;
  await new Promise((resolve) => setTimeout(resolve, ENEMY_DELAY_MS));
  if (game !== gameNumber) return;
  busy = false;
  await act("enemy", {});
}

// ---------- Drawing ----------

function describe(entry) {
  const who = entry.by === "player" ? "You" : "Enemy";
  let result = entry.hit ? "hit!" : "miss.";
  if (entry.sunk) {
    result = `hit and sank ${entry.by === "player" ? "their" : "your"} ${entry.sunk}!`;
  }
  return `${who} fired at ${square(entry.row, entry.column)}: ${result}`;
}

function statusText() {
  if (state.phase === "placing") {
    return state.playerFleet.every((s) => s.placed)
      ? "All ships are in position. Start the showdown when ready."
      : "Round up your fleet: click your board to place each ship. Click a ship to move it.";
  }
  const recent = state.log.slice(-2).map(describe).join(" ");
  if (state.phase === "over") return recent;
  if (state.turn === "enemy") return `${recent} The enemy takes aim…`;
  return recent ? `${recent} Your shot.` : "Showdown! Pick a square in enemy waters.";
}

function renderFleet(list, fleet) {
  list.replaceChildren(...fleet.map((ship) => {
    const item = document.createElement("li");
    item.classList.toggle("sunk", ship.sunk);
    const pips = document.createElement("span");
    pips.className = "pips";
    pips.textContent = "■".repeat(ship.length);
    item.append(`${ship.name} `, pips);
    if (ship.sunk) item.setAttribute("aria-label", `${ship.name}, sunk`);
    return item;
  }));
}

function renderStats() {
  $("stats").replaceChildren(...[["You", "player"], ["Enemy", "enemy"]].map(([name, key]) => {
    const { shots, hits } = state.stats[key];
    const row = document.createElement("tr");
    const head = document.createElement("th");
    head.textContent = name;
    row.append(head);
    for (const value of [shots, hits, shots ? `${Math.round(100 * hits / shots)}%` : "–"]) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    return row;
  }));
}

function render() {
  const placing = state.phase === "placing";
  const yourTurn = state.phase === "playing" && state.turn === "player";

  buildBoard($("player-board"), state.size, onPlayerCell);
  buildBoard($("enemy-board"), state.size, onEnemyCell);
  const last = (by) => state.log.findLast((entry) => entry.by === by);
  paintBoard($("player-board"), state.playerBoard, last("enemy"), () => !placing);
  paintBoard($("enemy-board"), state.enemyBoard, last("player"),
    (kind) => !yourTurn || kind !== "water");

  $("message").textContent = statusText();
  $("message").classList.remove("error");
  $("placement").hidden = !placing;
  if (placing) renderTray();
  paintPreview();

  $("player-panel").classList.toggle("active", placing || (state.phase === "playing" && !yourTurn));
  $("enemy-panel").classList.toggle("active", yourTurn);
  renderFleet($("player-fleet"), state.playerFleet);
  renderFleet($("enemy-fleet"), state.enemyFleet);
  renderStats();
  $("log").replaceChildren(...state.log.toReversed().map((entry) => {
    const item = document.createElement("li");
    item.textContent = describe(entry);
    return item;
  }));

  if (state.phase === "over") showResult();
  else if ($("game-over").open) $("game-over").close();
}

function showResult() {
  const won = state.winner === "player";
  const { shots, hits } = state.stats[state.winner];
  $("result-title").textContent = won ? "You win, partner!" : "Outgunned!";
  $("result-detail").textContent = won
    ? `You sank the whole enemy fleet with ${shots} shots and ${hits} hits.`
    : `The enemy sank your fleet in ${shots} shots. Their ships are now revealed.`;
  if (!$("game-over").open) $("game-over").showModal();
}

async function newGame() {
  gameNumber++;
  busy = false;
  selected = null;
  orientation = "H";
  hovered = null;
  await act("new", { mode: $("mode").value, strategy: $("strategy").value });
}

// ---------- Start up ----------

$("new-game").addEventListener("submit", (event) => { event.preventDefault(); newGame(); });
$("rotate").addEventListener("click", rotate);
$("randomize").addEventListener("click", () => { selected = null; act("randomize", {}); });
$("clear").addEventListener("click", () => { selected = null; act("clear", {}); });
$("start").addEventListener("click", () => act("start", {}));
$("again").addEventListener("click", newGame);
$("close").addEventListener("click", () => $("game-over").close());

document.addEventListener("keydown", (event) => {
  if (event.key.toLowerCase() === "r" && !event.ctrlKey && !event.metaKey &&
      state?.phase === "placing") {
    rotate();
  }
});

const playerBoard = $("player-board");
const track = (event) => {
  const cell = event.target.closest(".cell");
  hovered = cell ? [Number(cell.dataset.row), Number(cell.dataset.column)] : null;
  paintPreview();
};
playerBoard.addEventListener("pointerover", track);
playerBoard.addEventListener("focusin", track);
playerBoard.addEventListener("pointerleave", () => { hovered = null; paintPreview(); });

(async function load() {
  try {
    state = await api("state");
  } catch (error) {
    showError(error);
    return;
  }
  $("strategy").replaceChildren(...state.strategies.map((s) => new Option(s.label, s.id)));
  $("strategy").value = state.strategy;
  $("mode").value = state.mode;
  render();
  enemyTurn();  // in case the page was reloaded during the enemy's turn
})();
