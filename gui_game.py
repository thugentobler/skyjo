import argparse
import logging
import math
import multiprocessing
import os
import random
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import dataclass
from enum import Enum, auto
from functools import partial
from pathlib import Path

import pygame
import pygame_gui

from ai import choose_ai
from game import Action, Answer, Event, Match, Phase, Request
from game_elements import (
    CARD_DISTRIBUTION,
    blue,
    green,
    light_blue,
    red,
    yellow,
)
from genome import load_latest_genome
from grid import COLS, ROWS
from gui_card import (
    CardFlight,
    CardJob,
    CardPixels,
    GuiCard,
    GuiGrid,
    add_prepared_card,
    card_jobs,
    render_card,
)
from player import Player, UserPlayer

logger = logging.getLogger(__name__)

UI_FONT_PATH = None
UI_BOLD_FONT_PATH = None
UI_FONT_SIZE = 48
GAME_INFO_FONT_SIZE = 24
STATUS_BODY_FONT_SIZE = 24
STATUS_TITLE_FONT_SIZE = 32
WINNER_FONT_SIZE = 44
SCORE_FONT_NAME = "skyjo" if UI_FONT_PATH else "noto_sans"
TOTAL_CARDS = sum(CARD_DISTRIBUTION.values())
GRID_SIZE = (200, 240)
PILE_CARD_SIZE = (80, 100)
DRAWN_CARD_SIZE = (180, 280)
OVERLAY_CARD_SIZE = (60, 90)
CONFETTI_COLORS = tuple(
    pygame.Color(f"#{color.value}")
    for color in (blue, light_blue, green, yellow, red)
)


@dataclass
class ConfettiPiece:
    x: float
    y: float
    speed: float
    drift: float
    size: int
    color: pygame.Color
    phase: float


SCORE_THEME = {
    "#score_title": {
        "colours": {"normal_text": "#252525", "dark_bg": "#00000000"},
        "font": {"name": SCORE_FONT_NAME, "size": "34", "bold": "1"},
    },
    "#score_header": {
        "colours": {"normal_text": "#fafafa", "dark_bg": "#424242"},
        "font": {"name": SCORE_FONT_NAME, "size": "21", "bold": "1"},
    },
    "#score_round": {
        "colours": {"normal_text": "#333333", "dark_bg": "#f5f5f5"},
        "font": {"name": SCORE_FONT_NAME, "size": "19"},
    },
    "#score_total": {
        "colours": {"normal_text": "#252525", "dark_bg": "#e0e0e0"},
        "font": {"name": SCORE_FONT_NAME, "size": "19", "bold": "1"},
    },
    "#score_winner": {
        "colours": {"normal_text": f"#{red.value}", "dark_bg": "#00000000"},
        "font": {"name": SCORE_FONT_NAME, "size": "34", "bold": "1"},
    },
}
if UI_FONT_PATH:
    for score_style in SCORE_THEME.values():
        score_style["font"]["regular_path"] = UI_FONT_PATH
        if UI_BOLD_FONT_PATH:
            score_style["font"]["bold_path"] = UI_BOLD_FONT_PATH


class ScreenState(Enum):
    MENU = auto()
    AI_SETUP = auto()
    START_GAME = auto()
    RUN = auto()


