from collections.abc import Generator
from dataclasses import dataclass
from enum import Enum
from random import randint

from game_elements import Ablagestapel, Card, Deck
from grid import COLS, ROWS, Grid
from player import Player


class Phase(Enum):
    SETUP = 0
    CHOOSE_PILE = 1
    CARD_DRAWN = 2
    KEEP_OR_DISCARD = 3
    CHOOSE_POSITION = 4
    CHOOSE_FACE_DOWN_CARD = 5
    LAST_ROUND = 6
    FINAL_SCORE = 7
    COLUMN_REMOVED = 8
    CARD_PLACED = 9


class Action(Enum):
    DRAW_FROM_DECK = 0
    DRAW_FROM_DISCARD = 1
    KEEP = 2
    DISCARD = 3


Position = tuple[int, int]
type Answer = Action | Position


@dataclass
class Request:
    player: Player
    phase: Phase
    options: list[Answer]
    card: Card | None = None


@dataclass
class Event:
    phase: Phase
    data: dict


class Match:
    score_limit = 100

    def __init__(self, players: list[Player]):
        self.players = players
        self.totals = [0 for _ in players]
        self.round_scores: list[list[int]] = []
        self.game: Game | None = None
        self._round_recorded = False

    @property
    def is_over(self) -> bool:
        return any(score >= self.score_limit for score in self.totals)

    def start_round(self) -> "Game":
        if self.is_over:
            raise ValueError("The match is over")
        if self.game is not None and not self._round_recorded:
            raise ValueError("The current round has not been recorded")
        for player in self.players:
            player.grid = Grid()
            player.has_score_doubled = False
        self.game = Game(self.players)
        self._round_recorded = False
        return self.game

    def record_round(self) -> None:
        if self.game is None or not self.game.is_over:
            raise ValueError("The current round has not finished")
        if self._round_recorded:
            raise ValueError("The current round has already been recorded")
        scores = [player.total_score() for player in self.players]
        self.round_scores.append(scores)
        self.totals = [
            total + score for total, score in zip(self.totals, scores)
        ]
        self._round_recorded = True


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
            player.stalled_turns = 0
            initial_cards = [self.deck.draw_card() for _ in range(12)]
            player.fill_grid(initial_cards)

            # Flip two cards for each player
            columns = [0, 1, 2, 3]
            for _ in range(2):
                row = randint(0, 2)
                col = columns.pop(randint(0, len(columns) - 1))
                player.grid.flip_card(row, col)

    @property
    def n_players(self) -> int:
        return len(self.players)

    def next_player(self) -> Player:
        if self.current_player is None:
            self.current_player = max(
                self.players, key=lambda p: p.grid.total_score()
            )

        else:
            current_index = self.players.index(self.current_player)
            self.current_player = self.players[
                (current_index + 1) % len(self.players)
            ]

        return self.current_player

    def play(self) -> Generator[Event | Request, Answer]:
        """Generator: yields events and requests during the game."""
        endplayer: Player | None = None

        while not self.is_over:
            player = self.next_player()
            if player is endplayer:
                break

            request = Request(
                player=player,
                phase=Phase.CHOOSE_PILE,
                options=[Action.DRAW_FROM_DECK, Action.DRAW_FROM_DISCARD],
            )
            action = yield request

            if action not in request.options:
                raise ValueError("Invalid action")

            if action == Action.DRAW_FROM_DECK:
                card = self.deck.draw_card()
            else:
                card = self.discard_pile.draw_card()

            yield Event(
                phase=Phase.CARD_DRAWN,
                data={"player": player, "card": card},
            )

            if action == Action.DRAW_FROM_DECK:
                # Ask the player whether to keep or discard the drawn card
                request = Request(
                    player=player,
                    phase=Phase.KEEP_OR_DISCARD,
                    options=[Action.KEEP, Action.DISCARD],
                    card=card,
                )
                action = yield request

                if action not in request.options:
                    raise ValueError("Invalid action")

                if action == Action.DISCARD:
                    self.discard_pile.add_card(card)
                    card = None

            if card is None:
                request = Request(
                    player=player,
                    phase=Phase.CHOOSE_FACE_DOWN_CARD,
                    options=[
                        (row, col)
                        for row in range(ROWS)
                        for col in range(COLS)
                        if player.grid.is_face_down_and_active(row, col)
                    ],
                )
            else:
                request = Request(
                    player=player,
                    phase=Phase.CHOOSE_POSITION,
                    card=card,
                    options=[
                        (row, col)
                        for row in range(ROWS)
                        for col in range(COLS)
                        if player.grid.is_active(col)
                    ],
                )
            position = yield request

            if (
                not isinstance(position, tuple)
                or position not in request.options
            ):
                raise ValueError("Invalid card position")

            row, col = position
            revealed = player.grid.is_face_down_and_active(row, col)
            if card is None:
                player.grid.flip_card(row, col)
            else:
                replaced_card = player.grid.place_card(row, col, card)
                self.discard_pile.add_card(replaced_card)
                yield Event(
                    phase=Phase.CARD_PLACED,
                    data={
                        "player": player,
                        "card": card,
                        "replaced_card": replaced_card,
                        "position": position,
                    },
                )

            player.stalled_turns = 0 if revealed else player.stalled_turns + 1

            if player.grid.is_column_removable(col):
                removed_cards = player.grid.remove_column(col)
                for removed_card in removed_cards:
                    self.discard_pile.add_card(removed_card)
                yield Event(
                    phase=Phase.COLUMN_REMOVED,
                    data={"player": player, "col": col, "cards": removed_cards},
                )

            if endplayer is None and player.grid.is_full:
                endplayer = player
                self.is_final_round = True
                yield Event(
                    phase=Phase.LAST_ROUND,
                    data={"player": player},
                )

        for player in self.players:
            player.grid.reveal_all()

        assert (
            endplayer is not None
        ), "End player should not be None at this point"

        # If the endplayer has the not the lowest score, double their score
        if (
            endplayer.total_score()
            != min(p.total_score() for p in self.players)
            and endplayer.total_score() > 0
        ):
            endplayer.has_score_doubled = True

        # Return the player with the lowest score
        self.winner = min(self.players, key=lambda p: p.total_score())
        self.is_over = True
        yield Event(
            phase=Phase.FINAL_SCORE,
            data={
                "winner": self.winner,
                "final_scores": {
                    p.name: p.total_score() for p in self.players
                },
            },
        )

    def __str__(self) -> str:
        # result = "-" * 10 + "\n"
        # first print the deck size and the ablage size and the value for the ablage
        result = f"Deck count: {self.deck.count} \n"
        result += f"Ablagestapel: {self.discard_pile}\n"

        for player in self.players:
            result += player.display() + "\n"

        return result
