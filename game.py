import glob
import os
from dataclasses import dataclass
from enum import Enum
from random import randint

import config
from game_elements import Ablagestapel, Deck
from genome import Genome
from player import Player, UserPlayer


class Phase(Enum):
    SETUP = 0
    CHOOSE_PILE = 1
    KEEP_OR_DISCARD = 2
    CHOOSE_POSITION = 3
    CHOOSE_FACE_DOWN_CARD = 4
    END_TURN = 5
    FINAL_SCORE = 6


class Action(Enum):
    DRAW_FROM_DECK = 0
    DRAW_FROM_DISCARD = 1
    PLACE_CARD = 2
    DISCARD_CARD = 3


@dataclass
class Request:
    player: int
    phase: Phase
    options: list[Action]

@dataclass
class Event:
    phase: Phase
    data: dict


class Game:
    winner: Player | None = None
    current_player: Player | None = None
    is_over: bool = False
    is_final_round: bool = False

    def __init__(self, players: list[Player]):
        self.players = players
        self.deck = Deck()
        self.discard_pile = Ablagestapel()
        self.current_phase = Phase.SETUP

        self.discard_pile.add_card(self.deck.draw_card())

        for player in self.players:
            initial_cards = [self.deck.draw_card() for _ in range(12)]
            player.fill_grid(initial_cards)

            # Flip two cards for each player
            columns = [0, 1, 2, 3]
            for _ in range(2):
                row = randint(0, 2)
                col = columns.pop(randint(0, len(columns) - 1))
                player.grid.flip_card(row, col)

    def next_player(self) -> Player:
        if self.current_player is None:
            self.current_player = self.players[0]
        if self.is_final_round:
            
        current_index = self.players.index(self.current_player)
        self.current_player = self.players[(current_index + 1) % len(self.players)]
        return self.current_player

    def play(self) -> None:
        while not self.is_over:
            for index, player in enumerate(self.players):
                self.current_phase = Phase.CHOOSE_PILE
                if config.DISPLAY_GAME:
                    print(f"--- {player.name}'s turn ---")
                    print(self)
                card = player.draw_card(self.deck, self.discard_pile)
                next_player = self.players[(index + 1) % len(self.players)]
                player.place_card(
                    card, self.discard_pile, next_player.grid_view()
                )

                if player.grid.is_full:
                    self.is_final_round = True
                    endplayer = player
                    if config.DISPLAY_GAME:
                        print("--- Last round! ---")
                    final_players = (
                        self.players[index + 1 :] + self.players[:index]
                    )

                    for final_player in final_players:
                        card = final_player.draw_card(
                            self.deck, self.discard_pile
                        )
                        next_player = self.players[
                            (self.players.index(final_player) + 1)
                            % len(self.players)
                        ]
                        if config.DISPLAY_GAME:
                            print(f"--- {final_player.name}'s turn ---")
                        final_player.place_card(
                            card, self.discard_pile, next_player.grid_view()
                        )
                        final_player.grid.reveal_all()

                    # if the endplayer has the not the lowest score, double their score
                    if (
                        endplayer.total_score()
                        != min(p.total_score() for p in self.players)
                        and endplayer.total_score() > 0
                    ):
                        endplayer.has_score_doubled = True

                    # Return the player with the lowest score
                    winner = min(self.players, key=lambda p: p.total_score())
                    if config.DISPLAY_GAME:
                        print(self._final_score(winner))
                    self.is_over = True
                    self.winner = winner

    def __str__(self) -> str:
        # result = "-" * 10 + "\n"
        # first print the deck size and the ablage size and the value for the ablage
        result = f"Deck count: {self.deck.count} \n"
        result += f"Ablagestapel: {self.discard_pile}\n"

        for player in self.players:
            result += player.display() + "\n"

        return result

    def _final_score(self, winner: Player) -> str:
        result = "-" * 10 + "\n"
        result += "Final scores:\n"
        print(self)
        for p in self.players:
            result += f"{p.name}: {p.grid.total_score()}\n"
        result += "Winner:\n"
        result += f"{winner.name}\n"
        return result


def load_latest_genome(gen: int | None = None) -> Genome:

    files = glob.glob("./genomes/*.json")
    if not files:
        return Genome()

    def get_generation(file):
        # Extract the generation number from the filename
        import re

        match = re.search(r"genome_(\d+)_", file)
        return int(match.group(1)) if match else -1

    if gen is not None:
        files = [f for f in files if get_generation(f) == gen]

    latest_file = max(files, key=get_generation)
    genome = Genome()
    genome.load(latest_file)
    return genome


def main():
    print("Welcome to Skyjo!")
    print("How many human players will participate?")
    num_human_players = int(input())
    players: list[Player] = []
    for i in range(num_human_players):
        print(f"Enter username for human player {i+1}:")
        username = input().strip()
        players.append(UserPlayer(username))
    print("How many other players should participate?")
    while True:
        print("How many other players should participate?")
        num_players = int(input())
        # check max players <= 8
        if num_human_players + num_players <= 8:
            break
        print("Maximum number of players is 8.")
    players += [
        Player(f"Player {i+1}", load_latest_genome())
        for i in range(num_players)
    ]

    game = Game(players)
    game.play()


if __name__ == "__main__":
    main()
