import random

from game_env import BOARD_SIZE, SHIPS


# Random firing hunt mode 
def random_hunt(cpu):
    return random.choice(cpu.available_cells())



class CPU:

    # Setting up the hunt mode , The defualt for now is random firing 
    def __init__(self, hunt_mode = random_hunt):
        self.hunt_mode = hunt_mode
        self.reset()

    # Resetting of the board 
    def reset(self):
        self.tried_positions = set()

        self.hits = set()

        self.unresolved_hits = set()

        self.remaining_ships = {
            name: size for name, (symbol, size) in SHIPS.items()
        }        

    # For making sure that the hits are in bounds of the board
    def in_bounds(self, x, y):
        return 0 <= x < BOARD_SIZE and 0 <= y < BOARD_SIZE

    # For checking that a cell isnt fired at yet  
    def is_untried(self, x, y):
        return self.in_bounds(x, y) and (x, y) not in self.tried_positions

    # Show ALL the possible available cells that are in the board
    def available_cells(self):
        return [(x,y )
                for x in range(BOARD_SIZE)
                for y in range(BOARD_SIZE)
                if (x, y) not in self.tried_positions
                 ]

    # Checks the length of the smallest ship still in play 
    def smallest_remaining_ship(self):
        if not self.remaining_ships:
            return 2 
        return min(self.remaining_ships.values())


    # Finds the hits that are allgined together and follows the line
    def run_through(self, x, y, dx, dy):

        run = [(x, y)]

        
        cx, cy = x - dx, y - dy 
        while(cx, cy) in self.unresolved_hits:
            run.insert(0, (cx, cy))
            cx, cy = cx - dx, cy - dy

        cx, cy = x + dx, y + dy 
        while(cx, cy) in self.unresolved_hits:
            run.append((cx, cy))
            cx, cy = cx + dx, cy + dy

        return run 

    # once two or more shots are connected together , then cpu knows to continute firiing there 
    # Returns the cells that are along the ends of those lines 
    def line_targets(self):
        targets = []

        for(x, y) in self.unresolved_hits:
            for dx, dy in [(0, 1), (1,0)]:
                run = self.run_through(x, y, dx, dy)

                if len(run) < 2:
                    continue

                start_x, start_y = run[0]
                end_x, end_y = run[-1]

                before = (start_x - dx, start_y - dy)
                after = (end_x + dx, end_y + dy)

                for cell in (before, after):
                    if self.is_untried(*cell) and cell not in targets: 
                        targets.append(cell)

        return targets


    # When there is a single hit that is done, then the cpu uses this to gather the cells that are around it 
    # above, below, left & right of the cell that was hit 
    def neighbor_targets(self):
        targets = []

        for(x, y) in self.unresolved_hits:
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                cell = (x + dx, y + dy)


                if self.is_untried(*cell) and cell not in targets:
                    targets.append(cell)

        return targets


    # Picks the next cell to fire at , depending on a priority 
    # Starts with htis that allign togehter 
    # Continues with hits single hits 
    # Then if neither of those, it goes back to whatever hunt mode it was on 
    def choose_attack(self):
        if not self.available_cells():
            return None

        attack = None

        if self.unresolved_hits:
            targets = self.line_targets()

            if not targets:
                targets = self.neighbor_targets()

            if targets:
                attack = random.choice(targets)

        if attack is None:
            attack = self.hunt_mode(self)

        self.tried_positions.add(attack)
       
        return attack

    # Updates after ever shot 
    # Added in ship , so that when marking sunk it will know what ship was sunk 
    def update(self, x, y, hit, sunk, ship = None):
        self.tried_positions.add((x, y))

        if not hit: 
            return 

        self.hits.add((x, y))
        self.unresolved_hits.add((x, y))

        if sunk: 
            self.mark_sunk(x, y, ship)

    # Removes a ship from unresolved hits once that shit is sunk 
    # This is especially needed for the case when there are ships touchign together
    #     
    def mark_sunk(self, x, y, ship):
        size = self.remaining_ships.pop(ship, None) if ship else None 

        runs = [
            self.run_through(x, y, 0, 1), 
            self.run_through(x, y, 1, 0)
        ]

        ship_cells = None

        if size is not None: 
            for run in runs: 
                if len(run) == size:
                    ship_cells = run 
                    break


            if ship_cells is None: 
                for run in runs: 
                    if len(run) > size:
                        index = run.index((x, y))
                        start = max(0, min(index, len(run) - size))
                        ship_cells = run[start:start + size]
                        break

        if ship_cells is None: 
            ship_cells = max(runs, key = len)

        for cell in ship_cells: 
            self.unresolved_hits.discard(cell)
