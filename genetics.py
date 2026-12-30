from __future__ import annotations

import logging
import multiprocessing
import random
import sys
import time
from collections.abc import Generator
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from copy import deepcopy
from logging.handlers import QueueHandler, QueueListener
from multiprocessing.queues import Queue
from pathlib import Path

from ai import choose_ai
from game import Game, Phase, Request
from genome import Genome, load_latest_genome
from player import BaselinePlayer, Player

MAX_STALLED_TURNS = 20
PROGRESS_INTERVAL = 60.0
logger = logging.getLogger("skyjo.training")


@contextmanager
def _training_logging() -> Generator[Queue[logging.LogRecord]]:
    log_queue: Queue[logging.LogRecord] = multiprocessing.get_context(
        "spawn"
    ).Queue()
    file_handler = logging.FileHandler("training.log", encoding="utf-8")
    console_handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)
    listener = QueueListener(log_queue, file_handler, console_handler)
    queue_handler = QueueHandler(log_queue)
    previous_handlers = logger.handlers[:]
    previous_level = logger.level
    previous_propagate = logger.propagate
    logger.handlers = [queue_handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    listener.start()
    try:
        yield log_queue
    finally:
        listener.stop()
        logger.handlers = previous_handlers
        logger.setLevel(previous_level)
        logger.propagate = previous_propagate
        queue_handler.close()
        file_handler.close()
        console_handler.close()
        log_queue.close()
        log_queue.join_thread()


def _configure_worker_logging(log_queue: Queue[logging.LogRecord]) -> None:
    logger.handlers = [QueueHandler(log_queue)]
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _log_progress(
    label: str,
    completed: int,
    total: int,
    elapsed: float,
    game_status: str,
    metrics: str,
) -> None:
    estimate = (
        f", estimated remaining {elapsed * (total - completed) / completed:.0f}s"
        if completed
        else ""
    )
    logger.info(
        f"[{label}] {completed}/{total} games complete; {game_status}; "
        f"elapsed {elapsed:.0f}s{estimate}; {metrics}"
    )


def crossover(a: Genome, b: Genome) -> Genome:
    child = Genome()
    child_params = vars(child.params)
    a_params, b_params = vars(a.params), vars(b.params)
    for name in child_params:
        child_params[name] = random.choice((a_params[name], b_params[name]))
    return child


def mutate(g: Genome, rate=0.1, sigma=0.1) -> Genome:
    params = vars(g.params)
    for name in params:
        if random.random() < rate:
            params[name] += random.gauss(0, sigma)
    return g


def evaluate(
    genome: Genome,
    enemy_genome: Genome | list[Genome | None],
    n_games=200,
    seed=None,
    progress_label: str | None = None,
) -> float:
    enemies = (
        enemy_genome if isinstance(enemy_genome, list) else [enemy_genome]
    )
    if not enemies:
        raise ValueError("At least one opponent is required")
    game_seeds = random.Random(seed)
    points = 0.0
    started = time.monotonic()
    last_progress = started
    candidate_forfeits = 0
    opponent_forfeits = 0
    exhausted_games = 0
    slowest_decision = 0.0
    slowest_phase = "none"
    if progress_label is not None:
        logger.info(
            f"[{progress_label}] Starting {n_games} games against "
            f"{len(enemies)} opponents"
        )
    for i in range(n_games):
        enemy_index = (i // 2) % len(enemies)
        enemy = enemies[enemy_index]
        opponent_label = (
            "baseline" if enemy is None else f"opponent {enemy_index + 1}"
        )
        game_started = time.monotonic()
        turns = 0
        candidate = Player(f"genome {i}", genome)
        opponent = (
            BaselinePlayer(f"baseline {i}")
            if enemy is None
            else Player(f"enemy {i}", enemy)
        )
        players = [candidate, opponent]
        if i % 2:
            players.reverse()
        random.seed(game_seeds.getrandbits(128))
        game = Game(players=players)
        gen = game.play()
        forfeited: Player | None = None
        exhausted = False
        try:
            msg = next(gen)
            while True:
                if isinstance(msg, Request):
                    if msg.phase == Phase.CHOOSE_PILE:
                        turns += 1
                    now = time.monotonic()
                    if (
                        progress_label is not None
                        and now - last_progress >= PROGRESS_INTERVAL
                    ):
                        actor = (
                            "candidate" if msg.player is candidate else "opponent"
                        )
                        _log_progress(
                            progress_label,
                            i,
                            n_games,
                            now - started,
                            f"game {i + 1} vs {opponent_label}, turn {turns}, "
                            f"{actor} {msg.phase.name}, deck {game.deck.count}; "
                            f"current game {now - game_started:.0f}s",
                            f"slowest decision {slowest_decision:.2f}s "
                            f"({slowest_phase}); forfeits (candidate/opponent) "
                            f"{candidate_forfeits}/{opponent_forfeits}, "
                            f"deck exhausted {exhausted_games}",
                        )
                        last_progress = now
                    if (
                        msg.phase == Phase.CHOOSE_PILE
                        and msg.player.stalled_turns >= MAX_STALLED_TURNS
                    ):
                        forfeited = msg.player
                        break
                    if msg.phase == Phase.CHOOSE_PILE and game.deck.count == 0:
                        exhausted = True
                        break
                    decision_started = time.monotonic()
                    answer = choose_ai(msg, game)
                    decision_time = time.monotonic() - decision_started
                    if decision_time > slowest_decision:
                        slowest_decision = decision_time
                        actor = (
                            "candidate" if msg.player is candidate else "opponent"
                        )
                        slowest_phase = f"{actor} {msg.phase.name}"
                    msg = gen.send(answer)
                else:
                    msg = next(gen)
        except StopIteration:
            pass
        finally:
            gen.close()
        if forfeited is not None:
            candidate_forfeits += forfeited is candidate
            opponent_forfeits += forfeited is opponent
            points += forfeited is opponent
        elif exhausted:
            exhausted_games += 1
            points += 0.5
        elif candidate.total_score() < opponent.total_score():
            points += 1
        elif candidate.total_score() == opponent.total_score():
            points += 0.5
    fitness = points / n_games
    if progress_label is not None:
        logger.info(
            f"[{progress_label}] Finished {n_games} games in "
            f"{time.monotonic() - started:.0f}s; fitness {fitness:.3f}; "
            f"forfeits (candidate/opponent) "
            f"{candidate_forfeits}/{opponent_forfeits}, "
            f"deck exhausted {exhausted_games}; "
            f"slowest decision {slowest_decision:.2f}s ({slowest_phase})"
        )
    return fitness


def select_fittest(pop, k=5) -> Genome:
    """Tournament selection: return the fittest among k randomly chosen genomes."""
    return max(random.sample(pop, k), key=lambda g: g.fitness)


def evolve(pop_size=50, generations=20):
    with _training_logging() as log_queue:
        logger.info("Starting training; appending logs to training.log")
        best_genome = _evolve(pop_size, generations, log_queue)
        logger.info("Best genome fitness: %s", best_genome.fitness)
        return best_genome


def _evolve(
    pop_size: int, generations: int, log_queue: Queue[logging.LogRecord]
) -> Genome:
    start_genome: Genome = load_latest_genome(19, on_load=logger.info)
    population = [deepcopy(start_genome)] + [
        mutate(deepcopy(start_genome)) for _ in range(pop_size - 1)
    ]

    enemy_genome: Genome = load_latest_genome(15, on_load=logger.info)
    opponents: list[Genome | None] = [None, enemy_genome, start_genome]

    with ProcessPoolExecutor(
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_configure_worker_logging,
        initargs=(log_queue,),
    ) as executor:
        for generation in range(generations):
            generation_started = time.monotonic()
            seed = random.getrandbits(128)
            logger.info(
                f"Generation {generation}: evaluating {len(population)} "
                f"genomes over 200 games each; seed {seed}"
            )
            evaluations = {
                executor.submit(
                    evaluate,
                    genome,
                    opponents,
                    200,
                    seed,
                    f"generation {generation}, genome {index + 1}/{len(population)}",
                ): (genome, index)
                for index, genome in enumerate(population)
            }
            for completed, future in enumerate(as_completed(evaluations), 1):
                genome, index = evaluations[future]
                error = future.exception()
                if error is not None:
                    logger.error(
                        f"Generation {generation}, genome {index + 1} failed: "
                        f"{type(error).__name__}: {error}",
                        exc_info=error,
                    )
                genome.fitness = future.result()
                logger.info(
                    f"Evaluated {completed}/{len(population)} genomes; "
                    f"generation elapsed {time.monotonic() - generation_started:.0f}s"
                )

            population.sort(key=lambda g: g.fitness, reverse=True)
            logger.info(
                "Generation %s: best fitness %s",
                generation,
                population[0].fitness,
            )
            # Keep the three overall best genomes unchanged; they can also be
            # chosen as parents because selection below samples the full population.
            elite = population[:3]
            opponents = [None, enemy_genome, start_genome, deepcopy(elite[0])]
            children = [
                mutate(
                    crossover(
                        select_fittest(population), select_fittest(population)
                    )
                )
                for _ in range(pop_size - len(elite))
            ]
            population = elite + children

            for g in elite:
                filepath = f"./genomes/genome_{generation}_{population.index(g)}.json"
                if Path(filepath).exists():
                    logger.warning("Overwriting existing genome %s", filepath)
                g.save(filepath)

    return population[0]


if __name__ == "__main__":
    random.seed(23)
    evolve()
