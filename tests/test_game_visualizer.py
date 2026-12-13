import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pygame

import game_visualizer


def click(x, y):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(x, y))


def key(keycode, text=""):
    return pygame.event.Event(pygame.KEYDOWN, key=keycode, unicode=text)


class GameVisualizerLoggingTests(unittest.TestCase):
    def test_script_logs_to_terminal(self):
        script = """
import runpy
from unittest.mock import patch
import pygame

frames = [
    [pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(640, 380))],
    [pygame.event.Event(pygame.QUIT)],
]
with patch("pygame.event.get", side_effect=frames), patch(
    "pygame.image.load", return_value=pygame.Surface((10, 10))
):
    runpy.run_path("game_visualizer.py", run_name="__main__")
"""
        env = os.environ.copy()
        env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=Path(game_visualizer.__file__).parent,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("GUI button: Singleplayer", result.stderr)
        self.assertIn("Window closed on screen AI_SETUP", result.stderr)

    def test_interactions_and_screen_changes_are_logged(self):
        frames = [
            [click(640, 380)],
            [key(pygame.K_0, "0"), click(640, 580)],
            [click(10, 10), pygame.event.Event(pygame.QUIT)],
        ]
        with (
            patch.dict(
                os.environ,
                {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"},
            ),
            patch("pygame.event.get", side_effect=frames),
            patch("pygame.image.load", return_value=pygame.Surface((10, 10))),
            self.assertLogs("game_visualizer", level="INFO") as logs,
        ):
            game_visualizer.GameGui().run()

        self.assertTrue(
            any(
                "screen MENU" in line and "Singleplayer" in line
                for line in logs.output
            )
        )
        self.assertTrue(
            any("MENU -> AI_SETUP" in line for line in logs.output)
        )
        self.assertTrue(
            any("screen AI_SETUP: 0" in line for line in logs.output)
        )
        self.assertTrue(
            any(
                "screen AI_SETUP" in line and "Back" in line
                for line in logs.output
            )
        )
        self.assertTrue(
            any("AI_SETUP -> MENU" in line for line in logs.output)
        )
        self.assertTrue(
            any("(10, 10)" in line and "none" in line for line in logs.output)
        )
        self.assertTrue(
            any("Window closed on screen MENU" in line for line in logs.output)
        )


class GameVisualizerButtonTests(unittest.TestCase):
    def test_buttons_have_rounded_borders_and_lighten_on_hover(self):
        pygame.font.init()
        font = pygame.font.Font(None, 48)
        game = game_visualizer.GameGui()
        rect = pygame.Rect(30, 20, 300, 70)

        for label in (
            "Singleplayer",
            "Two Player",
            "Quit",
            "Continue",
            "Back",
        ):
            with self.subTest(label=label):
                game.screen = pygame.Surface((360, 110), pygame.SRCALPHA)
                with patch("pygame.mouse.get_pos", return_value=(0, 0)):
                    game.draw_common_buttons(font, [(rect, label)])
                fill = game.screen.get_at((60, 40))
                border = game.screen.get_at((180, 20))
                self.assertEqual(game.screen.get_at(rect.topleft).a, 0)
                self.assertNotEqual(fill, border)

                with patch("pygame.mouse.get_pos", return_value=rect.center):
                    game.draw_common_buttons(font, [(rect, label)])
                hover = game.screen.get_at((60, 40))
                self.assertTrue(all(hover[i] >= fill[i] for i in range(3)))
                self.assertTrue(any(hover[i] > fill[i] for i in range(3)))

    def test_button_colors_follow_palette(self):
        pygame.font.init()
        game = game_visualizer.GameGui()
        game.screen = pygame.Surface((360, 110))
        font = pygame.font.Font(None, 48)
        rect = pygame.Rect(30, 20, 300, 70)
        expected = {
            "Singleplayer": pygame.Color(f"#{game_visualizer.blue.value}"),
            "Quit": pygame.Color(f"#{game_visualizer.red.value}").lerp(
                "white", 0.3
            ),
            "Continue": pygame.Color(f"#{game_visualizer.green.value}"),
        }
        with patch("pygame.mouse.get_pos", return_value=(0, 0)):
            for label, color in expected.items():
                with self.subTest(label=label):
                    game.draw_common_buttons(font, [(rect, label)])
                    self.assertEqual(game.screen.get_at((60, 40)), color)


class GameVisualizerCounterTests(unittest.TestCase):
    def run_gui(self, frames):
        game = game_visualizer.GameGui()
        frames = [*frames, [pygame.event.Event(pygame.QUIT)]]
        with (
            patch.dict(
                os.environ,
                {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"},
            ),
            patch("pygame.event.get", side_effect=frames),
            patch("pygame.image.load", return_value=pygame.Surface((10, 10))),
        ):
            game.run()
        return game

    def test_counter_clamps_to_player_limit_and_logs_buttons(self):
        for menu_y, maximum in ((380, 7), (480, 6)):
            with self.subTest(maximum=maximum):
                with self.assertLogs("game_visualizer", level="INFO") as logs:
                    game = self.run_gui([
                        [click(640, menu_y)],
                        [click(710, 386)],
                        [click(710, 352)] * 10,
                    ])
                self.assertEqual(game.ai_input, str(maximum))
                self.assertTrue(
                    any("Increase AI players" in line for line in logs.output)
                )
                self.assertTrue(
                    any("Decrease AI players" in line for line in logs.output)
                )

        game = self.run_gui([
            [click(640, 380)],
            [click(710, 386), click(710, 386)],
        ])
        self.assertEqual(game.ai_input, "0")

    def test_keyboard_input_focus_validation_and_submit(self):
        game = self.run_gui([
            [click(640, 480)],
            [key(pygame.K_7, "7"), key(pygame.K_RETURN)],
        ])
        self.assertEqual(game.state, game_visualizer.ScreenState.AI_SETUP)
        self.assertEqual(game.error, "Enter a number from 0 to 6.")

        game = self.run_gui([
            [click(640, 480)],
            [click(10, 10), key(pygame.K_7, "7")],
        ])
        self.assertEqual(game.ai_input, "")

        game = self.run_gui([
            [click(640, 480)],
            [click(10, 10), key(pygame.K_7, "7")],
            [click(600, 365), key(pygame.K_4, "4")],
            [key(pygame.K_UP), key(pygame.K_DOWN), key(pygame.K_RETURN)],
        ])
        self.assertEqual(game.ai_input, "4")
        self.assertEqual(game.state, game_visualizer.ScreenState.READY)

    def test_empty_input_is_rejected_then_counter_can_submit_zero(self):
        game = self.run_gui([
            [click(640, 380)],
            [click(640, 480)],
        ])
        self.assertEqual(game.error, "Enter a number from 0 to 7.")

        game = self.run_gui([
            [click(640, 380)],
            [key(pygame.K_3, "3"), key(pygame.K_BACKSPACE)],
            [click(710, 386), click(640, 480)],
        ])
        self.assertEqual(game.ai_input, "0")
        self.assertEqual(game.state, game_visualizer.ScreenState.READY)


class GameVisualizerTests(unittest.TestCase):
    def run_menu(self, frames):
        font_factory = pygame.font.Font
        fonts = []

        def capture_font(*args):
            font = Mock(wraps=font_factory(*args))
            fonts.append(font)
            return font

        frames.append([pygame.event.Event(pygame.QUIT)])
        with (
            patch.dict(
                os.environ,
                {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"},
            ),
            patch("pygame.event.get", side_effect=frames),
            patch("pygame.image.load", return_value=pygame.Surface((10, 10))),
            patch("pygame.font.Font", side_effect=capture_font),
        ):
            game_visualizer.run()
        return [call.args[0] for call in fonts[0].render.call_args_list]

    def test_singleplayer_accepts_zero_and_back_returns_to_menu(self):
        labels = self.run_menu(
            [
                [click(640, 380)],
                [key(pygame.K_0, "0"), key(pygame.K_RETURN)],
                [click(640, 580)],
            ]
        )
        self.assertIn("Human players: 1  AI players: 0", labels)
        self.assertGreaterEqual(labels.count("Singleplayer"), 2)

    def test_twoplayer_rejects_empty_and_too_many_then_accepts_six(self):
        labels = self.run_menu(
            [
                [click(640, 480)],
                [click(640, 480)],
                [key(pygame.K_7, "7"), key(pygame.K_RETURN)],
                [key(pygame.K_BACKSPACE)],
                [key(pygame.K_6, "6"), click(640, 480)],
            ]
        )
        self.assertEqual(labels.count("Enter a number from 0 to 6."), 2)
        self.assertIn("Human players: 2  AI players: 6", labels)


if __name__ == "__main__":
    unittest.main()
