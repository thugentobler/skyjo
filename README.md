# Skyjo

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