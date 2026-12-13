# Skyjo

Run the GUI with `python game_visualizer.py`. Mouse presses, keyboard presses,
screen changes, and window closing are logged with timestamps to the terminal.
Mouse entries include the name of the button under the pointer, if any.
In AI setup, type a count into the field or use the arrow buttons or arrow keys,
then select Continue or press Enter.

`card.Card` draws a `game_elements.Card` using `graphics/card_template.svg`;
its `face_up` attribute selects the SVG front or a gray back. The existing
`CardView` uses the same artwork for its flip animation.

```python
import pygame
from card import Card
from game_elements import Card as GameCard, green

view = Card(pygame.Rect(50, 50, 135, 203), GameCard(1, green), face_up=True)
view.draw(screen)  # screen is a pygame.Surface
```

Run the terminal game with `python cli.py`. Enter the number of human and AI
players when prompted. Grid positions are entered as zero-based `row,column`
pairs, for example `0,2`.

The game yields requests for both human and AI decisions. `cli.py` handles
human input, while `ai.py` answers AI requests using the player's genome.
`BaselinePlayer` uses a simpler strategy.
The terminal shows each drawn card and each player's chosen action or position
once, including AI turns. It displays the board before every turn and again
at the end of the game.
Some genome strategies can repeatedly replace face-up cards and may not finish
a game; the game does not currently enforce a turn limit.