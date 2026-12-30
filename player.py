import numpy as np
from numpy.typing import NDArray

from game_elements import Card
from genome import Genome
from grid import Grid


class Player:
    def __init__(self, name: str, genome: Genome | None = None):
        self.name = name
        self.grid = Grid()
        self.genome = genome if genome is not None else Genome()
        self.has_score_doubled = False
        self.stalled_turns = 0
        self.is_user = False

    def fill_grid(self, initial_cards: list[Card]):
        self.grid.fill_grid(initial_cards)

    def display(self) -> str:
        return f"{self.name}\n{self.grid.display()}"

    def grid_view(self) -> NDArray[np.float64]:
        return self.grid._values(False)

    def total_score(self) -> int:
        score = self.grid.total_score()
        if self.has_score_doubled:
            score *= 2
        return score


class UserPlayer(Player):
    def __init__(self, name: str, genome: Genome | None = None):
        super().__init__(name, genome)
        self.is_user = True


class BaselinePlayer(Player):
    pass
