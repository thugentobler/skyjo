import numpy as np
from numpy.typing import NDArray

from game import Action, Answer, Game, Phase, Position, Request
from game_elements import CARD_DISTRIBUTION, EXPECTED_CARD_VALUE, Card
from grid import Grid
from player import BaselinePlayer, Player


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
                    + params.w_count
                    * np.count_nonzero(values == top_card.value)
                    + params.w_col_count
                    * np.count_nonzero(
                        np.sum(values == top_card.value, axis=0) >= 2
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
            if isinstance(player, BaselinePlayer) or not np.any(
                grid.face_down_and_active
            ):
                answer = Action.KEEP
            else:
                card = request.card
                values = grid._values()
                distribution = _remaining_cards(game, card)
                expected_value = _expected_value(distribution)
                keep_scores = _placement_scores(
                    request, game, card, expected_value
                )
                keep_score = max(
                    keep_scores[pos]
                    for pos in np.ndindex(keep_scores.shape)
                    if grid.is_active(pos[1])
                )
                reveal_scores = _reveal_scores(
                    request, game, distribution, expected_value
                )
                reveal_score = max(
                    reveal_scores[pos]
                    for pos in np.ndindex(reveal_scores.shape)
                    if grid.is_face_down_and_active(*pos)
                )
                next_grid = _next_grid(game, player)
                reveal_score -= params.w_gain_next_player * _opponent_gain(
                    card.value, next_grid, expected_value
                )
                score = (
                    params.w_count * np.count_nonzero(values == card.value)
                    + params.w_col_count
                    * np.count_nonzero(
                        np.sum(values == card.value, axis=0) >= 2
                    )
                    + params.w_keep_advantage * (keep_score - reveal_score)
                )
                answer = (
                    Action.KEEP
                    if score > params.discard_thresh
                    else Action.DISCARD
                )

        case Phase.CHOOSE_FACE_DOWN_CARD:
            positions = _positions(request)
            if isinstance(player, BaselinePlayer):
                answer = positions[0]
            else:
                distribution = _remaining_cards(game)
                score = _reveal_scores(
                    request, game, distribution, _expected_value(distribution)
                )
                answer = max(positions, key=lambda pos: score[pos])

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
                expected_value = _expected_value(
                    _remaining_cards(game, request.card)
                )
                score = _placement_scores(
                    request, game, request.card, expected_value
                )
                answer = max(positions, key=lambda pos: score[pos])

        case _:
            raise ValueError(f"Unexpected AI request: {request.phase}")

    if answer not in request.options:
        raise ValueError(f"AI selected an invalid answer: {answer}")
    return answer


def _remaining_cards(
    game: Game, drawn_card: Card | None = None
) -> list[tuple[Card, float]]:
    visible = [card.value for card in game.discard_pile.cards]
    for player in game.players:
        values = player.grid._values(False)
        visible.extend(
            int(value)
            for value in values
            if isinstance(value, (int, float, np.integer, np.floating))
            and np.isfinite(value)
        )
    if drawn_card is not None:
        visible.append(drawn_card.value)

    counts = [
        (card, count - visible.count(card.value))
        for card, count in CARD_DISTRIBUTION.items()
    ]
    if any(count < 0 for _, count in counts):
        raise ValueError("Public cards exceed the card distribution")
    total = sum(count for _, count in counts)
    if total == 0:
        raise ValueError("No unseen cards remain")
    return [(card, count / total) for card, count in counts if count]


def _expected_value(distribution: list[tuple[Card, float]]) -> float:
    return sum(card.value * probability for card, probability in distribution)


def _next_grid(game: Game, player: Player) -> Grid:
    next_index = (game.players.index(player) + 1) % len(game.players)
    return game.players[next_index].grid


def _opponent_gain(card_value: float, grid: Grid, expected: float) -> float:
    raw_values = grid._values(False)
    values = np.array(
        [
            [
                float(value)
                if isinstance(value, (int, float, np.integer, np.floating))
                and np.isfinite(value)
                else np.nan
                for value in row
            ]
            for row in raw_values
        ],
        dtype=float,
    )
    finite = np.isfinite(values)
    old_values = np.where(finite, values, expected)
    gains = old_values - card_value

    active_columns = [col for col in range(values.shape[1]) if grid.is_active(col)]
    for col in active_columns:
        column = values[:, col]
        for row in range(values.shape[0]):
            others = np.concatenate((column[:row], column[row + 1 :]))
            if np.all(others == card_value):
                gains[row, col] += 3 * card_value

    inactive = np.array([not grid.is_active(col) for col in range(values.shape[1])])
    gains[:, inactive] = -np.inf
    finite_gains = gains[np.isfinite(gains)]
    return float(finite_gains.max(initial=0.0))


def _reveal_scores(
    request: Request,
    game: Game,
    distribution: list[tuple[Card, float]],
    expected: float,
) -> NDArray[np.float64]:
    scores = np.zeros_like(request.player.grid._values())
    for card, probability in distribution:
        scores += probability * _placement_scores(
            request, game, card, expected, revealing=True
        )
    return scores


def _placement_scores(
    request: Request,
    game: Game,
    card: Card,
    expected: float,
    *,
    revealing: bool = False,
) -> NDArray[np.float64]:
    player = request.player
    grid = player.grid
    params = player.genome.params
    matches = grid._match(card)
    completed = grid._col_bonus(card)
    hidden = grid.face_down_and_active
    gain = grid._gain(card)
    if revealing:
        gain = np.zeros_like(gain)
    else:
        gain += hidden * params.w_remaining_value * (
            expected - EXPECTED_CARD_VALUE
        )
    creates_pair = (matches == 1) & (
        hidden | (grid._values(False) != card.value)
    )
    score = (
        params.w_gain * gain
        + params.w_match * matches
        + params.w_col_bonus * completed
        + params.w_reveal * grid._reveal()
        - params.w_breaks_match * grid._breaks_match(card)
        + params.w_pair * creates_pair
        + params.w_column_points * completed * (3 * card.value)
    )

    if not revealing:
        values = grid._values(False)
        next_grid = _next_grid(game, player)
        opponent_gains: dict[float, float] = {}
        for row, col in np.ndindex(score.shape):
            if grid.is_active(col):
                discarded = (
                    float(values.item(row, col))
                    if np.isfinite(values[row, col])
                    else expected
                )
                if discarded not in opponent_gains:
                    opponent_gains[discarded] = _opponent_gain(
                        discarded, next_grid, expected
                    )
                score[row, col] -= (
                    params.w_gain_next_player * opponent_gains[discarded]
                )

    if (
        not game.is_final_round
        and np.count_nonzero(hidden) == 1
        and np.count_nonzero(~grid.grid_face_up()) == 1
    ):
        row, col = np.argwhere(hidden)[0]
        own_values = grid._values(False)
        own_total = float(np.nansum(own_values)) + expected
        projected = own_total - expected + card.value
        if completed[row, col]:
            projected -= 3 * card.value
        opponents = [
            float(np.nansum(opponent.grid._values(False)))
            + expected * np.count_nonzero(opponent.grid.face_down_and_active)
            for opponent in game.players
            if opponent is not player
        ]
        if opponents and projected > 0:
            score[row, col] -= params.w_finish_risk * max(
                0.0, projected - min(opponents)
            )
    return score


def _positions(request: Request) -> list[Position]:
    positions = [
        option for option in request.options if isinstance(option, tuple)
    ]
    if not positions:
        raise ValueError(f"No valid positions for {request.phase}")
    return positions
