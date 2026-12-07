

import time

from game_env import (
    BOARD_SIZE,
    EMPTY_SYMBOL,
    SHIPS,
    create_board,
    is_valid_placement,
    place_ship,
    place_random_ships,
    all_ships_sunk,
    attack
)

from CheckerboardAI import CheckerboardAI


def print_board(board, attacks=None, hide_ships=False):
    print("   " + " ".join(f"{i:2}" for i in range(BOARD_SIZE)))

    for row in range(BOARD_SIZE):
        displayed_row = []

        for column in range(BOARD_SIZE):
            cell = board[row][column]

            if attacks is not None:
                if attacks[row][column] != EMPTY_SYMBOL:
                    cell = attacks[row][column]
                elif hide_ships:
                    cell = EMPTY_SYMBOL

            elif hide_ships and cell != EMPTY_SYMBOL:
                cell = EMPTY_SYMBOL

            displayed_row.append(f"{cell:2}")

        print(f"{row:2} " + " ".join(displayed_row))


def place_player_ships(board):
    print("Place your ships using coordinates from 0 to 9.")

    for ship_name, (symbol, size) in SHIPS.items():

        while True:
            print("\nYour current board:")
            print_board(board)

            print(f"\nPlace your {ship_name} ({size} cells).")

            try:
                x, y = map(
                    int,
                    input(
                        "Enter starting coordinates (row column): "
                    ).split()
                )

                orientation = input(
                    "Enter orientation (H/V): "
                ).upper()

                if is_valid_placement(
                    board, x, y, size, orientation
                ):
                    place_ship(
                        board, x, y, symbol, size, orientation
                    )
                    break

                print("Invalid placement. Try again.")

            except ValueError:
                print("Please enter valid coordinates.")


def player_attack(ai_board, player_guesses):

    while True:
        print("\nYour view of the enemy board:")

        print_board(
            ai_board,
            attacks=player_guesses,
            hide_ships=True
        )

        try:
            x, y = map(
                int,
                input(
                    "\nEnter attack coordinates (row column): "
                ).split()
            )

            result = attack(
                ai_board,
                player_guesses,
                x,
                y
            )

            break

        except ValueError as error:
            print(f"Invalid attack: {error}")

    if result["hit"]:
        print("Hit!")

        if result["sunk"]:
            print(
                f"You sank the enemy's {result['ship']}!"
            )

    else:
        print("Miss.")


def cpu_attack(player_board, cpu_attacks, cpu):

    print("Backtracking")
    position = cpu.backtrack()

    if position is None:
        return

    x, y = position

    print(f"\nThe CPU attacks ({x}, {y}).")

    result = attack(
        player_board,
        cpu_attacks,
        x,
        y
    )

    cpu.update(
        x,
        y,
        result["hit"],
        result["sunk"], player_board
    )

    if result["hit"]:
        print("The CPU hit your ship!")

        if result["sunk"]:
            print(
                f"The CPU sank your {result['ship']}!"
            )

    else:
        print("The CPU missed.")


def play_game():

    player_board = create_board()
    ai_board = create_board()

    player_guesses = create_board()
    cpu_attacks = create_board()

    cpu = CheckerboardAI()

    place_player_ships(player_board)
    place_random_ships(ai_board)

    print("\nAll ships have been placed!")
    print("The game begins!")

    while True:

        print("\n" + "=" * 50)

        print("YOUR BOARD")
        print_board(
            player_board,
            attacks=cpu_attacks
        )

        # PLAYER TURN
        print("\nYOUR TURN")

        player_attack(
            ai_board,
            player_guesses
        )

        if all_ships_sunk(ai_board, player_guesses):
            print("\nYou sank every enemy ship!")
            print("You win!")
            break

        time.sleep(1)

        # CPU TURN
        print("\nCPU'S TURN")

        cpu_attack(
            player_board,
            cpu_attacks,
            cpu
        )

        if all_ships_sunk(player_board, cpu_attacks):
            print("\nThe CPU sank all your ships!")
            print("The CPU wins!")
            break

        time.sleep(1)


if __name__ == "__main__":
    play_game()