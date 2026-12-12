import io
import random
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import numpy as np

import cli
from ai import choose_ai
from game import Action, Event, Game, Phase, Request
from genetics import evaluate
from genome import Genome
from player import BaselinePlayer, Player, UserPlayer


class GameAITests(unittest.TestCase):
    def setUp(self):
        random.seed(23)
        self.players = [Player("AI"), Player("Other")]
        self.game = Game(self.players)

    def test_ai_decisions_do_not_change_game_state(self):
        player = self.players[0]
        for name in vars(player.genome.params):
            setattr(player.genome.params, name, 0)
        player.genome.params.take_ablagestapel_thresh = 1
        player.genome.params.discard_thresh = 1
        card = self.game.deck.cards[-1]
        face_up = player.grid.grid_face_up()
        deck_count = self.game.deck.count
        discard_count = self.game.discard_pile.count

        requests_and_answers = [
            (
                Request(player, Phase.CHOOSE_PILE,
                        [Action.DRAW_FROM_DECK, Action.DRAW_FROM_DISCARD]),
                Action.DRAW_FROM_DECK,
            ),
            (
                Request(player, Phase.KEEP_OR_DISCARD,
                        [Action.KEEP, Action.DISCARD], card),
                Action.DISCARD,
            ),
            (
                Request(player, Phase.CHOOSE_FACE_DOWN_CARD, [(0, 0)]),
                (0, 0),
            ),
            (
                Request(player, Phase.CHOOSE_POSITION, [(0, 0)], card),
                (0, 0),
            ),
        ]
        for request, expected in requests_and_answers:
            with self.subTest(phase=request.phase):
                self.assertEqual(choose_ai(request, self.game), expected)
        np.testing.assert_array_equal(player.grid.grid_face_up(), face_up)
        self.assertEqual(self.game.deck.count, deck_count)
        self.assertEqual(self.game.discard_pile.count, discard_count)

    def test_baseline_selects_discard_and_valid_position(self):
        player = BaselinePlayer("Baseline")
        game = Game([player, Player("Other")])
        game.discard_pile.cards[-1] = next(
            card for card in game.deck.cards if card.value <= 4
        )
        request = Request(
            player, Phase.CHOOSE_PILE,
            [Action.DRAW_FROM_DECK, Action.DRAW_FROM_DISCARD],
        )
        self.assertEqual(choose_ai(request, game), Action.DRAW_FROM_DISCARD)
        request = Request(
            player, Phase.CHOOSE_POSITION, [(0, 0)], game.deck.cards[-1]
        )
        self.assertEqual(choose_ai(request, game), (0, 0))

    def test_keep_places_card_and_returns_replaced_card(self):
        player = self.players[0]
        self.game.current_player = self.players[-1]
        position = (0, 0)
        old_card = player.grid._grid_cards[position]
        drawn_card = self.game.deck.cards[-1]
        gen = self.game.play()
        self.assertEqual(next(gen).phase, Phase.CHOOSE_PILE)
        event = gen.send(Action.DRAW_FROM_DECK)
        self.assertEqual(event.phase, Phase.CARD_DRAWN)
        self.assertIs(event.data["card"], drawn_card)
        request = next(gen)
        self.assertIs(request.card, drawn_card)
        request = gen.send(Action.KEEP)
        self.assertEqual(request.phase, Phase.CHOOSE_POSITION)
        self.assertIs(request.card, drawn_card)
        gen.send(position)
        self.assertIs(player.grid[position], drawn_card)
        self.assertIs(self.game.discard_pile.top_card, old_card)

    def test_draw_from_discard_places_card_and_returns_replaced_card(self):
        player = self.players[0]
        self.game.current_player = self.players[-1]
        position = (0, 0)
        old_card = player.grid._grid_cards[position]
        drawn_card = self.game.discard_pile.top_card
        gen = self.game.play()
        next(gen)
        event = gen.send(Action.DRAW_FROM_DISCARD)
        self.assertEqual(event.phase, Phase.CARD_DRAWN)
        self.assertIs(event.data["card"], drawn_card)
        request = next(gen)
        self.assertEqual(request.phase, Phase.CHOOSE_POSITION)
        self.assertIs(request.card, drawn_card)
        gen.send(position)
        self.assertIs(player.grid[position], drawn_card)
        self.assertIs(self.game.discard_pile.top_card, old_card)

    def test_discard_reveals_card_and_final_round_runs_once(self):
        endplayer, other = self.players
        for row in range(3):
            for col in range(4):
                if (row, col) != (0, 0):
                    endplayer.grid.flip_card(row, col)
        endplayer.grid._grid_face_up[0, 0] = False
        self.game.current_player = other
        gen = self.game.play()
        self.assertIs(next(gen).player, endplayer)
        event = gen.send(Action.DRAW_FROM_DECK)
        self.assertEqual(event.phase, Phase.CARD_DRAWN)
        request = next(gen)
        discarded = request.card
        request = gen.send(Action.DISCARD)
        self.assertIs(self.game.discard_pile.top_card, discarded)
        self.assertEqual(request.phase, Phase.CHOOSE_FACE_DOWN_CARD)
        event = gen.send((0, 0))
        self.assertIsInstance(event, Event)
        self.assertEqual(event.phase, Phase.LAST_ROUND)
        self.assertTrue(endplayer.grid.is_full)

        request = next(gen)
        self.assertIs(request.player, other)
        event = gen.send(Action.DRAW_FROM_DECK)
        self.assertEqual(event.phase, Phase.CARD_DRAWN)
        next(gen)
        request = gen.send(Action.DISCARD)
        event = gen.send(request.options[0])
        self.assertEqual(event.phase, Phase.FINAL_SCORE)
        self.assertTrue(self.game.is_over)
        with self.assertRaises(StopIteration):
            next(gen)

    def test_cli_dispatches_ai_without_terminal_input(self):
        genome = self.revealing_genome()
        output = io.StringIO()
        with (
            patch("builtins.input", side_effect=["0", "2"]),
            patch("cli.load_latest_genome", return_value=genome),
            redirect_stdout(output),
        ):
            cli.main()
        text = output.getvalue()
        self.assertIn("--- Final score! ---", text)
        self.assertEqual(
            text.count("Deck count:"),
            text.count("needs to draw a card.") + 1,
        )
        final_board = text[
            text.rindex("Deck count:") : text.index("--- Final score! ---")
        ]
        self.assertIn("Player 1", final_board)
        self.assertIn("Player 2", final_board)
        self.assertNotIn("[  ]", final_board)

    def test_cli_reports_each_draw_and_choice_once_for_both_players(self):
        human = UserPlayer("Human")
        ai = Player("AI")
        game = Game([human, ai])
        game.current_player = human
        ai_turns = 0

        def ai_answer(request, _game):
            nonlocal ai_turns
            if request.phase == Phase.CHOOSE_PILE:
                ai_turns += 1
                if ai_turns > 1:
                    raise StopIteration
                return Action.DRAW_FROM_DECK
            if request.phase == Phase.KEEP_OR_DISCARD:
                return Action.DISCARD
            return request.options[0]

        def human_answer(request):
            if request.phase == Phase.CHOOSE_PILE:
                return Action.DRAW_FROM_DECK
            if request.phase == Phase.KEEP_OR_DISCARD:
                return Action.KEEP
            return request.options[0]

        output = io.StringIO()
        with (
            patch("builtins.input", side_effect=["1", "Human", "1"]),
            patch("cli.Game", return_value=game),
            patch("cli.choose_ai", side_effect=ai_answer),
            patch("cli.ask_in_terminal", side_effect=human_answer),
            redirect_stdout(output),
        ):
            cli.main()

        text = output.getvalue()
        lines = text.splitlines()
        self.assertEqual(
            text.count("Deck count:"), text.count("needs to draw a card.")
        )
        for name, decision in (("AI", "Discard"), ("Human", "Keep")):
            self.assertEqual(text.count(f"{name} drew card:"), 1)
            self.assertEqual(
                lines.count(f"    {name} chose action: Draw From Deck"), 1
            )
            self.assertEqual(
                lines.count(f"    {name} chose action: {decision}"), 1
            )
            self.assertEqual(
                sum(line.startswith(f"    {name} chose position:") for line in lines),
                1,
            )
            self.assertLess(
                text.index(f"{name} drew card:"),
                text.index(f"{name} needs to keep or discard the card."),
            )

    def test_training_drives_games_to_completion(self):
        genome = self.revealing_genome()
        self.assertIn(evaluate(genome, genome, n_games=1, seed=23), (0.0, 1.0))

    def test_human_player_is_identified_without_name_convention(self):
        self.assertTrue(UserPlayer("Alice").is_user)
        self.assertFalse(Player("Du").is_user)

    @staticmethod
    def revealing_genome():
        genome = Genome()
        for name in vars(genome.params):
            setattr(genome.params, name, 0)
        genome.params.w_reveal = -1
        return genome


if __name__ == "__main__":
    unittest.main()
