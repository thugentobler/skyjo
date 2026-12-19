# cli.py
from ai import choose_ai
from game import Action, Answer, Game, Match, Phase, Position, Request
from genome import load_latest_genome
from player import Player, UserPlayer


def main():
    while True:
        players = setup_players()
        match = Match(players)
        while True:
            game = match.start_round()
            play_round(game)
            match.record_round()
            print("--- Total scores ---")
            for player, total in zip(match.players, match.totals):
                print(f"{player.name}: {total}")
            if match.is_over:
                lowest = min(match.totals)
                winners = [
                    player.name
                    for player, total in zip(match.players, match.totals)
                    if total == lowest
                ]
                print("--- Match over! ---")
                print(
                    f"Winner{'s' if len(winners) != 1 else ''}: "
                    f"{', '.join(winners)}"
                )

            while True:
                if match.is_over:
                    choice = input(
                        "Start again or quit? [a/q]: "
                    ).strip().lower()
                else:
                    choice = input(
                        "Next game, start again, or quit? [n/a/q]: "
                    ).strip().lower()
                if choice in ("q", "quit"):
                    return
                if choice in ("a", "start again"):
                    break
                if not match.is_over and choice in ("n", "next game"):
                    break
                print("Invalid choice. Please try again.")
            if choice in ("a", "start again"):
                break


def setup_players() -> list[Player]:
    print("Welcome to Skyjo!")
    while True:
        answer = input("How many human players will participate? ")
        if answer.isdecimal() and 0 <= int(answer) <= 8:
            num_human_players = int(answer)
            break
        print("Enter a number from 0 to 8.")
    players: list[Player] = []
    for i in range(num_human_players):
        while True:
            print(f"Enter username for human player {i+1}:")
            username = input().strip()
            if username and all(player.name != username for player in players):
                break
            print("Enter a non-empty, unique player name.")
        players.append(UserPlayer(username))
    while True:
        answer = input("How many other players should participate? ")
        if (
            answer.isdecimal()
            and 2 <= num_human_players + int(answer) <= 8
        ):
            num_players = int(answer)
            break
        print("The total number of players must be from 2 to 8.")
    ai_number = 1
    for _ in range(num_players):
        while any(player.name == f"AI Player {ai_number}" for player in players):
            ai_number += 1
        players.append(Player(f"AI Player {ai_number}", load_latest_genome()))
        ai_number += 1
    return players


def play_round(game: Game) -> None:
    print("--- Let's start the game! ---")
    gen = game.play()
    msg = next(gen)
    while True:
        try:
            if isinstance(msg, Request):
                match msg.phase:
                    case Phase.CHOOSE_PILE:
                        print(f"{msg.player.name} needs to draw a card.")
                        print(game)
                    case Phase.KEEP_OR_DISCARD:
                        print(
                            f"{msg.player.name} needs to keep or discard the card."
                        )
                    case Phase.CHOOSE_POSITION:
                        print(f"{msg.player.name} needs to choose a position.")
                    case Phase.CHOOSE_FACE_DOWN_CARD:
                        print(
                            f"{msg.player.name} needs to choose a face-down card."
                        )

                if msg.player.is_user:
                    answer = ask_in_terminal(msg)
                else:
                    answer = choose_ai(msg, game)

                if isinstance(answer, tuple):
                    print(f"    {msg.player.name} chose position: {answer}")
                else:
                    print(
                        f"    {msg.player.name} chose action: "
                        f"{answer.name.replace('_', ' ').title()}"
                    )
                msg = gen.send(answer)
            else:
                if msg.phase == Phase.FINAL_SCORE:
                    print(game)
                print_event(msg)
                if msg.phase == Phase.FINAL_SCORE:
                    return
                msg = next(gen)
        except StopIteration:
            raise RuntimeError("Game ended without final scores")


def ask_in_terminal(request: Request) -> Answer:
    """Ask a terminal player for the selected action.

    The available choices come from the Request so this stays in sync with
    the Action values used by the game engine.
    """

    while True:
        if request.phase in (
            Phase.CHOOSE_FACE_DOWN_CARD,
            Phase.CHOOSE_POSITION,
        ):
            print("Choices:")
            try:
                row, col = (
                    int(s.strip())
                    for s in input("Enter row and column: ").split(",")
                )
                position: Position = (row, col)
                if position in request.options:
                    return position
            except ValueError:
                pass
            print("Invalid choice. Please try again.")
            continue
        else:
            for i, option in enumerate(request.options, start=1):
                label = (
                    option.name.replace("_", " ").title()
                    if isinstance(option, Action)
                    else str(option)
                )
                print(f"{i}. {label}")

            answer = input("Choose an option: ").strip()
            try:
                choice = int(answer.removesuffix(".")) - 1
                if 0 <= choice < len(request.options):
                    return request.options[choice]
            except ValueError:
                pass

            # Also accept an action name, which makes the input convenient for
            # both interactive users and callers of this function.
            answer = answer.upper()
            for option in request.options:
                if isinstance(option, Action) and answer == option.name:
                    return option

            print("Invalid choice. Please try again.")
            continue


def print_event(event):
    match event.phase:
        case Phase.CARD_DRAWN:
            print(
                f"{event.data['player'].name} drew card: {event.data['card']}"
            )
        case Phase.COLUMN_REMOVED:
            print(
                f"{event.data['player'].name} removed column "
                f"{event.data['col']} to the discard pile."
            )
        case Phase.LAST_ROUND:
            print("--- Last round! ---")
        case Phase.FINAL_SCORE:
            print("--- Final score! ---")
            print(event.data["final_scores"])
            print(f"Winner: {event.data['winner'].name}")


if __name__ == "__main__":
    main()
