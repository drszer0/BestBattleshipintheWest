import random

from game_env import BOARD_SIZE, EMPTY_SYMBOL, MISS_SYMBOL, SHIPS

class CheckerboardAI:
    def __init__(self):
        self.last_hit = None
        self.target_mode = False
        self.tried_positions = set()
        self.hits = []
        self.last_hit_sunk = False
        self.shipSize = 0


    def get_ship_name(self, symbol):
        for ship_name, (ship_symbol, size) in SHIPS.items():
            if ship_symbol == symbol:
                return ship_name

        return "Unknown ship"
    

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
                    self.last_hit_sunk = False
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
                    self.last_hit_sunk = False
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
                    self.last_hit_sunk = False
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
                self.last_hit_sunk = False
                return algo_x, algo_y
            
            elif (
                algo_x == 10
                and algo_y == 1
            ):
                attack = (-2, -2)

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


    def backtrack(self):

            if (self.last_hit_sunk == True and len(self.hits) == self.shipSize):
                for i in range (0, self.shipSize):
                    self.hits.pop()
                self.last_hit_sunk = False
                self.shipSize = 0
                return self.choose_attack()
            
    
            print("check hitlist length")
            print("histlist length = ", len(self.hits))
            if (len(self.hits) > 0):
                x, y = self.hits[-1]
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
                        self.last_hit_sunk = False
                        return target_x, target_y

                self.shipSize = 0
                self.last_hit_sunk = False
                self.hits.pop()
                return self.backtrack()
            else:
                print("go to choose_attack")
                return self.choose_attack()
            
    def update(self, x, y, hit, sunk, board):

        if sunk:
            hitCoord = (x, y)
            self.hits.append(hitCoord)
            self.last_hit = None
            self.target_mode = False
            self.last_hit_sunk = True
            self.shipSize = SHIPS[self.get_ship_name(board[x][y])][1]
    
        elif hit:
            hitCoord = (x, y)
            self.hits.append(hitCoord)
            self.last_hit = (x, y)
            self.target_mode = True
    
    def reset(self):
        self.last_hit = None
        self.target_mode = False
        self.tried_positions.clear()
         
         

    
