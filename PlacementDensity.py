"""Count legal placements for each remaining ship when choosing a hunt shot."""

from cpu import CPU
from game_env import BOARD_SIZE
from MonteCarlo import PLACEMENTS, best_cell, to_mask


def placement_density_hunt(cpu):
    """Score cells using every placement that avoids known misses and sunk ships."""
    blocked = to_mask(cpu.tried_positions - cpu.unresolved_hits)
    counts = [0] * (BOARD_SIZE * BOARD_SIZE)

    for length in cpu.remaining_ships.values():
        for placement_mask, cell_indices in PLACEMENTS[length]:
            if placement_mask & blocked:
                continue
            for index in cell_indices:
                counts[index] += 1

    return best_cell(cpu, counts)


class PlacementDensityCPU(CPU):
    def __init__(self):
        super().__init__(hunt_mode=placement_density_hunt)
