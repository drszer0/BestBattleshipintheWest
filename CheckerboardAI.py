import random

from game_env import BOARD_SIZE, SHIPS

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
    

    #Called after backtrack() if there are no recorded hits (besides sunk ships)
    #Base attacks for Checkerboard Algorithm

    def choose_attack(self):
        startPos_x = 0
        startPos_y = 1
        algo_x = startPos_x
        algo_y = startPos_y
        attack = (-1, -1)

        #FIRST MOVE
        if not self.tried_positions:
            attack = algo_x, algo_y
            self.tried_positions.add(attack)
            return attack

    #While loop so the algo continues to look for the next move if, for example, its current move
    #is in the middle of a bunch of hits and misses
        while (attack == (-1, -1)):
            algo_x += 1
            algo_y += 1

            #FOR TOP RIGHT HALF OF BOARD
            #When algo goes as far as it can on current diagonal, it starts back at top row, two spaces to the right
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

            #ONCE TOP RIGHT HALF IS FILLED
            #If current position is the first row, new starting position is moved to (1,0) due to the corner
            elif (
                (algo_x >= BOARD_SIZE
                or algo_y >= BOARD_SIZE)
                and startPos_x == 0
            ):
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

            #For every row after the second, the new starting position is in the first column, 
            #2 spaces down from previous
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
            
            #Basic checkerboard movement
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

            #If CPU gets to the last space (9,0) and hasn't sunk all the ships, the While loop
            #is terminated so CPU can fire randomly if needed
            elif (
                algo_x == 10
                and algo_y == 1
            ):
                attack = (-2, -2)

        #Random firing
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


    #First step of attack move
    def backtrack(self):
            print("hitlist length = ", len(self.hits))
            #Checks if the last hit sunk a ship and if the number of hits so far
            #is the same as the length of the ship that was sunk
            #If so, Stack of recorded hits is emptied and choose_attack is called
            if (self.last_hit_sunk == True and len(self.hits) <= self.shipSize):
                for i in range (0, self.shipSize):
                    self.hits.pop()
                    if (len(self.hits) == 0):
                        self.last_hit_sunk = False
                        self.shipSize = 0
                        return self.choose_attack()

            #If a hit is recorded, each square around it is checked until another hit
            #If no available hits, most recent is popped from stack and Algo checks
            #the squares around the prvious hit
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

            #If no more hits in Stack, base attack is done
            else:
                print("go to choose_attack")
                return self.choose_attack()

    #Hit is pushed to stack and if ship was sunk, its length is recorded for backtrack()
    # "Sunk" send algo back to hunting
    # "Hit" sends algo into targetting        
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
         
         

    
