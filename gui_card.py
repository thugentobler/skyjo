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

from game_elements import CARD_DISTRIBUTION, Card
from grid import COLS, ROWS, Grid

_SVG = "{http://www.w3.org/2000/svg}"
_TEMPLATE = Path(__file__).parent / "graphics" / "card_template.svg"
_BACK_TEMPLATE = Path(__file__).parent / "graphics" / "card_back.svg"
_RENDER_SCALE = 3

CardJob = tuple[int | None, str, tuple[int, int]]
CardPixels = tuple[bytes, tuple[int, int]]
# Pixels rendered in the background that have not been turned into surfaces.
_prepared: dict[CardJob, CardPixels] = {}


@lru_cache(maxsize=64)
def _text_vertical_offset(svg: str, target_y: float) -> float:
    root = ElementTree.fromstring(svg)
    _, _, width, height = (
        float(value) for value in root.attrib["viewBox"].split()
    )
    surface = _render(svg, (round(width), round(height)))
    bounds = surface.get_bounding_rect()
    if not bounds.height:
        raise ValueError("Card value did not render any visible text")
    return target_y - (bounds.top + bounds.height / 2)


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


@lru_cache(maxsize=32)
def _texture(size: tuple[int, int]) -> pygame.Surface:
    """Render the stained-glass pattern, which all card faces share."""
    root = ElementTree.fromstring(_template())
    pattern = _pattern_node(root)
    for child in list(root):
        if child is not pattern and child.tag not in (
            f"{_SVG}style",
            f"{_SVG}defs",
        ):
            root.remove(child)
    return _render(ElementTree.tostring(root, encoding="unicode"), size)


@lru_cache(maxsize=32)
def _background(color: str, size: tuple[int, int]) -> pygame.Surface:
    """Render the coloured card body with the pattern on it."""
    root = ElementTree.fromstring(_template())
    color_node = root.find(f"./{_SVG}rect[@x='38'][@y='36']")
    if color_node is None:
        raise ValueError("Card SVG template is missing its color")
    color_node.set("fill", f"#{color}")
    children = list(root)
    root[:] = children[: children.index(_pattern_node(root))]
    surface = _render(ElementTree.tostring(root, encoding="unicode"), size)
    surface.blit(_texture(size), (0, 0))
    return surface


def _pattern_node(root: ElementTree.Element) -> ElementTree.Element:
    pattern = root.find(f"./{_SVG}g[@clip-path='url(#inner)']")
    if pattern is None:
        raise ValueError("Card SVG template is missing its pattern")
    return pattern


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
    prepared = _prepared.pop((value, color, size), None)
    if prepared is not None:
        return pygame.image.frombytes(*prepared, "RGBA")

    root = ElementTree.fromstring(_template())
    value_node = root.find(f".//{_SVG}text[@id='value']")
    uses = root.findall(f".//{_SVG}use")
    if value_node is None or len(uses) != 4:
        raise ValueError("Card SVG template is missing its value or text uses")

    value_node.text = str(value)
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

    # The numbers and ovals go on top of the shared background and pattern.
    children = list(root)
    split = children.index(_pattern_node(root))
    definitions = [
        child
        for child in children[:split]
        if child.tag in (f"{_SVG}style", f"{_SVG}defs")
    ]
    root[:] = definitions + children[split + 1 :]
    surface = _background(color, size).copy()
    surface.blit(
        _render(ElementTree.tostring(root, encoding="unicode"), size), (0, 0)
    )
    return surface


def _render(svg: str, size: tuple[int, int]) -> pygame.Surface:
    png = resvg_py.svg_to_bytes(svg_string=svg, width=size[0], height=size[1])
    return pygame.image.load(BytesIO(png), "card.png")


@lru_cache(maxsize=32)
def _back(size: tuple[int, int]) -> pygame.Surface:
    prepared = _prepared.pop((None, "", size), None)
    if prepared is not None:
        return pygame.image.frombytes(*prepared, "RGBA")
    return _render(_BACK_TEMPLATE.read_text(encoding="utf-8"), size)


