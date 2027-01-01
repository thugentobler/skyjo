# Skyjo

## Build the Windows GUI

Install the project dependencies and PyInstaller, then run the build script
from PowerShell:

```powershell
uv sync
uv pip install --python .venv\Scripts\python.exe pyinstaller
.\build-gui.ps1
```

The result is `dist\Skyjo\Skyjo.exe`. Distribute the entire `dist\Skyjo`
folder: it includes the game, graphics, and the contents of `genomes`.
Genome JSON files are ignored by Git, so they must be present locally before
building. The executable starts without a console, so terminal logs are not
visible. The executable and game window use `graphics/app_icon.png` as their
icon.

## Build the Linux GUI

On Linux, install the project dependencies and PyInstaller, then run:

```sh
uv sync
uv pip install --python .venv/bin/python pyinstaller
bash build-gui-linux.sh
```

The result is `dist/linux/Skyjo/Skyjo`. Distribute the entire
`dist/linux/Skyjo` directory; it includes the game, graphics, and the contents
of `genomes`. Genome JSON files are ignored by Git, so they must be present
locally before building.

Run the GUI with `python gui_game.py`. Pass `--debug` to finish all animations
instantly: `python gui_game.py --debug`. Mouse presses, keyboard presses,
screen changes, and window closing are logged with timestamps to the
terminal.
Mouse entries include the name of the button under the pointer, if any.
In AI setup, type a count into the field or use the arrow buttons or arrow keys,
then select Continue or press Enter.
The game screen shows the face-down deck and the discard pile's top card,
alongside their current counts. When a human draws from the deck, the drawn
card appears enlarged with Keep and Discard buttons. When choosing a card
position, click an eligible card in the current player's grid. Select Menu to
leave the current game and return to the main menu. The status panel in the
upper-left corner shows whose turn it is and what to do next.
To change the interface font, set `UI_FONT_PATH` near the top of `gui_game.py`
to a font file, for example `r"C:\Windows\Fonts\arial.ttf"`. Optionally set
`UI_BOLD_FONT_PATH` to its bold font file; the scoreboard uses the regular file
for bold text if no bold file is specified. With `None`, pygame and pygame_gui
use their respective default fonts. Font sizes are configured alongside these
settings and in `SCORE_THEME` for the scoreboard.
AI players move without pausing; the animations show what they do. Drawn cards
fly to the spot above the piles and from there into a grid or
onto the discard pile, as does a replaced card. Revealed cards flip over.
Matching columns animate as
they move to the discard pile. Input waits until the animations have finished.
After each round, all remaining cards are revealed. Choose Show scores to see
the round scores and cumulative totals.
The GUI uses `pygame_gui` with pygame-ce for the scoreboard.
Choose Next game to continue with the same players or Start again to return to
the title page. The match ends when any player's total reaches 100 or more;
the lowest cumulative score wins (ties share the win).

`gui_card.GuiCard` draws a `game_elements.Card` using `graphics/card_template.svg`;
its `face_up` attribute selects the SVG front or a gray back. The existing
`CardView` uses the same artwork for its flip animation. Cards are rendered at
higher resolution for smoother rotation and fit their supplied rectangles
before rotation while retaining the template's width-to-height ratio. Number
positions are centered using their rendered text bounds.
`GuiGrid` retains a card view and its random angle for each grid position.

```python
import pygame
from gui_card import GuiCard, GuiGrid
from game_elements import Card as GameCard, green
from grid import Grid

view = GuiCard(pygame.Rect(50, 50, 135, 203), GameCard(1, green), face_up=True)
view.draw(screen)  # screen is a pygame.Surface

grid = Grid()
grid_view = GuiGrid(pygame.Rect(50, 50, 600, 600), grid)
grid_view.draw(screen)  # reflects revealed cards and packs active columns
```

For an animated removal, handle the game's `Phase.COLUMN_REMOVED` event before
advancing its generator. Pass the event's column and cards to the affected
player's persistent `GuiGrid` and provide the discard pile's screen rectangle:

```python
grid_view.animate_removal(
    event.data["col"], event.data["cards"], discard_rect
)
```

Each frame, call `grid_view.update(dt)` with elapsed seconds and then
`grid_view.draw(screen)`. Wait until `grid_view.animating` is false before
advancing the game. The cards stack, move to the discard pile, and the
remaining columns slide together without changing their size or spacing.
The game has already added the removed cards to the discard pile when it
emits the event. The current game screen animates all column removals.

Run the terminal game with `python cli.py`. Enter the number of human and AI
players when prompted. Grid positions are entered as zero-based `row,column`
pairs, for example `0,2`.
After each round, the terminal shows cumulative totals and offers the same
next-game or start-again choices, plus an option to quit. Once a player reaches
100 points, the match ends and another round cannot be started.

The game yields requests for both human and AI decisions. `cli.py` handles
human input, while `ai.py` answers AI requests using the player's genome.
`BaselinePlayer` uses a simpler strategy.
The genome includes weights for creating column pairs, the points removed by a
completed column, the risk of finishing behind an opponent, progress toward
revealing the grid, and adjusting hidden-card expectations from public cards.
Card estimates use face-up grid cards, the top discard, and any drawn card;
they do not remember cards buried in the discard pile.
The AI compares the best placement of the top discard with the expected score
of a deck draw, including its keep-or-discard decision. The draw estimate
reuses the current reveal estimate for hypothetical cards. Finish risk estimates
the probability of score doubling using the unseen-card distribution and an
approximation of each opponent's final turn. Discard values are evaluated
against the next player's visible grid; unknown cards are estimated rather
than inspected.

Existing genome files load with missing weights set to zero, except for a small
default progress weight. Obsolete draw weights are ignored. The new draw and
finish evaluations change the meaning of existing weights, so retrain genomes
to tune them for the updated decision logic.
The terminal shows each drawn card and each player's chosen action or position
once, including AI turns. It displays the board before every turn and again
at the end of the game.
Some genome strategies can repeatedly replace face-up cards and may not finish
a game; the game does not currently enforce a turn limit.

Run genetic training with `python genetics.py`. Each generation evaluates 50
genomes over 200 games each, so it can take a while. Candidates face a baseline,
saved genomes, and, after the first generation, the previous generation's best
genome. They use the same seeded scenarios and alternate seats. Ties count as
half a win. Progress is printed as each genome finishes. Active workers also
report their current game, turn, decision phase, elapsed and estimated remaining
time, slowest decision, and forfeits or exhausted decks approximately every
60 seconds between decisions.
Training logs are shown in the terminal and appended to `training.log` in the
current working directory.
The generation seed is printed for reproducibility, and a warning is printed
before an existing genome file is overwritten. A player that makes
20 consecutive moves without revealing a card forfeits that training game;
games that exhaust the deck are scored as ties. No moves are forced, and
interactive games keep the normal rules.