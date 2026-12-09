"""Play Battleship against the trained reinforcement-learning agent."""

from sb3_contrib import MaskablePPO

from game_env import (
    BOARD_SIZE,
    EMPTY_SYMBOL,
    SHIPS,
    all_ships_sunk,
    attack,
    create_board,
    get_ship_name,
    place_random_ships,
)
from main import place_player_ships, print_board, player_attack
from rl_env import BattleshipEnv


def update_sunk_cells(board, ship_name, sunk_cells):
    """Record the cells of a ship after the model learns it was sunk."""
    for row in range(BOARD_SIZE):
        for column in range(BOARD_SIZE):
            symbol = board[row][column]
            if symbol != EMPTY_SYMBOL and get_ship_name(symbol) == ship_name:
                sunk_cells.add((row, column))


def cpu_turn(model, player_board, cpu_attacks, observer, sunk_cells):
    """Let the trained model choose and perform one attack."""
    observer.attacks = cpu_attacks
    observer.sunk_cells = sunk_cells

    observation = observer._observation()
    action, _ = model.predict(
        observation,
        action_masks=observer.action_masks(),
        deterministic=True,
    )

    row, column = divmod(int(action), BOARD_SIZE)
    result = attack(player_board, cpu_attacks, row, column)

    if result["sunk"]:
        update_sunk_cells(player_board, result["ship"], sunk_cells)

    print(f"\nThe RL agent attacks ({row}, {column}).")
    if result["hit"]:
        print("The RL agent hit your ship!")
        if result["sunk"]:
            print(f"The RL agent sank your {result['ship']}!")
    else:
        print("The RL agent missed.")


def play():
    model = MaskablePPO.load("battleship_ppo")

    player_board = create_board()
    enemy_board = create_board()
    player_guesses = create_board()
    cpu_attacks = create_board()
    cpu_sunk_cells = set()

    place_player_ships(player_board)
    place_random_ships(enemy_board)

    # Used only for converting the CPU's attack history into the model's
    # observation format. Its hidden board is not used during this game.
    observer = BattleshipEnv()

    while True:
        print("\n" + "=" * 50)
        print("YOUR BOARD")
        print_board(player_board, attacks=cpu_attacks)

        print("\nYOUR TURN")
        player_attack(enemy_board, player_guesses)

        if all_ships_sunk(enemy_board, player_guesses):
            print("\nYou defeated the RL agent!")
            break

        print("\nRL AGENT'S TURN")
        cpu_turn(model, player_board, cpu_attacks, observer, cpu_sunk_cells)

        if all_ships_sunk(player_board, cpu_attacks):
            print("\nThe RL agent defeated you.")
            break


if __name__ == "__main__":
    play()
