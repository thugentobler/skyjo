import math
import random
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

import pygame
import resvg_py

from game_elements import Card
from grid import COLS, ROWS, Grid

_SVG = "{http://www.w3.org/2000/svg}"
_TEMPLATE = Path(__file__).parent / "graphics" / "card_template.svg"
_BACK_TEMPLATE = Path(__file__).parent / "graphics" / "card_back.svg"
_RENDER_SCALE = 3


@lru_cache(maxsize=64)
def _text_vertical_offset(svg: str, target_y: float) -> float:
    root = ElementTree.fromstring(svg)
    _, _, width, height = (
        float(value) for value in root.attrib["viewBox"].split()
    )
    scale = _RENDER_SCALE
    surface = _render(svg, (round(width * scale), round(height * scale)))
    bounds = surface.get_bounding_rect()
    if not bounds.height:
        raise ValueError("Card value did not render any visible text")
    return target_y - (bounds.top + bounds.height / 2) / scale


def _measure_text_offset(
    root: ElementTree.Element, use: ElementTree.Element, target_y: float
) -> float:
    measurement = ElementTree.Element(root.tag, root.attrib)
    for tag in ("style", "defs"):
        element = root.find(f"./{_SVG}{tag}")
        if element is None:
            raise ValueError(f"Card SVG template is missing its {tag}")
        measurement.append(deepcopy(element))
    measurement.append(deepcopy(use))
    return _text_vertical_offset(
        ElementTree.tostring(measurement, encoding="unicode"), target_y
    )


@lru_cache(maxsize=1)
def _template() -> str:
    return _TEMPLATE.read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _card_aspect_ratio() -> float:
    view_box = ElementTree.fromstring(_template()).get("viewBox")
    if view_box is None:
        raise ValueError("Card SVG template is missing its viewBox")
    _, _, width, height = (float(value) for value in view_box.split())
    if (
        not math.isfinite(width)
        or not math.isfinite(height)
        or width <= 0
        or height <= 0
    ):
        raise ValueError("Card SVG template has an invalid viewBox")
    return width / height


def _card_size(bounds: tuple[int, int]) -> tuple[int, int]:
    width, height = bounds
    if width <= 0 or height <= 0:
        raise ValueError("Card bounds must have a positive size")
    ratio = _card_aspect_ratio()
    if width / height > ratio:
        return max(1, round(height * ratio)), height
    return width, max(1, round(width / ratio))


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

    corner_offset = _measure_text_offset(root, uses[0], 112)
    centre_offset = _measure_text_offset(root, uses[3], 339)
    for use in uses[:2]:
        use.set("y", str(float(use.attrib["y"]) + corner_offset))
    for use in uses[2:]:
        use.set("y", str(float(use.attrib["y"]) + centre_offset))

    return _render(ElementTree.tostring(root, encoding="unicode"), size)


def _render(svg: str, size: tuple[int, int]) -> pygame.Surface:
    png = resvg_py.svg_to_bytes(svg_string=svg, width=size[0], height=size[1])
    return pygame.image.load(BytesIO(png), "card.png")


