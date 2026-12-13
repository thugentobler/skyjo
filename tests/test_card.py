import unittest

import pygame

from card import Card
from cardview import CardView
from game_elements import Card as GameCard
from game_elements import blue, green, red


class CardDrawingTests(unittest.TestCase):
    def setUp(self):
        pygame.font.init()
        self.rect = pygame.Rect(10, 10, 225, 339)

    def draw_card(self, value, color):
        screen = pygame.Surface((245, 359), pygame.SRCALPHA)
        Card(self.rect, GameCard(value, color), face_up=True).draw(screen)
        return screen.subsurface(self.rect)

    def test_front_renders_all_three_values(self):
        for value1, value2 in ((1, 2), (-2, -1), (10, 12)):
            first = self.draw_card(value1, green)
            second = self.draw_card(value2, green)
            for region in (
                pygame.Rect(20, 20, 100, 75),
                pygame.Rect(55, 110, 115, 130),
                pygame.Rect(105, 240, 100, 75),
            ):
                with self.subTest(values=(value1, value2), region=region):
                    self.assertNotEqual(
                        pygame.image.tobytes(first.subsurface(region), "RGBA"),
                        pygame.image.tobytes(second.subsurface(region), "RGBA"),
                    )

    def test_two_digit_and_negative_cards_use_model_color(self):
        negative = self.draw_card(-2, blue)
        positive = self.draw_card(12, red)
        blue_pixel = negative.get_at((35, 100))
        red_pixel = positive.get_at((35, 100))
        self.assertGreater(blue_pixel.b, blue_pixel.r)
        self.assertGreater(red_pixel.r, red_pixel.b)
        self.assertEqual(negative.get_at((0, 0)).a, 0)

    def test_gray_back_and_missing_front_card(self):
        screen = pygame.Surface((245, 359), pygame.SRCALPHA)
        card = Card(self.rect)
        card.draw(screen)
        self.assertEqual(screen.get_at(self.rect.center), pygame.Color("gray"))
        card.face_up = True
        with self.assertRaisesRegex(ValueError, "requires a game card"):
            card.draw(screen)

    def test_existing_flip_view_draws_both_faces(self):
        screen = pygame.Surface((245, 359), pygame.SRCALPHA)
        font = pygame.font.Font(None, 24)
        view = CardView(self.rect)
        view.draw(screen, font)
        self.assertEqual(screen.get_at(self.rect.center), pygame.Color("gray"))

        view.reveal(GameCard(1, green))
        view.update(view.flip_time * 0.25)
        screen.fill((0, 0, 0, 0))
        view.draw(screen, font)
        self.assertLess(screen.get_bounding_rect().width, self.rect.width)
        self.assertEqual(screen.get_at(self.rect.center), pygame.Color("gray"))

        view.update(view.flip_time * 0.5)
        screen.fill((0, 0, 0, 0))
        view.draw(screen, font)
        self.assertFalse(view.face_up)
        self.assertNotEqual(screen.get_at(self.rect.center), pygame.Color("gray"))

        view.update(view.flip_time * 0.25)
        self.assertTrue(view.face_up)


if __name__ == "__main__":
    unittest.main()
