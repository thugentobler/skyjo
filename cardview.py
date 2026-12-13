import math

import pygame

from game_elements import Card
from gui_card import GuiCard as DrawableCard


class CardView:
    flip_time: float = 0.35  # 350 ms

    def __init__(self, rect: pygame.Rect):
        self.rect = rect
        self.card: Card | None = None
        self.face_up = False
        self.flip_progress: float | None = None

    def reveal(self, card: Card) -> None:
        if self.face_up or self.flip_progress is not None:
            raise ValueError("Card is already face up or flipping")
        self.card = card
        self.flip_progress = 0.0

    def update(self, dt: float) -> None:
        if self.flip_progress is None:
            return

        self.flip_progress += dt / self.flip_time  # 350 ms
        if self.flip_progress >= 1:
            self.flip_progress = None
            self.face_up = True

    def draw(self, screen: pygame.Surface, font: pygame.font.Font) -> None:
        show_front = self.face_up
        width = self.rect.width

        if self.flip_progress is not None:
            show_front = self.flip_progress >= 0.5
            width = max(
                1,
                round(
                    self.rect.width
                    * abs(math.cos(math.pi * self.flip_progress))
                ),
            )

        drawable = DrawableCard(
            self.rect, self.card, face_up=show_front and self.card is not None
        )
        drawable.draw(screen, width=width)
