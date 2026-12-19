import logging
import math
from enum import Enum, auto
from pathlib import Path

import pygame

from ai import choose_ai
from game import Action, Answer, Event, Match, Phase, Request
from game_elements import blue, green, light_blue, red
from genome import load_latest_genome
from gui_card import GuiCard, GuiGrid
from player import Player, UserPlayer

logger = logging.getLogger(__name__)


class ScreenState(Enum):
    MENU = auto()
    AI_SETUP = auto()
    READY = auto()
    START_GAME = auto()
    RUN = auto()


class GuiGame:
    ai_choice_ms = 1500
    ai_result_ms = 1000

    def __init__(self):
        self.state = ScreenState.MENU

        self.event_handlers = {
            ScreenState.MENU: self.handle_menu_event,
            ScreenState.AI_SETUP: self.handle_ai_setup_event,
            ScreenState.READY: self.handle_ready_event,
            ScreenState.RUN: self.handle_run_event,
        }

        self.draw_handlers = {
            ScreenState.MENU: self.draw_menu,
            ScreenState.AI_SETUP: self.draw_ai_setup,
            ScreenState.READY: self.draw_ready,
            ScreenState.RUN: self.draw_run,
        }

    def run(self):
        # pygame setup
        pygame.init()
        self.screen = pygame.display.set_mode((1280, 720))
        self.clock = pygame.time.Clock()

        # Load once, rather than loading the image every frame.
        background_path = Path(__file__).parent / "graphics/logo.png"
        title = pygame.image.load(background_path).convert_alpha()
        title = pygame.transform.smoothscale(title, (500, 180))
        self.title_rect = title.get_rect(center=(640, 180))

        font = pygame.font.Font(None, 48)
        self.pile_font = pygame.font.Font(None, 24)
        self.singleplayer = pygame.Rect(490, 350, 300, 70)
        self.twoplayer = pygame.Rect(490, 450, 300, 70)
        self.quit_button = pygame.Rect(490, 550, 300, 70)
        self.quit_button_small = pygame.Rect(1140, 20, 120, 50)
        self.continue_button = pygame.Rect(490, 450, 300, 70)
        self.start_button = pygame.Rect(490, 450, 300, 70)
        self.back_button = pygame.Rect(490, 550, 300, 70)
        self.ai_input_box = pygame.Rect(548, 337, 132, 64)
        self.ai_increase_button = pygame.Rect(690, 337, 42, 30)
        self.ai_decrease_button = pygame.Rect(690, 371, 42, 30)
        self.keep_rect = pygame.Rect(490, 475, 140, 60)
        self.discard_rect = pygame.Rect(650, 475, 140, 60)
        self.restart_rect = pygame.Rect(390, 475, 230, 60)
        self.next_game_rect = pygame.Rect(660, 475, 230, 60)

        self.human_players = 0
        self.ai_players = 0

        self.ai_input = ""
        self.ai_input_focused = True
        self.error = ""
        self.running = True
        self.game_finished = False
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
            background_path = Path(__file__).parent / "graphics/background.png"
            background = pygame.image.load(background_path).convert_alpha()
            background = pygame.transform.smoothscale(background, (1280, 720))
            self.screen.fill("gray")
            self.screen.blit(background, (0, 0))
            if self.state != ScreenState.RUN:
                self.screen.blit(title, self.title_rect)
            self.draw_handlers[self.state](font)

            pygame.display.flip()
            self.clock.tick(60)

        pygame.quit()

    def buttons_for_state(self):
        if self.state == ScreenState.MENU:
            return [
                (self.singleplayer, "Singleplayer"),
                (self.twoplayer, "Two Player"),
                (self.quit_button, "Quit"),
            ]
        if self.state == ScreenState.AI_SETUP:
            return [
                (self.continue_button, "Continue"),
                (self.back_button, "Back"),
            ]
        if self.state == ScreenState.READY:
            return [(self.start_button, "Start"), (self.back_button, "Back")]
        if self.state == ScreenState.RUN:
            if (
                self.game_finished
                and isinstance(self.msg, Event)
                and self.msg.phase == Phase.FINAL_SCORE
            ):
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

    def handle_ready_event(self, event: pygame.event.Event):
        if self.state == ScreenState.AI_SETUP:
            if (
                self.ai_input
                and int(self.ai_input) <= 8 - self.human_players
                and int(self.ai_input) + self.human_players >= 2
            ):
                self.ai_players = int(self.ai_input)
                self.state = ScreenState.READY
                self.error = ""
            else:
                self.error = f"Enter a number from 0 to {8 - self.human_players} and ensure total players >= 2."
            return

        if event.type == pygame.KEYDOWN and event.key in (
            pygame.K_RETURN,
            pygame.K_KP_ENTER,
        ):
            self.start_game()

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.back_button.collidepoint(event.pos):
                self.state = ScreenState.AI_SETUP
                self.ai_input_focused = True

            elif self.start_button.collidepoint(event.pos):
                self.start_game()

    def start_game(self):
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
        self.game = self.match.start_round()
        self.game_finished = False
        self.ai_request: Request | None = None
        self.ai_answer: Answer | None = None
        self.ai_applied = False
        self.ai_started = 0
        self.last_game_event: Event | None = None

        self.grid_views = [
            GuiGrid(pygame.Rect(0, 0, 200, 240), player.grid)
            for player in self.game.players
        ]
        self.deck_rect = pygame.Rect(565, 300, 80, 100)
        self.discard_pile_rect = pygame.Rect(665, 300, 80, 100)
        self.deck_view = GuiCard(self.deck_rect)
        self.discard_pile_view = GuiCard(self.discard_pile_rect, face_up=True)
        self.drawn_card_view = GuiCard(
            pygame.Rect(550, 165, 180, 280), face_up=True
        )
        self.ai_card_view = GuiCard(
            pygame.Rect(610, 190, 60, 90), face_up=True
        )

        self.gen = self.game.play()
        self.msg = next(self.gen)

    def update_game(self):
        for grid_view in self.grid_views:
            grid_view.update(self.clock.get_time() / 1000)

        if self.game_finished and self.ai_request is None:
            return

        if self.ai_request is not None:
            elapsed = pygame.time.get_ticks() - self.ai_started
            if not self.ai_applied and elapsed >= self.ai_choice_ms:
                if self.ai_answer is None:
                    raise ValueError("AI action is missing its answer")
                self.send_answer(self.ai_answer)
                if (
                    isinstance(self.msg, Event)
                    and self.msg.phase == Phase.COLUMN_REMOVED
                ):
                    player = self.msg.data["player"]
                    grid_view = self.grid_views[
                        self.game.players.index(player)
                    ]
                    grid_view.animate_removal(
                        self.msg.data["col"],
                        self.msg.data["cards"],
                        self.discard_pile_rect,
                    )
                    self.last_game_event = self.msg
                self.ai_applied = True
                self.ai_started = pygame.time.get_ticks()
            elif self.ai_applied and elapsed >= self.ai_result_ms:
                self.ai_request = None
                self.ai_answer = None
            return

        if isinstance(self.msg, Request):
            if not self.msg.player.is_user:
                self.ai_request = self.msg
                self.ai_answer = choose_ai(self.msg, self.game)
                self.ai_applied = False
                self.ai_started = pygame.time.get_ticks()
            # Human request: leave self.msg unchanged and wait for input.
        elif self.msg.phase == Phase.FINAL_SCORE:
            self.match.record_round()
            self.game_finished = True
        else:
            if self.msg.phase == Phase.COLUMN_REMOVED:
                player = self.msg.data["player"]
                if not player.is_user:
                    grid_view = self.grid_views[
                        self.game.players.index(player)
                    ]
                    if self.last_game_event is not self.msg:
                        grid_view.animate_removal(
                            self.msg.data["col"],
                            self.msg.data["cards"],
                            self.discard_pile_rect,
                        )
                        self.last_game_event = self.msg
                    if grid_view.animating:
                        return
            self.last_game_event = self.msg
            try:
                self.msg = next(self.gen)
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
            if self.restart_rect.collidepoint(event.pos):
                self.gen.close()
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
            or self.ai_request is not None
            or not isinstance(self.msg, Request)
        ):
            return
        if not self.msg.player.is_user:
            return

        answer = self.answer_from_click(event.pos, self.msg)

        if answer is not None and answer in self.msg.options:
            self.send_answer(answer)

    def send_answer(self, answer):
        try:
            self.msg = self.gen.send(answer)
        except StopIteration:
            self.game_finished = True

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
                self.handle_ready_event(event)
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
                self.handle_ready_event(event)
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
                self.state = ScreenState.AI_SETUP
                self.ai_input_focused = True
            elif self.twoplayer.collidepoint(event.pos):
                self.human_players = 2
                self.state = ScreenState.AI_SETUP
                self.ai_input_focused = True
            elif self.quit_button.collidepoint(event.pos):
                self.running = False
            elif self.back_button.collidepoint(event.pos):
                self.state = ScreenState.MENU

    def draw_menu(self, font):
        self.draw_common_buttons(font, self.buttons_for_state())

    def draw_ai_setup(self, font):
        prompt = font.render(
            f"AI players (0 to {8 - self.human_players})",
            True,
            "black",
        )
        self.screen.blit(prompt, prompt.get_rect(center=(640, 300)))
        pygame.draw.rect(
            self.screen, "white", self.ai_input_box, border_radius=8
        )
        border = f"#{blue.value}" if self.ai_input_focused else "darkgray"
        pygame.draw.rect(
            self.screen, border, self.ai_input_box, width=3, border_radius=8
        )
        value = font.render(self.ai_input, True, "black")
        self.screen.blit(
            value, value.get_rect(center=self.ai_input_box.center)
        )

        mouse_pos = pygame.mouse.get_pos()
        for rect, direction in (
            (self.ai_increase_button, -1),
            (self.ai_decrease_button, 1),
        ):
            color = "white" if rect.collidepoint(mouse_pos) else "lightgray"
            pygame.draw.rect(self.screen, color, rect, border_radius=6)
            pygame.draw.rect(
                self.screen, "dimgray", rect, width=2, border_radius=6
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
            message = font.render(self.error, True, "darkred")
            self.screen.blit(message, message.get_rect(center=(640, 425)))
        self.draw_common_buttons(font, self.buttons_for_state())

    def draw_ready(self, font):
        summary = font.render(
            f"Human players: {self.human_players}  AI players: {self.ai_input}",
            True,
            "black",
        )
        self.screen.blit(summary, summary.get_rect(center=(640, 320)))
        self.draw_common_buttons(font, self.buttons_for_state())

    def draw_run(self, font):
        show_final_scores = (
            isinstance(self.msg, Event)
            and self.msg.phase == Phase.FINAL_SCORE
            and self.game_finished
            and self.ai_request is None
        )

        # Implement your drawing logic for the run state here.
        # This is a placeholder implementation.
        table_center = self.screen.get_rect().center

        # Number of players sets the table arrangement
        # table_color = pygame.Color("#b48c60")
        if self.game.n_players <= 5:
            # Table is round
            self.table = pygame.Rect(0, 0, 700, 700)
            self.table.center = table_center
            # pygame.draw.circle(
            #     self.screen,
            #     table_color,
            #     self.table.center,
            #     self.table.width // 2,
            # )
            # pygame.draw.circle(
            #     self.screen,
            #     table_color.lerp("black", 0.35),
            #     self.table.center,
            #     self.table.width // 2,
            #     width=3,
            # )
        else:
            # Table is rectangular for more than 5 players
            self.table = pygame.Rect(0, 0, 1100, 700)
            self.table.center = table_center
            # pygame.draw.rect(
            #     self.screen,
            #     table_color,
            #     self.table,
            # )
            # pygame.draw.rect(
            #     self.screen,
            #     table_color.lerp("black", 0.35),
            #     self.table,
            #     width=3,
            # )

        # Draw Deck and Discard Pile
        if self.game.deck.count:
            self.deck_view.draw(self.screen)

        if self.game.discard_pile.count:
            self.discard_pile_view.card = self.game.discard_pile.top_card
            self.discard_pile_view.draw(self.screen)

        for rect, label, count in (
            (self.deck_rect, "Deck", self.game.deck.count),
            (self.discard_pile_rect, "Discard", self.game.discard_pile.count),
        ):
            text = self.pile_font.render(f"{label}: {count}", True, "black")
            self.screen.blit(
                text, text.get_rect(midtop=(rect.centerx, rect.bottom + 10))
            )

        # Draw player hands around the table
        if self.game.n_players <= 5:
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
            hand_rect = grid_view.rect
            hand_rect.center = hand_center
            grid_view.draw(self.screen)
            name = self.pile_font.render(player.name, True, "black")
            self.screen.blit(
                name,
                name.get_rect(
                    midbottom=(hand_rect.centerx, hand_rect.top - 4)
                ),
            )

        if self.ai_request is not None:
            self.draw_ai_action()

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

        if self.game.is_final_round and not show_final_scores:
            message = font.render("Last round!", True, "black")
            self.screen.blit(message, message.get_rect(center=(640, 40)))

        if show_final_scores and isinstance(self.msg, Event):
            self.draw_final_scores(font)
        else:
            self.draw_game_status()
        self.draw_common_buttons(font, self.buttons_for_state())

    def draw_game_status(self):
        if self.game_finished:
            lines = ("Game over.", "Select Menu to leave.")
        elif self.ai_request is not None:
            if self.ai_answer is None:
                raise ValueError("AI action is missing its answer")
            actions = {
                Action.DRAW_FROM_DECK: ("Drawing from", "the deck."),
                Action.DRAW_FROM_DISCARD: (
                    "Drawing from",
                    "the discard pile.",
                ),
                Action.KEEP: ("Keeping the", "drawn card."),
                Action.DISCARD: ("Discarding the", "drawn card."),
            }
            if isinstance(self.ai_answer, tuple):
                if self.ai_request.phase == Phase.CHOOSE_FACE_DOWN_CARD:
                    action = ("Revealing a card", "in their grid.")
                else:
                    action = ("Replacing a card", "in their grid.")
            else:
                action = actions[self.ai_answer]
            lines = (f"{self.ai_request.player.name}'s turn", *action)
        elif (
            isinstance(self.msg, Event)
            and self.msg.phase == Phase.COLUMN_REMOVED
        ):
            lines = (
                f"{self.msg.data['player'].name}'s turn",
                "Removing a column.",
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

        panel = pygame.Rect(10, 10, 240, 86)
        pygame.draw.rect(self.screen, "lightgray", panel, border_radius=8)
        pygame.draw.rect(
            self.screen, "dimgray", panel, width=2, border_radius=8
        )
        for index, line in enumerate(lines):
            text = self.pile_font.render(line, True, "black")
            self.screen.blit(text, (panel.x + 10, panel.y + 8 + index * 23))

    def draw_ai_action(self):
        request = self.ai_request
        answer = self.ai_answer
        if request is None or answer is None:
            raise ValueError("AI action is incomplete")

        card = request.card
        if self.ai_applied and isinstance(self.msg, Event):
            if self.msg.phase == Phase.CARD_DRAWN:
                card = self.msg.data["card"]
        if card is not None:
            self.ai_card_view.card = card
            self.ai_card_view.draw(self.screen)

        target = None
        if isinstance(answer, tuple):
            _, col = answer
            if request.player.grid.is_active(col):
                target = self.option_rect(answer, request)
        elif answer in (Action.DRAW_FROM_DECK, Action.DRAW_FROM_DISCARD):
            target = self.option_rect(answer, request)
        elif card is not None:
            target = self.ai_card_view.rect

        if target is not None and target.width and target.height:
            pulse = (pygame.time.get_ticks() - self.ai_started) / 200
            color = pygame.Color("gold").lerp(
                "white", (math.sin(pulse) + 1) / 2
            )
            pygame.draw.rect(
                self.screen,
                color,
                target.inflate(8, 8),
                width=3,
                border_radius=5,
            )

    def draw_final_scores(self, font):
        panel = pygame.Rect(110, 150, 1060, 410)
        overlay = pygame.Surface(panel.size, pygame.SRCALPHA)
        pygame.draw.rect(
            overlay, (211, 211, 211, 180), overlay.get_rect(), border_radius=14
        )
        self.screen.blit(overlay, panel.topleft)
        pygame.draw.rect(
            self.screen, "dimgray", panel, width=3, border_radius=14
        )

        title = font.render(
            "Match over" if self.match.is_over else "Round scores",
            True,
            "black",
        )
        self.screen.blit(title, title.get_rect(center=(640, 190)))

        table_font = self.pile_font
        rows = [
            ["Player", *(player.name for player in self.match.players)],
            ["Round", *(str(score) for score in self.match.round_scores[-1])],
            ["Total", *(str(score) for score in self.match.totals)],
        ]
        table = pygame.Rect(130, 225, 1020, 150)
        columns = len(self.match.players) + 1
        for row_index, values in enumerate(rows):
            for col_index, value in enumerate(values):
                left = table.left + table.width * col_index // columns
                right = table.left + table.width * (col_index + 1) // columns
                cell = pygame.Rect(
                    left, table.top + row_index * 50, right - left, 50
                )
                pygame.draw.rect(self.screen, "dimgray", cell, width=1)
                text = table_font.render(value, True, "black")
                self.screen.blit(text, text.get_rect(center=cell.center))

        if self.match.is_over:
            best = min(self.match.totals)
            winners = [
                player.name
                for player, total in zip(self.match.players, self.match.totals)
                if total == best
            ]
            message = table_font.render(
                f"Winner{'s' if len(winners) != 1 else ''}: {', '.join(winners)}",
                True,
                "black",
            )
            self.screen.blit(message, message.get_rect(center=(640, 415)))

    def draw_common_buttons(self, font, buttons):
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
            pygame.draw.rect(self.screen, color, rect, border_radius=14)
            pygame.draw.rect(
                self.screen, border_color, rect, width=3, border_radius=14
            )
            text_color = "white" if label == "Singleplayer" else "black"
            text = font.render(label, True, text_color)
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
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    game = GuiGame()
    game.run()
