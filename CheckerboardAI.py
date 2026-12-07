import random

from game_env import BOARD_SIZE

class CheckerboardAI:
    def __init__(self):
        self.last_hit = None
        self.target_mode = False
        self.tried_positions = set()

    def choose_attack(self):

        startPos_x = 0
        startPos_y = 1
        algo_x = startPos_x
        algo_y = startPos_y
        attack = (-1, -1)

        if not self.tried_positions:
            attack = algo_x, algo_y
            self.tried_positions.add(attack)
            return attack

    #HAS A HIT
        if self.target_mode and (self.last_hit is not None):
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

    #NO HIT
        while (attack == (-1, -1)):
            algo_x += 1
            algo_y += 1

            if (
                (algo_x >= BOARD_SIZE
                or algo_y >= BOARD_SIZE)
                and not startPos_y + 2 >= BOARD_SIZE
            ):
                print("startPos_y + 2 = ", (startPos_y + 2))
                startPos_y = startPos_y + 2
                algo_x = startPos_x
                algo_y = startPos_y

                if (
                    (algo_x, algo_y)
                    not in self.tried_positions
                ):
                    self.tried_positions.add(
                        (algo_x, algo_y)
                    )

                    return algo_x, algo_y
    
            elif (
                (algo_x >= BOARD_SIZE
                or algo_y >= BOARD_SIZE)
                and startPos_x == 0
            ):
                print("Onto second row")
                startPos_x = startPos_x + 1
                algo_x = startPos_x
                algo_y = 0

                if (
                    (algo_x, algo_y)
                    not in self.tried_positions
                ):
                    self.tried_positions.add(
                        (algo_x, algo_y)
                    )
            
                    return algo_x, algo_y
            elif (
                (algo_x >= BOARD_SIZE
                or algo_y >= BOARD_SIZE)
                and startPos_x > 0
            ):
                print("Passed second row")
    
                startPos_x = startPos_x + 2
                algo_x = startPos_x
                algo_y = 0

                if (
                    (algo_x, algo_y)
                    not in self.tried_positions
                ):
                    self.tried_positions.add(
                        (algo_x, algo_y)
                    )
            
                    return algo_x, algo_y

            elif (
                0 <= algo_x < BOARD_SIZE
                and 0 <= algo_y < BOARD_SIZE
                and (algo_x, algo_y)
                not in self.tried_positions
            ):
                self.tried_positions.add(
                    (algo_x, algo_y)
                )
        
                return algo_x, algo_y
            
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
         
         

    