@lru_cache(maxsize=32)
def _back(size: tuple[int, int]) -> pygame.Surface:
    return _render(_BACK_TEMPLATE.read_text(encoding="utf-8"), size)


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
        self.angle = random.uniform(-2, 2)

    def draw_stack(self, screen: pygame.Surface, depth: int) -> None:
        size = _card_size(self.rect.size)
        surface = pygame.Surface(size, pygame.SRCALPHA)
        radius = max(1, round(min(size) * 0.07))
        pygame.draw.rect(
            surface, (160, 160, 160), surface.get_rect(), border_radius=radius
        )
        pygame.draw.rect(
            surface,
            (100, 100, 100),
            surface.get_rect(),
            width=1,
            border_radius=radius,
        )
        surface = pygame.transform.rotate(surface, self.angle)
        for offset in range(depth, 0, -2):
            screen.blit(
                surface,
                surface.get_rect(
                    center=self.rect.move(offset // 2, offset).center
                ),
            )

    def draw(
        self, screen: pygame.Surface, *, width: int | None = None
    ) -> None:
        size = _card_size(self.rect.size)
        render_size = (size[0] * _RENDER_SCALE, size[1] * _RENDER_SCALE)
        if self.face_up:
            if self.card is None:
                raise ValueError("A face-up card requires a game card")
            surface = _front(
                self.card.value, self.card.color.value, render_size
            )
        else:
            surface = _back(render_size)

        if width is not None and width != self.rect.width:
            if width <= 0:
                raise ValueError("Card width must be positive")
            surface = pygame.transform.scale(
                surface,
                (
                    max(1, round(size[0] * width / self.rect.width))
                    * _RENDER_SCALE,
                    render_size[1],
                ),
            )
        _blit_card(screen, surface, self.angle, self.rect.center)


def _blit_card(
    screen: pygame.Surface,
    surface: pygame.Surface,
    angle: float,
    center: tuple[float, float],
) -> None:
    """Rotate and downscale a card rendered at _RENDER_SCALE, then blit it."""
    surface = surface.premul_alpha()
    surface = pygame.transform.rotate(surface, angle)
    surface = pygame.transform.smoothscale(
        surface,
        (
            max(1, round(surface.get_width() / _RENDER_SCALE)),
            max(1, round(surface.get_height() / _RENDER_SCALE)),
        ),
    )
    screen.blit(
        surface,
        surface.get_rect(center=(round(center[0]), round(center[1]))),
        special_flags=pygame.BLEND_PREMULTIPLIED,
    )


class CardFlight:
    """A card moving from one card view to another."""

    duration = 0.45

    def __init__(
        self,
        card: Card,
        start: GuiCard,
        end: GuiCard,
        *,
        reveal: bool = False,
    ):
        self.card = card
        self.target = end
        self.reveal = reveal
        self.elapsed = 0.0
        self._start_center = pygame.Vector2(start.rect.center)
        self._end_center = pygame.Vector2(end.rect.center)
        self._start_size = pygame.Vector2(_card_size(start.rect.size))
        self._end_size = pygame.Vector2(_card_size(end.rect.size))
        self._start_angle = start.angle
        self._end_angle = end.angle

    @property
    def done(self) -> bool:
        return self.elapsed >= self.duration

    def update(self, dt: float) -> None:
        self.elapsed += dt

    def draw(self, screen: pygame.Surface) -> None:
        progress = min(1.0, self.elapsed / self.duration)
        progress = progress * progress * (3 - 2 * progress)
        size = self._start_size.lerp(self._end_size, progress)
        # Render at one fixed size so the SVG is not re-rendered every frame.
        largest = max(self._start_size, self._end_size, key=lambda s: s.y)
        render_size = (
            int(largest.x) * _RENDER_SCALE,
            int(largest.y) * _RENDER_SCALE,
        )

        width = size.x
        face_up = True
        if self.reveal:
            width *= abs(math.cos(math.pi * progress))
            face_up = progress >= 0.5
        if face_up:
            surface = _front(
                self.card.value, self.card.color.value, render_size
            )
        else:
            surface = _back(render_size)
        surface = pygame.transform.smoothscale(
            surface,
            (
                max(1, round(width * _RENDER_SCALE)),
                max(1, round(size.y * _RENDER_SCALE)),
            ),
        )
        center = self._start_center.lerp(self._end_center, progress)
        _blit_card(
            screen,
            surface,
            self._start_angle
            + (self._end_angle - self._start_angle) * progress,
            (center.x, center.y),
        )


@dataclass
class _ColumnAnimation:
    col: int
    cards: list[Card]
    columns: list[int]
    destination: pygame.Rect
    elapsed: float = 0.0


class GuiGrid:
    stack_time = 0.3
    discard_time = 0.4
    shift_time = 0.3

    def __init__(
        self,
        rect: pygame.Rect,
        grid: Grid,
    ):
        self.rect = rect
        self.grid = grid
        self._cards = [
            [GuiCard(pygame.Rect(0, 0, 0, 0)) for _ in range(COLS)]
            for _ in range(ROWS)
        ]
        self._animation: _ColumnAnimation | None = None
        # Positions left empty while a card is flying to or from them.
        self.hidden: set[tuple[int, int]] = set()

    def card_view(self, row: int, col: int) -> GuiCard:
        return self._cards[row][col]

    @property
    def animating(self) -> bool:
        return self._animation is not None

    def card_rect(self, row: int, col: int) -> pygame.Rect:
        if not 0 <= row < ROWS or not self.grid.is_active(col):
            raise ValueError("Invalid or inactive grid position")
        return self._cards[row][col].rect.copy()

    def animate_removal(
        self, col: int, cards: list[Card], destination: pygame.Rect
    ) -> None:
        if self.animating:
            raise ValueError("A column removal is already animating")
        if not 0 <= col < COLS or self.grid.is_active(col):
            raise ValueError("Column must be removed from the grid first")
        if len(cards) != ROWS:
            raise ValueError("A removed column must contain one card per row")
        if destination.width <= 0 or destination.height <= 0:
            raise ValueError("Discard destination must have a positive size")

        columns = [
            c for c in range(COLS) if c == col or self.grid.is_active(c)
        ]
        self._animation = _ColumnAnimation(
            col, list(cards), columns, destination.copy()
        )

    def delay_removal(self, delay: float) -> None:
        if self._animation is None:
            raise ValueError("There is no column removal to delay")
        self._animation.elapsed = -delay

    def update(self, dt: float) -> None:
        if not math.isfinite(dt) or dt < 0:
            raise ValueError("Animation time must be finite and non-negative")
        if self._animation is not None:
            self._animation.elapsed += dt
            if self._animation.elapsed >= (
                self.stack_time + self.discard_time + self.shift_time
            ):
                self._animation = None

    def draw(self, screen: pygame.Surface) -> None:
        if self.rect.width < COLS or self.rect.height < ROWS:
            raise ValueError("Grid rectangle is too small to draw the cards")

        gap = min(
            max(
                1, min(self.rect.width // COLS, self.rect.height // ROWS) // 10
            ),
            (self.rect.width - COLS) // (COLS - 1),
            (self.rect.height - ROWS) // (ROWS - 1),
        )
        card_width, card_height = _card_size(
            (
                (self.rect.width - gap * (COLS - 1)) // COLS,
                (self.rect.height - gap * (ROWS - 1)) // ROWS,
            )
        )

        def card_rect(col: float, row: int) -> pygame.Rect:
            return pygame.Rect(
                round(self.rect.x + col * (card_width + gap)),
                self.rect.y + row * (card_height + gap),
                card_width,
                card_height,
            )

        active_columns = [
            col for col in range(COLS) if self.grid.is_active(col)
        ]
        animation = self._animation
        shift_progress = 1.0
        if animation is not None:
            shift_progress = max(
                0.0,
                min(
                    1.0,
                    (animation.elapsed - self.stack_time - self.discard_time)
                    / self.shift_time,
                ),
            )

        for index, col in enumerate(active_columns):
            position = float(index)
            if animation is not None:
                old_position = animation.columns.index(col)
                position = (
                    old_position + (index - old_position) * shift_progress
                )
            for row in range(ROWS):
                card = self.grid[row, col]
                view = self._cards[row][col]
                view.rect = card_rect(position, row)
                view.card = card
                view.face_up = card is not None
                if (row, col) not in self.hidden:
                    view.draw(screen)

        if animation is not None and animation.elapsed < (
            self.stack_time + self.discard_time
        ):
            col_position = animation.columns.index(animation.col)
            stack_progress = max(
                0.0, min(1.0, animation.elapsed / self.stack_time)
            )
            discard_progress = max(
                0.0, (animation.elapsed - self.stack_time) / self.discard_time
            )
            for row, card in enumerate(animation.cards):
                start = card_rect(col_position, row)
                stacked = card_rect(col_position, ROWS // 2)
                stacked.move_ip(row * 2, row * 2)
                stack_rect = pygame.Rect(
                    round(start.x + (stacked.x - start.x) * stack_progress),
                    round(start.y + (stacked.y - start.y) * stack_progress),
                    card_width,
                    card_height,
                )
                target = animation.destination.move(row * 2, row * 2)
                current = pygame.Rect(
                    round(
                        stack_rect.x
                        + (target.x - stack_rect.x) * discard_progress
                    ),
                    round(
                        stack_rect.y
                        + (target.y - stack_rect.y) * discard_progress
                    ),
                    round(
                        stack_rect.width
                        + (target.width - stack_rect.width) * discard_progress
                    ),
                    round(
                        stack_rect.height
                        + (target.height - stack_rect.height)
                        * discard_progress
                    ),
                )
                view = self._cards[row][animation.col]
                view.rect = current
                view.card = card
                view.face_up = True
                if (row, animation.col) not in self.hidden:
                    view.draw(screen)
