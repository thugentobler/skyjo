import os
import unittest
from unittest.mock import Mock, patch

import pygame

import game_visualizer


def click(x, y):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(x, y))


def key(keycode, text=""):
    return pygame.event.Event(pygame.KEYDOWN, key=keycode, unicode=text)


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
            patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}),
            patch("pygame.event.get", side_effect=frames),
            patch("pygame.image.load", return_value=pygame.Surface((10, 10))),
            patch("pygame.font.Font", side_effect=capture_font),
        ):
            game_visualizer.main()
        return [call.args[0] for call in fonts[0].render.call_args_list]

    def test_singleplayer_accepts_zero_and_back_returns_to_menu(self):
        labels = self.run_menu([
            [click(640, 380)],
            [key(pygame.K_0, "0"), key(pygame.K_RETURN)],
            [click(640, 580)],
        ])
        self.assertIn("Human players: 1  AI players: 0", labels)
        self.assertGreaterEqual(labels.count("Singleplayer"), 2)

    def test_twoplayer_rejects_empty_and_too_many_then_accepts_six(self):
        labels = self.run_menu([
            [click(640, 480)],
            [click(640, 480)],
            [key(pygame.K_7, "7"), key(pygame.K_RETURN)],
            [key(pygame.K_BACKSPACE)],
            [key(pygame.K_6, "6"), click(640, 480)],
        ])
        self.assertEqual(labels.count("Enter a number from 0 to 6."), 2)
        self.assertIn("Human players: 2  AI players: 6", labels)


if __name__ == "__main__":
    unittest.main()
