import numpy as np

from game import Action, Answer, Game, Phase, Position, Request
from player import BaselinePlayer


def choose_ai(request: Request, game: Game) -> Answer:
    player = request.player
    grid = player.grid
    params = player.genome.params

    match request.phase:
        case Phase.CHOOSE_PILE:
            top_card = game.discard_pile.top_card
            if isinstance(player, BaselinePlayer):
                take_discard = top_card.value <= 4
            else:
                values = grid._values()
                score = (
                    params.w_topcard * top_card.value
                    + params.w_count * np.count_nonzero(values == top_card)
                    + params.w_col_count
                    * np.count_nonzero(
                        np.sum(values == top_card, axis=0) >= 2
                    )
                    + params.w_gain_topcard
                    * np.max(values - np.full_like(values, top_card.value))
                )
                take_discard = score >= params.take_ablagestapel_thresh
            answer: Answer = (
                Action.DRAW_FROM_DISCARD
                if take_discard
                else Action.DRAW_FROM_DECK
            )

        case Phase.KEEP_OR_DISCARD:
            if request.card is None:
                raise ValueError("Keep-or-discard request requires a card")
            if isinstance(player, BaselinePlayer):
                answer = Action.KEEP
            else:
                top_card = game.discard_pile.top_card
                values = grid._values()
                score = (
                    params.w_count * np.count_nonzero(values == top_card)
                    + params.w_col_count
                    * np.count_nonzero(
                        np.sum(values == top_card, axis=0) >= 2
                    )
                )
                answer = (
                    Action.KEEP
                    if score > params.discard_thresh
                    else Action.DISCARD
                )

        case Phase.CHOOSE_FACE_DOWN_CARD:
            positions = _positions(request)
            answer = positions[0]

        case Phase.CHOOSE_POSITION:
            if request.card is None:
                raise ValueError("Position request requires a card")
            positions = _positions(request)
            if isinstance(player, BaselinePlayer):
                values = grid._values()
                eligible = grid.face_up_and_active & (
                    values > request.card.value
                )
                eligible_positions = [
                    position for position in positions if eligible[position]
                ]
                if eligible_positions:
                    answer = max(eligible_positions, key=lambda pos: values[pos])
                else:
                    face_down = [
                        pos
                        for pos in positions
                        if grid.is_face_down_and_active(*pos)
                    ]
                    answer = face_down[0] if face_down else positions[0]
            else:
                next_index = (game.players.index(player) + 1) % len(game.players)
                next_grid = game.players[next_index].grid_view()
                card = request.card
                score = (
                    params.w_gain * grid._gain(card)
                    + params.w_match * grid._match(card)
                    + params.w_col_bonus * grid._col_bonus(card)
                    + params.w_reveal * grid._reveal(card)
                    + params.w_breaks_match * grid._breaks_match(card)
                    - params.w_gain_next_player
                    * grid._gain_next_player(card, next_grid)
                )
                answer = max(positions, key=lambda pos: score[pos])

        case _:
            raise ValueError(f"Unexpected AI request: {request.phase}")

    if answer not in request.options:
        raise ValueError(f"AI selected an invalid answer: {answer}")
    return answer


def _positions(request: Request) -> list[Position]:
    positions = [
        option for option in request.options if isinstance(option, tuple)
    ]
    if not positions:
        raise ValueError(f"No valid positions for {request.phase}")
    return positions
