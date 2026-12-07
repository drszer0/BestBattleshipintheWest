import random

BOARD_SIZE = 10

EMPTY_SYMBOL = "~"
HIT_SYMBOL = "X"
MISS_SYMBOL = "O"

SHIPS = {
    "Carrier": ("C", 5),
    "Battleship": ("B", 4),
    "Cruiser": ("R", 3),
    "Submarine": ("S", 3),
    "Destroyer": ("D", 2)
}


def create_board():
    return [
        [EMPTY_SYMBOL for _ in range(BOARD_SIZE)]
        for _ in range(BOARD_SIZE)
    ]


def get_ship_cells(x, y, size, orientation):
    cells = []

    for i in range(size):
        if orientation == "H":
            cells.append((x, y + i))
        else:
            cells.append((x + i, y))

    return cells


def is_valid_placement(board, x, y, size, orientation):
    if orientation not in ["H", "V"]:
        return False

    cells = get_ship_cells(x, y, size, orientation)

    for row, column in cells:
        if not (0 <= row < BOARD_SIZE):
            return False

        if not (0 <= column < BOARD_SIZE):
            return False

        if board[row][column] != EMPTY_SYMBOL:
            return False

    return True


def place_ship(board, x, y, symbol, size, orientation):
    cells = get_ship_cells(x, y, size, orientation)

    for row, column in cells:
        board[row][column] = symbol


def place_random_ships(board):
    for ship_name, (symbol, size) in SHIPS.items():
        while True:
            x = random.randint(0, BOARD_SIZE - 1)
            y = random.randint(0, BOARD_SIZE - 1)
            orientation = random.choice(["H", "V"])

            if is_valid_placement(
                board, x, y, size, orientation
            ):
                place_ship(
                    board, x, y, symbol, size, orientation
                )
                break


def is_ship_sunk(board, attacks, symbol):
    for row in range(BOARD_SIZE):
        for column in range(BOARD_SIZE):
            if board[row][column] == symbol:
                if attacks[row][column] != HIT_SYMBOL:
                    return False

    return True


def get_ship_name(symbol):
    for ship_name, (ship_symbol, size) in SHIPS.items():
        if ship_symbol == symbol:
            return ship_name

    return "Unknown ship"


def all_ships_sunk(board, attacks):
    for ship_name, (symbol, size) in SHIPS.items():
        if not is_ship_sunk(board, attacks, symbol):
            return False

    return True


def attack(board, attacks, x, y):
    
    if not (0 <= x < BOARD_SIZE and 0 <= y < BOARD_SIZE):
        raise ValueError("Attack coordinates are out of bounds.")

    if attacks[x][y] != EMPTY_SYMBOL:
        raise ValueError("Position already attacked.")

    if board[x][y] != EMPTY_SYMBOL:
        symbol = board[x][y]
        attacks[x][y] = HIT_SYMBOL

        return {
            "hit": True,
            "sunk": is_ship_sunk(board, attacks, symbol),
            "ship": get_ship_name(symbol)
        }

    attacks[x][y] = MISS_SYMBOL

    return {
        "hit": False,
        "sunk": False,
        "ship": None
    }