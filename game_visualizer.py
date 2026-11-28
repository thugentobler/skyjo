
from argparse import Action

from game import Game, Phase, Action


class GameVisualizer:
    def __init__(self):
        pass

    def handle_events(self, game: Game) -> Action:
        match game.current_phase:
            case Phase.SETUP:
                # Handle the setup phase
                pass
        
            case Phase.CHOOSE_PILE:
                # Handle the choose pile phase
                pass

    def _draw_state(self):
        pass

    def draw(self):
        self._draw_state()