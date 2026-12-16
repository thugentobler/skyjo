import logging
import math
from enum import Enum, auto
from pathlib import Path

import pygame

from ai import choose_ai
from game import Game, Request
from game_elements import blue, green, light_blue, red
from genome import load_latest_genome
from player import Player, UserPlayer

logger = logging.getLogger(__name__)


class ScreenState(Enum):
    MENU = auto()
    AI_SETUP = auto()
    READY = auto()
    START_GAME = auto()
    RUN = auto()


class GameGui:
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
            return [
                (self.quit_button_small, "Quit"),
            ]
        return []

    def update_game(self):
        if self.game_finished:
            return

        if isinstance(self.msg, Request):
            if not self.msg.player.is_user:
                answer = choose_ai(self.msg, self.game)
                self.send_answer(answer)
            # Human request: leave self.msg unchanged and wait for input.
        else:
            # Store or display the game Event before advancing.
            self.last_game_event = self.msg
            try:
                self.msg = next(self.gen)
            except StopIteration:
                self.game_finished = True

    def handle_ready_event(self, event: pygame.event.Event):
        self.ai_input = "0"
        self.ai_players = 0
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

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.back_button.collidepoint(event.pos):
                self.state = ScreenState.AI_SETUP
                self.ai_input_focused = True

            elif self.start_button.collidepoint(event.pos):
                self.state = ScreenState.RUN
                players: list[Player] = []
                players.append(UserPlayer("Player 1"))
                players += [
                    Player(f"AI Player {i+1}", load_latest_genome())
                    for i in range(self.ai_players)
                ]
                self.game = Game(players)

                self.gen = self.game.play()
                self.msg = next(self.gen)

    def handle_run_event(self, event: pygame.event.Event):
        if self.game_finished or not isinstance(self.msg, Request):
            return
        if not self.msg.player.is_user:
            return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # Your UI code maps the click to an Action or (row, col).
            answer = self.answer_from_click(event.pos, self.msg)

            if answer is not None and answer in self.msg.options:
                self.send_answer(answer)

            if self.quit_button_small.collidepoint(event.pos):
                self.running = False

    def send_answer(self, answer):
        try:
            self.msg = self.gen.send(answer)
        except StopIteration:
            self.game_finished = True

    def answer_from_click(self, pos, request: Request):
        # Implement your logic to map the click position to an answer.
        # This is a placeholder implementation.
        for option in request.options:
            if self.option_rect(option).collidepoint(pos):
                return option
        return None

    def option_rect(self, option):
        # Implement your logic to get the rectangle for an option.
        # This is a placeholder implementation.
        return pygame.Rect(0, 0, 100, 50)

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
        message = font.render("Game screen not implemented yet", True, "black")
        self.screen.blit(message, message.get_rect(center=(640, 390)))
        self.draw_common_buttons(font, self.buttons_for_state())

    def draw_run(self, font):
        # TODO: draw table background and decks of players, and deck and discardpile
        if not isinstance(self.msg, Request):
            return

        # Implement your drawing logic for the run state here.
        # This is a placeholder implementation.
        table_center = self.screen.get_rect().center

        # Number of players sets the table arrangement
        if self.game.n_players <= 5:
            # Table is round
            self.table = pygame.Rect(0, 0, 600, 600)
            self.table.center = table_center
            pygame.draw.circle(
                self.screen,
                pygame.Color("brown"),
                self.table.center,
                self.table.width // 2,
            )
        else:
            # Table is rectangular for more than 5 players
            self.table = pygame.Rect(0, 0, 800, 600)
            self.table.center = table_center
            pygame.draw.rect(
                self.screen,
                pygame.Color("brown"),
                self.table,
            )

        # Draw Deck and Discard Pile
        deck_rect = pygame.Rect(0, 0, 100, 150)
        deck_rect.center = (640 - 150, 360)
        pygame.draw.rect(self.screen, pygame.Color("blue"), deck_rect)

        discard_rect = pygame.Rect(0, 0, 100, 150)
        discard_rect.center = (640 + 150, 360)
        pygame.draw.rect(self.screen, pygame.Color("red"), discard_rect)

        # Draw player hands around the table
        for i, player in enumerate(self.game.players):
            angle = (2 * 3.14159 / self.game.n_players) * i
            hand_center = (
                table_center[0]
                + int(self.table.width // 2 * 0.8 * math.cos(angle)),
                table_center[1]
                + int(self.table.height // 2 * 0.8 * math.sin(angle)),
            )
            hand_rect = pygame.Rect(0, 0, 100, 150)
            hand_rect.center = hand_center
            pygame.draw.rect(self.screen, pygame.Color("green"), hand_rect)

        message = font.render("Game in progress...", True, "black")
        self.screen.blit(message, message.get_rect(center=(640, 360)))
        self.draw_common_buttons(font, self.buttons_for_state())

    def draw_common_buttons(self, font, buttons):
        colors = {
            "Singleplayer": pygame.Color(f"#{blue.value}"),
            "Two Player": pygame.Color(f"#{light_blue.value}"),
            "Continue": pygame.Color(f"#{green.value}"),
            "Quit": pygame.Color(f"#{red.value}").lerp("white", 0.3),
            "Back": pygame.Color("lightgray"),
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

    def draw_game(self, font):
        if self.game_finished:
            message = font.render("Game Over", True, "black")
            self.screen.blit(message, message.get_rect(center=(640, 360)))
        else:
            self.draw_run(font)

    def draw_player_hand(self, font):
        pass


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    game = GameGui()
    game.run()
