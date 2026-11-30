import math

import pygame

from game_elements import Card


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

        surface = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        if show_front and self.card is not None:
            color = pygame.Color("#" + self.card.color.value)
            pygame.draw.rect(
                surface, color, surface.get_rect(), border_radius=8
            )
            text = font.render(str(self.card.value), True, "black")
            surface.blit(text, text.get_rect(center=surface.get_rect().center))
        else:
            pygame.draw.rect(
                surface, "navy", surface.get_rect(), border_radius=8
            )

        scaled = pygame.transform.scale(surface, (width, self.rect.height))
        screen.blit(scaled, scaled.get_rect(center=self.rect.center))