def _grid_layout(size: tuple[int, int]) -> tuple[int, tuple[int, int]]:
    """Return the gap between cards and the card size for a grid."""
    width, height = size
    gap = min(
        max(1, min(width // COLS, height // ROWS) // 10),
        (width - COLS) // (COLS - 1),
        (height - ROWS) // (ROWS - 1),
    )
    return gap, _card_size(
        (
            (width - gap * (COLS - 1)) // COLS,
            (height - gap * (ROWS - 1)) // ROWS,
        )
    )


def card_jobs(
    grid_size: tuple[int, int], card_bounds: list[tuple[int, int]]
) -> list[CardJob]:
    """List every card render the game needs; None stands for the back."""
    faces = [(None, "")] + [
        (card.value, card.color.value) for card in CARD_DISTRIBUTION
    ]
    jobs = []
    for bounds in [_grid_layout(grid_size)[1], *card_bounds]:
        width, height = _card_size(bounds)
        render_size = (width * _RENDER_SCALE, height * _RENDER_SCALE)
        jobs += [(value, color, render_size) for value, color in faces]
    return jobs


def render_card(job: CardJob) -> CardPixels:
    """Render one card to raw pixels, which can cross process boundaries."""
    value, color, size = job
    surface = _back(size) if value is None else _front(value, color, size)
    # The renderer keeps the aspect ratio, so the size can differ from the job.
    return pygame.image.tobytes(surface, "RGBA"), surface.get_size()


def add_prepared_card(job: CardJob, card: CardPixels) -> None:
    _prepared[job] = card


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
        self,
        screen: pygame.Surface,
        *,
        width: int | None = None,
        source_size: tuple[int, int] | None = None,
    ) -> None:
        """Draw the card; source_size reuses a render made for that size."""
        size = _card_size(self.rect.size)
        source = size if source_size is None else _card_size(source_size)
        render_size = (source[0] * _RENDER_SCALE, source[1] * _RENDER_SCALE)
        if self.face_up:
            if self.card is None:
                raise ValueError("A face-up card requires a game card")
            surface = _front(
                self.card.value, self.card.color.value, render_size
            )
        else:
            surface = _back(render_size)

        scaled_width = size[0]
        if width is not None and width != self.rect.width:
            if width <= 0:
                raise ValueError("Card width must be positive")
            scaled_width = max(1, round(size[0] * width / self.rect.width))
        target_size = (
            scaled_width * _RENDER_SCALE,
            size[1] * _RENDER_SCALE,
        )
        if target_size != surface.get_size():
            surface = pygame.transform.scale(surface, target_size)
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
        card: Card | None,
        start: GuiCard,
        end: GuiCard,
        *,
        reveal: bool = False,
        delay: float = 0.0,
        duration: float | None = None,
    ):
        """A card of None stays face down; delay postpones the departure."""
        self.card = card
        self.target = end
        self.reveal = reveal
        if duration is not None:
            self.duration = duration
        self.elapsed = -delay
        self._start_center = pygame.Vector2(start.rect.center)
        self._end_center = pygame.Vector2(end.rect.center)
        self._start_size = pygame.Vector2(_card_size(start.rect.size))
        self._end_size = pygame.Vector2(_card_size(end.rect.size))
        self._start_angle = start.angle
        self._end_angle = end.angle

    @property
    def started(self) -> bool:
        return self.elapsed >= 0

    @property
    def done(self) -> bool:
        return self.elapsed >= self.duration

    def update(self, dt: float) -> None:
        self.elapsed += dt

    def draw(self, screen: pygame.Surface) -> None:
        if not self.started:
            return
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
        if face_up and self.card is not None:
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
        # Positions shown face down although the card is already revealed.
        self.concealed: set[tuple[int, int]] = set()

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

        gap, (card_width, card_height) = _grid_layout(self.rect.size)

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
                view.face_up = (
                    card is not None and (row, col) not in self.concealed
                )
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
                    view.draw(screen, source_size=(card_width, card_height))