class GuiGame:
    popup_hold_frames = 60
    popup_fade_frames = 15
    good_swap_difference = 10
    deal_flight_time = 0.3
    deal_interval = 0.08
    max_deal_time = 2.5

    def __init__(self, debug: bool = False):
        self.debug = debug
        self.state = ScreenState.MENU
        self.card_loading: list[Future[CardPixels]] = []

        self.event_handlers = {
            ScreenState.MENU: self.handle_menu_event,
            ScreenState.AI_SETUP: self.handle_ai_setup_event,
            ScreenState.RUN: self.handle_run_event,
        }

        self.draw_handlers = {
            ScreenState.MENU: self.draw_menu,
            ScreenState.AI_SETUP: self.draw_ai_setup,
            ScreenState.RUN: self.draw_run,
        }

    def run(self):
        # pygame setup
        pygame.init()
        icon_path = Path(__file__).parent / "graphics" / "app_icon.png"
        icon = pygame.image.load(icon_path)
        pygame.display.set_icon(pygame.transform.smoothscale(icon, (64, 64)))
        self.screen = pygame.display.set_mode((1280, 720))
        self.clock = pygame.time.Clock()
        self.score_ui = pygame_gui.UIManager(
            (1280, 720), SCORE_THEME, enable_live_theme_updates=False
        )

        # Load once, rather than loading the image every frame.
        background_path = Path(__file__).parent / "graphics/logo.png"
        title = pygame.image.load(background_path).convert_alpha()
        title = pygame.transform.smoothscale(title, (500, 180))
        self.title_rect = title.get_rect(center=(640, 180))

        font = pygame.font.Font(UI_FONT_PATH, UI_FONT_SIZE)
        self.game_info_font = pygame.font.Font(
            UI_FONT_PATH, GAME_INFO_FONT_SIZE
        )
        self.status_body_font = pygame.font.Font(
            UI_FONT_PATH, STATUS_BODY_FONT_SIZE
        )
        self.status_title_font = pygame.font.Font(
            UI_BOLD_FONT_PATH or UI_FONT_PATH, STATUS_TITLE_FONT_SIZE
        )
        if not UI_BOLD_FONT_PATH:
            self.status_title_font.set_bold(True)
        self.winner_font = pygame.font.Font(
            UI_BOLD_FONT_PATH or UI_FONT_PATH, WINNER_FONT_SIZE
        )
        if not UI_BOLD_FONT_PATH:
            self.winner_font.set_bold(True)
        self.singleplayer = pygame.Rect(490, 350, 300, 70)
        self.twoplayer = pygame.Rect(490, 450, 300, 70)
        self.quit_button = pygame.Rect(490, 550, 300, 70)
        self.quit_button_small = pygame.Rect(1140, 20, 120, 50)
        self.continue_button = pygame.Rect(490, 450, 300, 70)
        self.back_button = pygame.Rect(490, 550, 300, 70)
        self.ai_input_box = pygame.Rect(548, 337, 132, 64)
        self.ai_increase_button = pygame.Rect(690, 337, 42, 30)
        self.ai_decrease_button = pygame.Rect(690, 371, 42, 30)
        self.keep_rect = pygame.Rect(490, 475, 140, 60)
        self.discard_rect = pygame.Rect(650, 475, 140, 60)
        self.show_scores_rect = pygame.Rect(530, 330, 220, 60)
        self.restart_rect = pygame.Rect(390, 475, 230, 60)
        self.next_game_rect = pygame.Rect(660, 475, 230, 60)

        self.human_players = 0
        self.ai_players = 0

        self.ai_input = ""
        self.ai_input_focused = True
        self.error = ""
        self.running = True
        self.game_finished = False

        # Load once, rather than loading the image every frame.
        background_path = Path(__file__).parent / "graphics/background.png"
        background = pygame.image.load(background_path).convert()
        self.background = pygame.transform.smoothscale(background, (1280, 720))

        executor = self.load_cards_in_background()

        while self.running:
            for event in pygame.event.get():
                self.log_event(event)
                if event.type == pygame.QUIT:
                    self.running = False
                else:
                    previous_state = self.state
                    self.event_handlers[self.state](event)
                    if self.state != previous_state:
                        logger.info(
                            "Screen changed: %s -> %s",
                            previous_state.name,
                            self.state.name,
                        )

            if self.state == ScreenState.RUN:
                self.update_game()

            # Draw background and title if not in game run state
            self.screen.fill("gray")
            self.screen.blit(self.background, (0, 0))
            if self.state != ScreenState.RUN:
                self.screen.blit(title, self.title_rect)
            self.draw_handlers[self.state](font)

            pygame.display.flip()
            self.clock.tick(60)

        executor.shutdown(wait=False, cancel_futures=True)
        pygame.quit()

    def load_cards_in_background(self) -> ProcessPoolExecutor:
        """Render all cards in other processes so the menu stays responsive."""
        # Leave one core free for the game itself.
        workers = max(1, min(4, (os.cpu_count() or 2) - 1))
        executor = ProcessPoolExecutor(max_workers=workers)

        def store(job: CardJob, future: Future[CardPixels]) -> None:
            if future.cancelled():
                return
            error = future.exception()
            if error is None:
                add_prepared_card(job, future.result())
            else:
                # The card is then rendered when it is first drawn.
                logger.warning("Could not preload card %s: %s", job, error)

        self.card_loading = []
        for job in card_jobs(
            GRID_SIZE,
            [PILE_CARD_SIZE, DRAWN_CARD_SIZE, OVERLAY_CARD_SIZE],
        ):
            future = executor.submit(render_card, job)
            future.add_done_callback(partial(store, job))
            self.card_loading.append(future)
        return executor

    def wait_for_cards(self):
        if all(future.done() for future in self.card_loading):
            return
        self.screen.blit(self.background, (0, 0))
        loading = self.status_title_font.render(
            "Loading cards...", True, "black"
        )
        self.screen.blit(loading, loading.get_rect(center=(640, 360)))
        pygame.display.flip()
        while not all(future.done() for future in self.card_loading):
            pygame.event.pump()
            pygame.time.wait(20)

    def buttons_for_state(self):
        if self.state == ScreenState.MENU:
            return [
                (self.singleplayer, "Singleplayer"),
                (self.twoplayer, "Two Player"),
                (self.quit_button, "Quit"),
            ]
        if self.state == ScreenState.AI_SETUP:
            return [
                (self.continue_button, "Start"),
                (self.back_button, "Back"),
            ]
        if self.state == ScreenState.RUN:
            if (
                self.game_finished
                and isinstance(self.msg, Event)
                and self.msg.phase == Phase.FINAL_SCORE
            ):
                if not self.show_scoreboard:
                    return [
                        (self.quit_button_small, "Menu"),
                        (self.show_scores_rect, "Show scores"),
                    ]
                buttons = [(self.restart_rect, "Start again")]
                if not self.match.is_over:
                    buttons.append((self.next_game_rect, "Next game"))
                return buttons
            buttons = [(self.quit_button_small, "Menu")]
            if (
                not self.game_finished
                and isinstance(self.msg, Request)
                and self.msg.player.is_user
                and self.msg.phase == Phase.KEEP_OR_DISCARD
            ):
                if Action.KEEP in self.msg.options:
                    buttons.append((self.keep_rect, "Keep"))
                if Action.DISCARD in self.msg.options:
                    buttons.append((self.discard_rect, "Discard"))
            return buttons
        return []

    def start_from_ai_setup(self):
        if (
            self.ai_input
            and int(self.ai_input) <= 8 - self.human_players
            and int(self.ai_input) + self.human_players >= 2
        ):
            self.ai_players = int(self.ai_input)
            self.error = ""
            self.start_game()
        else:
            self.error = (
                f"Enter a number from 0 to {8 - self.human_players} "
                "and ensure total players >= 2."
            )

    def start_game(self):
        self.wait_for_cards()
        self.state = ScreenState.RUN
        players: list[Player] = [
            UserPlayer(f"Player {i+1}") for i in range(self.human_players)
        ]
        players += [
            Player(f"AI Player {i+1}", load_latest_genome())
            for i in range(self.ai_players)
        ]
        self.match = Match(players)
        self.start_round()

    def start_round(self):
        self.state = ScreenState.RUN
        self.score_ui.clear_and_reset()
        self.game = self.match.start_round()
        self.game_finished = False
        self.show_scoreboard = False
        self.confetti_particles: list[ConfettiPiece] = []
        self.flights: list[CardFlight] = []
        self.popup: pygame.Surface | None = None
        self.popup_frame = 0

        self.grid_views = [
            GuiGrid(pygame.Rect((0, 0), GRID_SIZE), player.grid)
            for player in self.game.players
        ]
        self.deck_rect = pygame.Rect((565, 300), PILE_CARD_SIZE)
        self.discard_pile_rect = pygame.Rect((665, 300), PILE_CARD_SIZE)
        self.deck_view = GuiCard(self.deck_rect)
        self.discard_pile_view = GuiCard(self.discard_pile_rect, face_up=True)
        self.drawn_card_view = GuiCard(
            pygame.Rect((550, 165), DRAWN_CARD_SIZE), face_up=True
        )
        self.drawn_card_overlay = GuiCard(
            pygame.Rect((610, 190), OVERLAY_CARD_SIZE), face_up=True
        )

        self.gen = self.game.play()
        self.msg = next(self.gen)

        # The deal starts after the first draw has positioned the grids.
        self.deal_pending = True
        self.dealing: list[tuple[CardFlight, GuiGrid, tuple[int, int]]] = []
        for grid_view in self.grid_views:
            grid_view.hidden = {
                (row, col) for row in range(ROWS) for col in range(COLS)
            }

    def start_deal(self):
        """Fly the cards from the deck to the grids, one player at a time."""
        self.deal_pending = False
        cells = [
            (grid_view, (row, col))
            for row in range(ROWS)
            for col in range(COLS)
            for grid_view in self.grid_views
        ]
        interval = min(self.deal_interval, self.max_deal_time / len(cells))
        for index, (grid_view, position) in enumerate(cells):
            flight = CardFlight(
                None,
                self.deck_view,
                grid_view.card_view(*position),
                delay=index * interval,
                duration=self.deal_flight_time,
            )
            self.flights.append(flight)
            self.dealing.append((flight, grid_view, position))
            if grid_view.grid[position] is not None:
                grid_view.concealed.add(position)
        # The first discard card is turned over once everyone has cards.
        self.flights.append(
            CardFlight(
                self.game.discard_pile.top_card,
                self.deck_view,
                self.discard_pile_view,
                reveal=True,
                delay=len(cells) * interval,
            )
        )

    def reveal_starting_cards(self):
        for grid_view in self.grid_views:
            for row, col in grid_view.concealed:
                cell = grid_view.card_view(row, col)
                grid_view.hidden.add((row, col))
                self.flights.append(
                    CardFlight(
                        grid_view.grid[row, col], cell, cell, reveal=True
                    )
                )
            grid_view.concealed.clear()

    @property
    def animating(self) -> bool:
        return (
            self.deal_pending
            or bool(self.flights)
            or any(grid_view.animating for grid_view in self.grid_views)
        )

    def update_game(self):
        # A huge time step finishes every animation on the next frame.
        # The cap stops a slow frame, such as card loading, skipping the deal.
        dt = 60.0 if self.debug else min(0.1, self.clock.get_time() / 1000)
        if self.deal_pending:
            return
        for grid_view in self.grid_views:
            grid_view.update(dt)
        for flight in self.flights:
            flight.update(dt)
        self.flights = [flight for flight in self.flights if not flight.done]
        for flight, grid_view, position in self.dealing:
            if flight.done:
                grid_view.hidden.discard(position)
        self.dealing = [deal for deal in self.dealing if not deal[0].done]
        if not self.flights:
            for grid_view in self.grid_views:
                grid_view.hidden.clear()
            self.reveal_starting_cards()

        if self.animating:
            return

        if self.game_finished:
            return

        if isinstance(self.msg, Request):
            # A human request stays unchanged until there is input.
            if not self.msg.player.is_user:
                self.send_answer(choose_ai(self.msg, self.game))
        elif self.msg.phase == Phase.FINAL_SCORE:
            self.match.record_round()
            self.game_finished = True
            self.create_scoreboard()
        else:
            try:
                self.advance()
            except StopIteration:
                self.game_finished = True

    def handle_run_event(self, event: pygame.event.Event):
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        if (
            self.game_finished
            and isinstance(self.msg, Event)
            and self.msg.phase == Phase.FINAL_SCORE
        ):
            if not self.show_scoreboard:
                if self.show_scores_rect.collidepoint(event.pos):
                    self.show_scoreboard = True
                    if self.match.is_over:
                        self.start_confetti()
                elif self.quit_button_small.collidepoint(event.pos):
                    self.gen.close()
                    self.state = ScreenState.MENU
            elif self.restart_rect.collidepoint(event.pos):
                self.gen.close()
                self.score_ui.clear_and_reset()
                self.state = ScreenState.MENU
            elif not self.match.is_over and self.next_game_rect.collidepoint(
                event.pos
            ):
                self.gen.close()
                self.start_round()
            return
        if self.quit_button_small.collidepoint(event.pos):
            self.gen.close()
            self.state = ScreenState.MENU
            return
        if (
            self.game_finished
            or not isinstance(self.msg, Request)
            or self.animating
        ):
            return
        if not self.msg.player.is_user:
            return

        answer = self.answer_from_click(event.pos, self.msg)

        if answer is not None and answer in self.msg.options:
            self.send_answer(answer)

    def check_good_swap(self, event: Event):
        difference = (
            event.data["replaced_card"].value - event.data["card"].value
        )
        if (
            event.data["player"].is_user
            and difference >= self.good_swap_difference
        ):
            self.show_popup(f"Da hani gad {difference} Pünkt gsparet!")

    def show_popup(self, message: str):
        """Show a message that stays for a while and then fades out."""
        text = pygame.font.Font(UI_FONT_PATH, UI_FONT_SIZE).render(
            message, True, "black"
        )
        self.popup = self.create_speech_bubble(
            text.get_width(), text.get_height()
        )
        self.popup.blit(
            text, text.get_rect(center=self.popup.get_rect().center)
        )
        self.popup_frame = 0

    def create_speech_bubble(
        self, text_width: int, text_height: int
    ) -> pygame.Surface:
        """Draw a green comic speech bubble around a centered text area."""
        fill = pygame.Color(f"#{green.value}")
        border = fill.lerp("black", 0.35)
        scale = 3  # draw large and shrink afterwards for smooth edges
        width = (text_width * 5 // 4 + 60) * scale
        height = (text_height * 3 + 20) * scale
        margin = 45 * scale
        size = (width + 2 * margin, height + 2 * margin)
        surface = pygame.Surface(size, pygame.SRCALPHA)
        body = pygame.Rect(margin, margin, width, height)
        # The tail starts inside the oval and points to the bottom right.
        tail = [
            (body.x + width * 0.66, body.y + height * 0.8),
            (body.x + width * 0.82, body.y + height * 0.75),
            (body.x + width * 0.92, body.bottom + 36 * scale),
        ]

        def silhouette(color, grow, offset=(0, 0)):
            points = [(x + offset[0], y + offset[1]) for x, y in tail]
            rect = body.move(offset).inflate(2 * grow, 2 * grow)
            pygame.draw.ellipse(surface, color, rect)
            pygame.draw.polygon(surface, color, points)
            if grow:
                pygame.draw.lines(surface, color, True, points, 2 * grow)
                for point in points:
                    pygame.draw.circle(surface, color, point, grow)

        outline = 6 * scale
        silhouette(border, outline, (-8 * scale, 10 * scale))  # drop shadow
        silhouette(border, outline)
        silhouette(fill, 0)

        # Motion lines at the top left and on the right side
        for gap, start, end in ((16, 112, 142), (30, 118, 138), (18, 12, 38)):
            arc = body.inflate(2 * gap * scale, 2 * gap * scale)
            points = [
                (
                    arc.centerx + arc.width / 2 * math.cos(math.radians(a)),
                    arc.centery - arc.height / 2 * math.sin(math.radians(a)),
                )
                for a in range(start, end + 1, 2)
            ]
            pygame.draw.lines(surface, border, False, points, 4 * scale)
            for point in (points[0], points[-1]):
                pygame.draw.circle(surface, border, point, 2 * scale)

        return pygame.transform.smoothscale(
            surface, (size[0] // scale, size[1] // scale)
        )

    def draw_popup(self):
        if self.popup is None:
            return
        fade_frame = max(0, self.popup_frame - self.popup_hold_frames)
        if fade_frame >= self.popup_fade_frames:
            self.popup = None
            return
        self.popup.set_alpha(255 - 255 * fade_frame // self.popup_fade_frames)
        self.screen.blit(self.popup, self.popup.get_rect(center=(640, 240)))
        self.popup_frame += 1

    def send_answer(self, answer):
        request = self.msg
        if not isinstance(request, Request):
            raise TypeError("Cannot answer a game event")
        try:
            self.advance(answer)
        except StopIteration:
            self.game_finished = True
            return
        self.animate_answer(request, answer)

    def advance(self, answer: Answer | None = None):
        self.msg = next(self.gen) if answer is None else self.gen.send(answer)
        # Start right away, before the removed column disappears on screen.
        if (
            isinstance(self.msg, Event)
            and self.msg.phase == Phase.COLUMN_REMOVED
        ):
            player = self.msg.data["player"]
            self.grid_views[self.game.players.index(player)].animate_removal(
                self.msg.data["col"],
                self.msg.data["cards"],
                self.discard_pile_rect,
            )

    def animate_answer(self, request: Request, answer: Answer):
        """Fly the cards that were moved by the answer to a request."""
        # A human sees a card drawn from the deck enlarged.
        held_view = (
            self.drawn_card_view
            if request.player.is_user
            and request.phase == Phase.KEEP_OR_DISCARD
            else self.drawn_card_overlay
        )
        if isinstance(self.msg, Event) and self.msg.phase == Phase.CARD_DRAWN:
            from_deck = answer == Action.DRAW_FROM_DECK
            card = self.msg.data["card"]
            if from_deck and request.player.is_user and card.value == 12:
                self.show_popup("Da isch au no e Pfund Note!")
            target = (
                self.drawn_card_view
                if from_deck and request.player.is_user
                else self.drawn_card_overlay
            )
            self.flights.append(
                CardFlight(
                    card,
                    self.deck_view if from_deck else self.discard_pile_view,
                    target,
                    reveal=from_deck,
                )
            )
        elif (
            isinstance(self.msg, Event) and self.msg.phase == Phase.CARD_PLACED
        ):
            self.check_good_swap(self.msg)
            row, col = self.msg.data["position"]
            grid_view = self.grid_views[
                self.game.players.index(request.player)
            ]
            cell = grid_view.card_view(row, col)
            grid_view.hidden.add((row, col))
            # The cell still has the face from before the card was replaced.
            self.flights += [
                CardFlight(
                    self.msg.data["replaced_card"],
                    cell,
                    self.discard_pile_view,
                    reveal=not cell.face_up,
                ),
                CardFlight(
                    self.msg.data["card"], self.drawn_card_overlay, cell
                ),
            ]
        elif request.phase == Phase.CHOOSE_FACE_DOWN_CARD:
            self.animate_reveal(request, answer)
        elif request.card is not None:
            if answer == Action.DISCARD:
                self.flights.append(
                    CardFlight(request.card, held_view, self.discard_pile_view)
                )
            elif (
                answer == Action.KEEP
                and held_view is not self.drawn_card_overlay
            ):
                self.flights.append(
                    CardFlight(
                        request.card, held_view, self.drawn_card_overlay
                    )
                )

    def animate_reveal(self, request: Request, position: Answer):
        """Flip a revealed card in place, before any column removal."""
        if not isinstance(position, tuple):
            raise TypeError("A revealed card needs a grid position")
        row, col = position
        grid_view = self.grid_views[self.game.players.index(request.player)]
        removed = None
        if (
            isinstance(self.msg, Event)
            and self.msg.phase == Phase.COLUMN_REMOVED
        ):
            removed = self.msg.data["cards"]
        card = (
            request.player.grid[row, col] if removed is None else removed[row]
        )
        if card is None:
            raise ValueError("A revealed card must be face up")
        if removed is not None:
            grid_view.delay_removal(CardFlight.duration)
        cell = grid_view.card_view(row, col)
        grid_view.hidden.add((row, col))
        self.flights.append(CardFlight(card, cell, cell, reveal=True))

    def answer_from_click(self, pos, request: Request) -> Answer | None:
        if not request.player.is_user:
            return None
        for option in request.options:
            if self.option_rect(option, request).collidepoint(pos):
                return option
        return None

    def option_rect(self, option: Answer, request: Request) -> pygame.Rect:
        if option == Action.DRAW_FROM_DECK:
            return self.deck_rect
        elif option == Action.DRAW_FROM_DISCARD:
            return self.discard_pile_rect
        elif option == Action.KEEP:
            return self.keep_rect
        elif option == Action.DISCARD:
            return self.discard_rect
        elif isinstance(option, tuple):
            row, col = option
            player_index = self.game.players.index(request.player)
            return self.grid_views[player_index].card_rect(row, col)

        raise ValueError(f"Unknown option: {option}")

    def handle_ai_setup_event(self, event: pygame.event.Event):
        if event.type == pygame.KEYDOWN and self.ai_input_focused:
            if event.key == pygame.K_BACKSPACE:
                self.ai_input = self.ai_input[:-1]
                self.error = ""
            elif event.key in (pygame.K_UP, pygame.K_DOWN):
                self.adjust_ai_count(1 if event.key == pygame.K_UP else -1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.start_from_ai_setup()
            elif event.unicode in "0123456789" and event.unicode:
                self.ai_input = event.unicode
                self.error = ""

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.ai_input_box.collidepoint(event.pos):
                self.ai_input_focused = True
            elif self.ai_increase_button.collidepoint(event.pos):
                self.ai_input_focused = True
                self.adjust_ai_count(1)
            elif self.ai_decrease_button.collidepoint(event.pos):
                self.ai_input_focused = True
                self.adjust_ai_count(-1)
            elif self.continue_button.collidepoint(event.pos):
                self.start_from_ai_setup()
            elif self.back_button.collidepoint(event.pos):
                self.state = ScreenState.MENU
            else:
                self.ai_input_focused = False

    def adjust_ai_count(self, change):
        count = int(self.ai_input) if self.ai_input else 0
        self.ai_input = str(
            max(0, min(8 - self.human_players, count + change))
        )
        self.error = ""

    def handle_menu_event(self, event: pygame.event.Event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.singleplayer.collidepoint(event.pos):
                self.human_players = 1
                self.ai_input = "0"
                self.state = ScreenState.AI_SETUP
                self.ai_input_focused = True
            elif self.twoplayer.collidepoint(event.pos):
                self.human_players = 2
                self.ai_input = "0"
                self.state = ScreenState.AI_SETUP
                self.ai_input_focused = True
            elif self.quit_button.collidepoint(event.pos):
                self.running = False
            elif self.back_button.collidepoint(event.pos):
                self.state = ScreenState.MENU

    def draw_menu(self, font):
        self.draw_common_buttons(self.buttons_for_state())

    def draw_ai_setup(self, font):
        prompt = self.status_title_font.render(
            f"AI players (0 to {8 - self.human_players})",
            True,
            "black",
        )
        self.screen.blit(prompt, prompt.get_rect(center=(640, 300)))
        border = f"#{blue.value}" if self.ai_input_focused else "darkgray"
        self.draw_bordered_background(
            self.ai_input_box, "white", border, border_radius=8, border_width=3
        )
        value = self.status_title_font.render(self.ai_input, True, "black")
        self.screen.blit(
            value, value.get_rect(center=self.ai_input_box.center)
        )

        mouse_pos = pygame.mouse.get_pos()
        for rect, direction in (
            (self.ai_increase_button, -1),
            (self.ai_decrease_button, 1),
        ):
            color = "white" if rect.collidepoint(mouse_pos) else "lightgray"
            self.draw_bordered_background(
                rect, color, "dimgray", border_radius=6, border_width=2
            )
            x, y = rect.center
            pygame.draw.polygon(
                self.screen,
                "black",
                [
                    (x, y + direction * 7),
                    (x - 7, y - direction * 4),
                    (x + 7, y - direction * 4),
                ],
            )
        if self.error:
            message = self.status_title_font.render(
                self.error, True, "darkred"
            )
            self.screen.blit(message, message.get_rect(center=(640, 425)))
        self.draw_common_buttons(self.buttons_for_state())

    def draw_run(self, font):
        round_finished = (
            isinstance(self.msg, Event)
            and self.msg.phase == Phase.FINAL_SCORE
            and self.game_finished
        )
        show_final_scores = round_finished and self.show_scoreboard

        # Implement your drawing logic for the run state here.
        # This is a placeholder implementation.
        table_center = self.screen.get_rect().center

        # Number of players sets the table arrangement
        if self.game.n_players <= 5:
            # Table is round
            self.table = pygame.Rect(0, 0, 700, 700)
            self.table.center = table_center
        else:
            # Table is rectangular for more than 5 players
            self.table = pygame.Rect(0, 0, 1100, 700)
            self.table.center = table_center

        # Draw Deck and Discard Pile
        # Keep showing the old top card until flying cards have landed.
        incoming = sum(
            flight.target is self.discard_pile_view for flight in self.flights
        )
        if self.game.discard_pile.count and not incoming:
            self.discard_pile_view.card = self.game.discard_pile.top_card
        for view, count in (
            (self.deck_view, self.game.deck.count),
            (self.discard_pile_view, self.game.discard_pile.count - incoming),
        ):
            if count and not round_finished:
                depth = 14 * (count - 1) // (TOTAL_CARDS - 1)
                if count > 1:
                    view.draw_stack(self.screen, max(2, depth))
                view.draw(self.screen)

        pile_bounds = self.deck_rect.union(self.discard_pile_rect).inflate(
            16, 32
        )
        # While dealing, the counts follow the cards that have left the deck.
        deck_count = self.game.deck.count
        discard_count = self.game.discard_pile.count
        if self.dealing:
            deck_count += sum(not flight.started for flight in self.flights)
            discard_count -= incoming
        for rect, label, count in (
            (self.deck_rect, "Deck", deck_count),
            (self.discard_pile_rect, "Discard", discard_count),
        ):
            text = self.game_info_font.render(
                f"{label}: {count}", True, "black"
            )
            text_rect = text.get_rect(midtop=(rect.centerx, rect.bottom + 24))
            pile_bounds.union_ip(self.game_info_background_rect(text_rect))
            if not round_finished:
                self.draw_game_info(text, text_rect)

        # Draw player hands around the table
        if self.game.n_players in (4, 5):
            left = table_center[0] - 270
            right = table_center[0] + 270
            top = table_center[1] - 185
            bottom = table_center[1] + 185
            hand_centers = [
                (right, top),
                (right, bottom),
                (left, bottom),
                (left, top),
            ]
            if self.game.n_players == 5:
                hand_centers.insert(
                    0, (table_center[0] + 500, table_center[1])
                )
        elif self.game.n_players <= 5:
            hand_centers = [
                (
                    table_center[0]
                    + int(self.table.width // 2 * 0.65 * math.cos(angle)),
                    table_center[1]
                    + int(self.table.height // 2 * 0.65 * math.sin(angle)),
                )
                for angle in (
                    2 * math.pi * i / self.game.n_players
                    for i in range(self.game.n_players)
                )
            ]
        else:
            top_count = (self.game.n_players - 2) // 2
            bottom_count = self.game.n_players - 2 - top_count
            hand_centers = [(self.table.right - 50, self.table.centery)]
            hand_centers += [
                (
                    self.table.left
                    + self.table.width * i // (bottom_count + 1),
                    self.table.bottom - 95,
                )
                for i in range(bottom_count, 0, -1)
            ]
            hand_centers.append((self.table.left + 50, self.table.centery))
            hand_centers += [
                (
                    self.table.left + self.table.width * i // (top_count + 1),
                    self.table.top + 135,
                )
                for i in range(1, top_count + 1)
            ]

        for player, grid_view, hand_center in zip(
            self.game.players, self.grid_views, hand_centers
        ):
            name = self.game_info_font.render(player.name, True, "black")
            name_gap = 16
            hand_rect = grid_view.rect
            hand_rect.center = hand_center
            # Leave room for the name and its background at the top edge.
            hand_rect.top = max(
                hand_rect.top, name.get_height() + name_gap + 7
            )
            name_rect = name.get_rect(
                midbottom=(hand_rect.centerx, hand_rect.top - name_gap)
            )
            hand_bounds = hand_rect.union(
                self.game_info_background_rect(name_rect)
            )
            if hand_bounds.colliderect(pile_bounds):
                if hand_bounds.centerx < pile_bounds.centerx:
                    hand_rect.x -= hand_bounds.right - pile_bounds.left + 8
                else:
                    hand_rect.x += pile_bounds.right - hand_bounds.left + 8
                name_rect.midbottom = (
                    hand_rect.centerx,
                    hand_rect.top - name_gap,
                )
            grid_view.draw(self.screen)
            self.draw_game_info(name, name_rect)

        if self.deal_pending:
            self.start_deal()

        self.draw_hover_highlight()

        # A human's card under keep-or-discard is shown enlarged below instead.
        if (
            not self.game_finished
            and not self.flights
            and isinstance(self.msg, Request)
            and self.msg.card is not None
            and not (
                self.msg.player.is_user
                and self.msg.phase == Phase.KEEP_OR_DISCARD
            )
        ):
            self.drawn_card_overlay.card = self.msg.card
            self.drawn_card_overlay.draw(self.screen)

        # Draw the keep-or-discard panel if applicable
        if (
            not self.game_finished
            and isinstance(self.msg, Request)
            and self.msg.player.is_user
            and self.msg.phase == Phase.KEEP_OR_DISCARD
        ):
            if self.msg.card is None:
                raise ValueError("Keep-or-discard request must include a card")
            panel = pygame.Rect(460, 110, 360, 450)
            pygame.draw.rect(self.screen, "lightgray", panel, border_radius=14)
            pygame.draw.rect(
                self.screen, "dimgray", panel, width=3, border_radius=14
            )
            self.drawn_card_view.card = self.msg.card
            self.drawn_card_view.draw(self.screen)

        for flight in self.flights:
            flight.draw(self.screen)

        if self.game.is_final_round and not self.game_finished:
            message = font.render("Last round!", True, "black")
            self.screen.blit(message, message.get_rect(center=(640, 40)))

        if show_final_scores and isinstance(self.msg, Event):
            self.draw_final_scores()
            if self.match.is_over:
                self.draw_confetti()
        else:
            self.draw_game_status()
        self.draw_common_buttons(self.buttons_for_state())
        self.draw_popup()

    def draw_hover_highlight(self):
        """Outline the clickable deck, discard pile or card under the mouse."""
        if (
            self.game_finished
            or not isinstance(self.msg, Request)
            or not self.msg.player.is_user
            or self.animating
        ):
            return

        mouse_pos = pygame.mouse.get_pos()
        for option in self.msg.options:
            # Keep and discard are buttons with their own hover effect.
            if option in (Action.KEEP, Action.DISCARD):
                continue
            rect = self.option_rect(option, self.msg)
            if rect.collidepoint(mouse_pos):
                pygame.draw.rect(
                    self.screen,
                    "gold",
                    rect.inflate(8, 8),
                    width=3,
                    border_radius=5,
                )
                return

    def game_info_background_rect(self, text_rect):
        background = text_rect.inflate(12, 6)
        background.clamp_ip(self.screen.get_rect().inflate(-8, -8))
        return background

    def draw_game_info(self, text, text_rect):
        background = self.game_info_background_rect(text_rect)
        self.draw_bordered_background(
            background,
            (250, 249, 242),
            (62, 68, 163),
            border_radius=6,
            border_width=2,
        )
        self.screen.blit(text, text.get_rect(center=background.center))

    def draw_game_status(self):
        if self.game_finished:
            lines = ("Round over.", "Select Show scores.")
        elif self.deal_pending or self.dealing:
            lines = ("New round", "Dealing cards...")
        elif isinstance(self.msg, Event) and self.msg.phase in (
            Phase.CARD_DRAWN,
            Phase.CARD_PLACED,
            Phase.COLUMN_REMOVED,
        ):
            descriptions = {
                Phase.CARD_DRAWN: "Drawing a card.",
                Phase.CARD_PLACED: "Placing the card.",
                Phase.COLUMN_REMOVED: "Removing a column.",
            }
            lines = (
                f"{self.msg.data['player'].name}'s turn",
                descriptions[self.msg.phase],
            )
        elif isinstance(self.msg, Request):
            player = self.msg.player
            if player.is_user:
                prompts = {
                    Phase.CHOOSE_PILE: ("Choose the deck", "or discard pile."),
                    Phase.KEEP_OR_DISCARD: (
                        "Keep or discard",
                        "the drawn card.",
                    ),
                    Phase.CHOOSE_POSITION: ("Choose a card", "to replace."),
                    Phase.CHOOSE_FACE_DOWN_CARD: (
                        "Choose a face-down",
                        "card to reveal.",
                    ),
                }
                lines = (f"{player.name}'s turn", *prompts[self.msg.phase])
            else:
                lines = (f"{player.name}'s turn", "Taking a turn...")
        else:
            lines = ("Updating game...",)

        panel = pygame.Rect(10, 10, 240, 108)
        pygame.draw.rect(
            self.screen, (36, 44, 67), panel.move(4, 4), border_radius=12
        )
        pygame.draw.rect(self.screen, (250, 249, 242), panel, border_radius=12)
        pygame.draw.rect(
            self.screen, (62, 68, 163), panel, width=2, border_radius=12
        )
        pygame.draw.line(
            self.screen,
            (207, 211, 227),
            (panel.left + 14, panel.top + 44),
            (panel.right - 14, panel.top + 44),
            2,
        )

        title = self.status_title_font.render(lines[0], True, (38, 44, 83))
        self.screen.blit(title, (panel.x + 14, panel.y + 10))
        for index, line in enumerate(lines[1:]):
            text = self.status_body_font.render(line, True, (63, 67, 78))
            self.screen.blit(text, (panel.x + 14, panel.y + 53 + index * 22))

    def create_scoreboard(self):
        rows = [
            ["Player", *(player.name for player in self.match.players)],
            ["Round", *(str(score) for score in self.match.round_scores[-1])],
            ["Total", *(str(score) for score in self.match.totals)],
        ]
        table = pygame.Rect(130, 225, 1020, 150)
        columns = len(self.match.players) + 1
        row_styles = ("#score_header", "#score_round", "#score_total")
        for row_index, values in enumerate(rows):
            for col_index, value in enumerate(values):
                left = table.left + table.width * col_index // columns
                right = table.left + table.width * (col_index + 1) // columns
                pygame_gui.elements.UILabel(
                    pygame.Rect(
                        left + 2,
                        table.top + row_index * 50 + 2,
                        right - left - 4,
                        46,
                    ),
                    value,
                    manager=self.score_ui,
                    object_id=row_styles[row_index],
                )

    def start_confetti(self):
        self.confetti_particles = [
            ConfettiPiece(
                x=random.uniform(0, self.screen.get_width()),
                y=random.uniform(
                    -self.screen.get_height(), self.screen.get_height()
                ),
                speed=random.uniform(55, 125),
                drift=random.uniform(-22, 22),
                size=random.randint(4, 7),
                color=random.choice(CONFETTI_COLORS),
                phase=random.uniform(0, math.tau),
            )
            for _ in range(72)
        ]

    def draw_confetti(self):
        delta = self.clock.get_time() / 1000
        ticks = pygame.time.get_ticks() / 250

        for piece in self.confetti_particles:
            piece.y += piece.speed * delta
            piece.x = (piece.x + piece.drift * delta) % self.screen.get_width()
            if piece.y > self.screen.get_height():
                piece.y = random.uniform(-30, -8)
                piece.x = random.uniform(0, self.screen.get_width())

            tilt = math.sin(ticks + piece.phase) * piece.size / 2
            x, y = round(piece.x), round(piece.y)
            points = (
                (round(x - piece.size / 2 + tilt), y - piece.size),
                (round(x + piece.size / 2 + tilt), y - piece.size),
                (round(x + piece.size / 2 - tilt), y + piece.size),
                (round(x - piece.size / 2 - tilt), y + piece.size),
            )
            pygame.draw.polygon(self.screen, piece.color, points)

    def draw_final_scores(self):
        panel = pygame.Rect(110, 150, 1060, 410)
        pygame.draw.rect(
            self.screen, (36, 36, 36), panel.move(4, 4), border_radius=12
        )
        pygame.draw.rect(self.screen, (250, 250, 250), panel, border_radius=12)
        pygame.draw.rect(
            self.screen, (66, 66, 66), panel, width=2, border_radius=12
        )
        pygame.draw.line(
            self.screen, (200, 200, 200), (130, 218), (1150, 218), 2
        )
        pygame.draw.rect(
            self.screen,
            (200, 200, 200),
            (130, 225, 1020, 150),
            border_radius=6,
        )
        self.score_ui.update(self.clock.get_time() / 1000)
        self.score_ui.draw_ui(self.screen)

        title = "Match over" if self.match.is_over else "Round scores"
        title_text = self.status_title_font.render(title, True, (37, 37, 37))
        self.screen.blit(title_text, title_text.get_rect(center=(640, 190)))

        if self.match.is_over:
            best = min(self.match.totals)
            winners = [
                player.name
                for player, total in zip(self.match.players, self.match.totals)
                if total == best
            ]
            title = "Winners" if len(winners) != 1 else "Winner"
            winner_text = self.winner_font.render(
                f"{title}: {', '.join(winners)}",
                True,
                pygame.Color(f"#{red.value}"),
            )
            self.screen.blit(
                winner_text,
                winner_text.get_rect(center=(640, 415)),
            )

    def draw_bordered_background(
        self, rect, color, border_color, border_radius, border_width
    ):
        pygame.draw.rect(
            self.screen,
            border_color,
            rect.move(4, 4),
            border_radius=border_radius,
        )
        pygame.draw.rect(self.screen, color, rect, border_radius=border_radius)
        pygame.draw.rect(
            self.screen,
            border_color,
            rect,
            width=border_width,
            border_radius=border_radius,
        )

    def draw_common_buttons(self, buttons):
        colors = {
            "Singleplayer": pygame.Color(f"#{blue.value}"),
            "Two Player": pygame.Color(f"#{light_blue.value}"),
            "Continue": pygame.Color(f"#{green.value}"),
            "Start": pygame.Color(f"#{green.value}"),
            "Quit": pygame.Color(f"#{red.value}").lerp("white", 0.3),
            "Menu": pygame.Color(f"#{red.value}").lerp("white", 0.3),
            "Back": pygame.Color("lightgray"),
            "Keep": pygame.Color(f"#{green.value}"),
            "Discard": pygame.Color(f"#{red.value}").lerp("white", 0.3),
            "Show scores": pygame.Color(f"#{green.value}"),
            "Start again": pygame.Color("lightgray"),
            "Next game": pygame.Color(f"#{green.value}"),
        }
        mouse_pos = pygame.mouse.get_pos()
        for rect, label in buttons:
            base_color = colors[label]
            color = (
                base_color.lerp("white", 0.2)
                if rect.collidepoint(mouse_pos)
                else base_color
            )
            border_color = base_color.lerp("black", 0.35)
            self.draw_bordered_background(
                rect, color, border_color, border_radius=14, border_width=3
            )
            text_color = "white" if label == "Singleplayer" else "black"
            text = self.status_title_font.render(label, True, text_color)
            text_rect = text.get_rect(center=rect.center)
            self.screen.blit(text, text_rect)

    def log_event(self, event: pygame.event.Event):
        if event.type == pygame.QUIT:
            logger.info("Window closed on screen %s", self.state.name)
        elif event.type == pygame.KEYDOWN:
            logger.info(
                "Key pressed on screen %s: %s",
                self.state.name,
                pygame.key.name(event.key),
            )
        elif event.type == pygame.MOUSEBUTTONDOWN:
            buttons = self.buttons_for_state()
            if self.state == ScreenState.AI_SETUP:
                buttons += [
                    (self.ai_increase_button, "Increase AI players"),
                    (self.ai_decrease_button, "Decrease AI players"),
                ]
            label = next(
                (
                    label
                    for rect, label in buttons
                    if rect.collidepoint(event.pos)
                ),
                None,
            )
            logger.info(
                "Mouse button %s pressed on screen %s at %s; GUI button: %s",
                event.button,
                self.state.name,
                event.pos,
                label or "none",
            )


if __name__ == "__main__":
    # Lets the packaged .exe start the card rendering processes.
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Finish all animations instantly",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    game = GuiGame(debug=args.debug)
    game.run()
