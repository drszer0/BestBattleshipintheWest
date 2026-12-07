import random

from game_env import BOARD_SIZE


class CPU:
    def __init__(self):
        self.last_hit = None
        self.target_mode = False
        self.tried_positions = set()

    def choose_attack(self):

        # TARGET MODE
        if self.target_mode and self.last_hit is not None:
            x, y = self.last_hit

            possible_targets = [
                (x - 1, y),
                (x + 1, y),
                (x, y - 1),
                (x, y + 1)
            ]

            random.shuffle(possible_targets)

            for target_x, target_y in possible_targets:
                if (
                    0 <= target_x < BOARD_SIZE
                    and 0 <= target_y < BOARD_SIZE
                    and (target_x, target_y)
                    not in self.tried_positions
                ):
                    self.tried_positions.add(
                        (target_x, target_y)
                    )

                    return target_x, target_y

        # HUNT MODE
        available = [
            (x, y)
            for x in range(BOARD_SIZE)
            for y in range(BOARD_SIZE)
            if (x, y) not in self.tried_positions
        ]

        if not available:
            return None

        attack = random.choice(available)

        self.tried_positions.add(attack)

        return attack

    def update(self, x, y, hit, sunk):

        if sunk:
            self.last_hit = None
            self.target_mode = False

        elif hit:
            self.last_hit = (x, y)
            self.target_mode = True

    def reset(self):
        self.last_hit = None
        self.target_mode = False
        self.tried_positions.clear()