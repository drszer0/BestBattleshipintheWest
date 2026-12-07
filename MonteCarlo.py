import random 

from game_env import BOARD_SIZE, SHIPS, get_ship_name
from cpu import CPU, random_hunt

# Gives ever cell on the board its own number couting from 0 
def cell_index(x, y):
    return x * BOARD_SIZE + y

# bitmask used for when chcecking two ships 
# This makes sure that two ships don't overlap
def to_mask(cells):
    mask = 0 
    for x, y in cells: 
        mask |= 1 << cell_index(x, y)
    return mask 

# Building of all possible placements that could be made for the ships, vertical & horizotal 
# The  returned placements dict shows the size of the ship then its bitmask & 
def build_placements():
    placements = {}

    for size in {size for (symbol, size) in SHIPS.values()}:
        spots = []

        for x in range(BOARD_SIZE):
            for y in range(BOARD_SIZE):

                for dx, dy in [(0,1), (1,0)]:
                    cells = [(x + dx * i, y + dy * i) for i in range(size)]

                    if all(0 <= cx < BOARD_SIZE and 0 <= cy < BOARD_SIZE for cx, cy in cells):
                        indexes = [cell_index(cx, cy) for cx, cy in cells]
                        mask = 0
                        for i in indexes: 
                            mask |= 1 << i 
                        spots.append((mask, indexes))
        placements[size] = spots

    return placements

#Building of the palcements 
PLACEMENTS = build_placements()

# This counts how many times a ship appears in a cell 
# Have it set to 300 fitting in a cell to collect & 6000 so that it doesnt go on forever 
def monte_carlo_counts(cpu, samples = 300, max_attempts = 6000):
    
    misses = cpu.tried_positions - cpu.hits

    # Hits that have been done on cells and those cells are no longer unresolved 
    sunk_cells = cpu.hits - cpu.unresolved_hits

    # Make sure that any ship cannot be on a miss or one of the cells alr hit 
    blocked = to_mask(misses | sunk_cells)

    # Any hits that are not resolved , are then required to be used up by the ships in the fleet 
    required = to_mask(cpu.unresolved_hits)

    # The sizes of the ships that are remanining
    # Makes sure that no ships that are sunk are placed 
    sizes = list(cpu.remaining_ships.values())


    # The options that actually make sense, aka leaving out all the impossible ones 
    options = {}
    for size in set(sizes):
        options[size] = [spot for spot in PLACEMENTS[size] if not spot[0] & blocked]


    counts = [0] * (BOARD_SIZE * BOARD_SIZE) # Counter for the cells 
    accepted = 0 # Accepted placements 
    attempts = 0 # how many fleet placements were tried 

    
    while accepted < samples and attempts < max_attempts:
        attempts += 1 

        occupied = 0 
        chosen = [] # the cells that have alr been picked during this placement of ships 
        fits = True 

        #for placing ships in a random spots 
        # checks for unallowed spots and if any required hits are not counted for in the fleet 
        for size in sizes: 
            mask, indexes = random.choice(options[size])

            if mask & occupied: 
                fits = False 
                break

            occupied |= mask 
            chosen.append(indexes)

        if not fits: 
            continue

        if occupied & required != required: 
            continue 

        accepted += 1
        for indexes in chosen: 
            for i in indexes:
                counts[i] += 1

    return counts, accepted

# The best cell that is untried so far, aka the one with the highest count 
# in case there are cells that have the same count , then it just chooses one from those at random 
def best_cell(cpu, counts):
    best_score = -1
    best_cells = []

    for x, y in cpu.available_cells():
        score = counts[cell_index(x, y)]


        if score > best_score: 
            best_score = score
            best_cells = [(x, y)]
        elif score == best_score:
            best_cells.append((x, y))

    return random.choice(best_cells)

# This makes the monte carlo compatile with main without changing anything else 
# else this things crashes 
class Compatible:

    def backtrack(self):
        return self.choose_attack()

    # if main passes the baord, then we look up the name of the ship that was hit in the cell , then we update cpu.py's update()
    def update(self, x, y, hit, sunk, ship = None):
        if isinstance(ship, list):
            board = ship
            ship = get_ship_name(board[x][y]) if hit else None

        super().update(x, y, hit, sunk , ship)


# This is the hunt mode that is called 
def monte_carlo_hunt(cpu, samples = 300):
    counts, accepted = monte_carlo_counts(cpu, samples)

    if accepted == 0:
        return random_hunt(cpu)
    return best_cell(cpu, counts)


# This is what the CPU uses 
#In this case Monte Carlo is what is used when hunting for a shot 
# Then after a hit is done, hunt and target then takes over until the ship is sunken
# This can be changed tho so that the monte carlo is being used the entire time even after a hit is taken
class MonteCarloCPU(Compatible, CPU):
    def __init__(self):
        CPU.__init__(self, hunt_mode = monte_carlo_hunt)