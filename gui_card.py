from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

import pygame
import resvg_py

from game_elements import Card

_SVG = "{http://www.w3.org/2000/svg}"
_TEMPLATE = Path(__file__).parent / "graphics" / "card_template.svg"


@lru_cache(maxsize=1)
def _template() -> str:
    return _TEMPLATE.read_text(encoding="utf-8")


@lru_cache(maxsize=128)
def _front(value: int, color: str, size: tuple[int, int]) -> pygame.Surface:
    root = ElementTree.fromstring(_template())
    value_node = root.find(f".//{_SVG}text[@id='value']")
    color_node = root.find(f"./{_SVG}rect[@x='38'][@y='36']")
    uses = root.findall(f".//{_SVG}use")
    if value_node is None or color_node is None or len(uses) != 4:
        raise ValueError(
            "Card SVG template is missing its value, color, or text uses"
        )

    value_node.text = str(value)
    color_node.set("fill", f"#{color}")
    two_digits = len(str(value)) > 1
    for use in uses[:2]:
        use.set("font-size", "64" if two_digits else "92")
    uses[0].set("y", "145" if two_digits else "150")
    uses[1].set("y", "589" if two_digits else "594")
    for use in uses[2:]:
        use.set("font-size", "210" if two_digits else "300")
        use.set("y", "416" if two_digits else "450")

    svg = ElementTree.tostring(root, encoding="unicode")
    png = resvg_py.svg_to_bytes(svg_string=svg, width=size[0], height=size[1])
    return pygame.image.load(BytesIO(png), "card.png")


@lru_cache(maxsize=32)
def _back(size: tuple[int, int]) -> pygame.Surface:
    surface = pygame.Surface(size, pygame.SRCALPHA)
    radius = max(1, round(min(size) * 0.07))
    pygame.draw.rect(surface, "gray", surface.get_rect(), border_radius=radius)
    pygame.draw.rect(
        surface, "dimgray", surface.get_rect(), width=2, border_radius=radius
    )
    return surface


class GuiCard:
    def __init__(
        self,
        rect: pygame.Rect,
        card: Card | None = None,
        face_up: bool = False,
    ):
        self.rect = rect
        self.card = card
        self.face_up = face_up

    def draw(
        self, screen: pygame.Surface, *, width: int | None = None
    ) -> None:
        if self.face_up:
            if self.card is None:
                raise ValueError("A face-up card requires a game card")
            surface = _front(
                self.card.value, self.card.color.value, self.rect.size
            )
        else:
            surface = _back(self.rect.size)

        if width is not None and width != self.rect.width:
            surface = pygame.transform.scale(
                surface, (width, self.rect.height)
            )
        screen.blit(surface, surface.get_rect(center=self.rect.center))
