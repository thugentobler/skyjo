
from pathlib import Path

import pygame


def main():
    # pygame setup
    pygame.init()
    screen = pygame.display.set_mode((1280, 720))
    clock = pygame.time.Clock()

    # Load once, rather than loading the image every frame.
    image_path = Path(__file__).parent / "logo.png"
    title = pygame.image.load(image_path).convert_alpha()
    title = pygame.transform.smoothscale(title, (500, 180))
    title_rect = title.get_rect(center=(640, 180))

    font = pygame.font.Font(None, 48)
    singleplayer = pygame.Rect(490, 350, 300, 70)
    twoplayer = pygame.Rect(490, 450, 300, 70)
    quit_button = pygame.Rect(490, 550, 300, 70)
    continue_button = pygame.Rect(490, 450, 300, 70)
    back_button = pygame.Rect(490, 550, 300, 70)

    screen_name = "menu"
    human_players = 0
    ai_input = ""
    error = ""
    running = True
    while running:
        for event in pygame.event.get():
            confirm = False
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if screen_name == "menu":
                    if singleplayer.collidepoint(event.pos):
                        human_players = 1
                        screen_name = "ai_setup"
                    elif twoplayer.collidepoint(event.pos):
                        human_players = 2
                        screen_name = "ai_setup"
                    elif quit_button.collidepoint(event.pos):
                        running = False
                elif back_button.collidepoint(event.pos):
                    screen_name = "menu"
                    ai_input = ""
                    error = ""
                elif screen_name == "ai_setup" and continue_button.collidepoint(event.pos):
                    confirm = True

            elif event.type == pygame.KEYDOWN and screen_name == "ai_setup":
                if event.key == pygame.K_BACKSPACE:
                    ai_input = ai_input[:-1]
                    error = ""
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    confirm = True
                elif event.unicode in "0123456789" and event.unicode:
                    ai_input = event.unicode
                    error = ""

            if confirm:
                if ai_input and int(ai_input) <= 8 - human_players:
                    screen_name = "ready"
                    error = ""
                else:
                    error = f"Enter a number from 0 to {8 - human_players}."

        screen.fill("gray")
        screen.blit(title, title_rect)

        if screen_name == "menu":
            buttons = [
                (singleplayer, "Singleplayer"),
                (twoplayer, "Two Player"),
                (quit_button, "Quit"),
            ]
        elif screen_name == "ai_setup":
            prompt = font.render(
                f"Type AI players (0 to {8 - human_players}): {ai_input}",
                True,
                "black",
            )
            screen.blit(prompt, prompt.get_rect(center=(640, 320)))
            if error:
                message = font.render(error, True, "darkred")
                screen.blit(message, message.get_rect(center=(640, 390)))
            buttons = [(continue_button, "Continue"), (back_button, "Back")]
        else:
            summary = font.render(
                f"Human players: {human_players}  AI players: {ai_input}", True, "black"
            )
            screen.blit(summary, summary.get_rect(center=(640, 320)))
            message = font.render("Game screen not implemented yet", True, "black")
            screen.blit(message, message.get_rect(center=(640, 390)))
            buttons = [(back_button, "Back")]

        for rect, label in buttons:
            color = "lightblue" if rect.collidepoint(pygame.mouse.get_pos()) else "white"
            pygame.draw.rect(screen, color, rect, border_radius=10)
            text = font.render(label, True, "black")
            text_rect = text.get_rect(center=rect.center)
            screen.blit(text, text_rect)

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()


# def handle_events(self, game: Game) -> Action:
#     match game.current_phase:
#         case Phase.SETUP:
#             # Handle the setup phase
#             pass
    
#         case Phase.CHOOSE_PILE:
#             # Handle the choose pile phase
#             pass

# def _draw_state(self):
#     pass

# def draw(self):
#     self._draw_state()


if __name__ == "__main__":
    main()