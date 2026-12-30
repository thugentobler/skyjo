import json
import os
import random
import sys
from collections.abc import Callable
from glob import glob
from pathlib import Path


class Params:
    def __init__(self):
        # weights for draw decision making
        # weight for the count of matching cards
        self.w_count = random.uniform(0, 1)
        # weight for the count of matching columns
        self.w_col_count = random.uniform(0, 1)
        # minimum advantage required to take the top discard
        self.take_ablagestapel_thresh = random.uniform(0, 1)

        # weights for place decision making
        # weight for the gain
        self.w_gain = random.uniform(0, 1)
        # weight for the match
        self.w_match = random.uniform(0, 1)
        # weight for the column bonus
        self.w_col_bonus = random.uniform(0, 1)
        # weight for revealing a card
        self.w_reveal = random.uniform(0, 1)
        # weight for breaking a match
        self.w_breaks_match = random.uniform(0, 1)
        # weight for the gain of the next player
        self.w_gain_next_player = random.uniform(0, 1)
        # weight for creating a pair in a column
        self.w_pair = random.uniform(0, 1)
        # weight for the points removed by a completed column
        self.w_column_points = random.uniform(0, 1)
        # penalty for finishing with an estimated score above an opponent
        self.w_finish_risk = random.uniform(0, 1)
        # weight for adjusting hidden-card expectations using public cards
        self.w_remaining_value = random.uniform(0, 1)
        # penalty for consecutive turns without revealing a card
        self.w_stall = random.uniform(0, 1)

        # weights for turn over decision
        # threshold for discarding a drawn card
        self.discard_thresh = random.uniform(0, 1)
        # weight for the advantage of keeping over discarding and revealing
        self.w_keep_advantage = random.uniform(0, 1)

    def __iter__(self):
        return iter(vars(self))


class Genome:
    fitness: float

    def __init__(self):
        self.params = Params()
        self.fitness = 0.0

    def save(self, filepath: str):
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w") as f:
            json.dump(vars(self.params), f)

    def load(self, filepath: str):
        with open(filepath, "r") as f:
            params_dict = json.load(f)
        # Give older genomes a small incentive to make progress.
        for key in vars(self.params):
            setattr(self.params, key, 0.1 if key == "w_stall" else 0)
        # Update with loaded values
        for key, value in params_dict.items():
            if key in vars(self.params):
                setattr(self.params, key, value)


def load_latest_genome(
    gen: int | None = None, on_load: Callable[[str], None] = print
) -> Genome:

    if getattr(sys, "frozen", False):
        files = glob(str(Path(__file__).parent / "genomes" / "*.json"))
    else:
        files = glob("./genomes/*.json")
    if not files:
        return Genome()

    def get_generation(file):
        # Extract the generation number from the filename
        import re

        match = re.search(r"genome_(\d+)_", file)
        return int(match.group(1)) if match else -1

    if gen is not None:
        files = [f for f in files if get_generation(f) <= gen]

    latest_file = max(files, key=get_generation)
    on_load(f"Loading genome from file: {latest_file}")
    genome = Genome()
    genome.load(latest_file)
    return genome
