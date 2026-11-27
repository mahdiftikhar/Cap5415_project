"""Compares both predictors on different paths of objects."""

import argparse
from dataclasses import replace
from pathlib import Path

from object_restore.episodes.generator import (
    GeneratorConfig,
    generate_dataset,
    load_dataset,
)
from object_restore.episodes.replay import replay
from object_restore.episodes.schema import canonical_json
from object_restore.evaluation.evaluator import evaluate, load_predictions
from object_restore.observations.camera import ObservationWriter
from object_restore.perception.base import Prediction
from object_restore.perception.displacement import write_rgbd_predictions
from object_restore.simulation.restoration import restore

# Lists every test setup
SETUPS = {
    "straight": {},
    "detour": {"path": "detour"},
    "zigzag": {"path": "zigzag"},
    "erratic": {"path": "erratic"},
    "near_1cm": {"near_m": 0.01},
    "near_3cm": {"near_m": 0.03},
    "near_6cm": {"near_m": 0.06},
}
METHODS = ("snapshot", "clip")


# Runs every test setup
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("outputs/experiments/paths_001")
    )
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--hz", type=float, default=5)
    parser.add_argument(
        "--restore", action="store_true", help="Also have the robot return objects"
    )
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=False)
    summary = {}
    for name, changes in SETUPS.items():
        folder = args.output / name
        config = replace(
            GeneratorConfig(),
            count=args.count,
            output=str(folder / "dataset"),
            **changes,
        )
        print(f"Running {name}...", flush=True)
        summary[name] = run(folder, config, args.hz, args.restore)
    (args.output / "summary.json").write_text(canonical_json(summary))
    show(summary)


# Runs one test setup and scores it
def run(folder: Path, config: GeneratorConfig, hz: float, robot: bool) -> dict:
    episodes = load_dataset(generate_dataset(config))
    for episode in episodes:
        output = folder / "observations" / episode.episode_id
        with ObservationWriter(
            output, episode.camera, hz, depth=True, video=False
        ) as writer:
            replay(episode, render=True, observation_hz=hz, on_frame=writer.record)

    result = {"closest_gap_m": {e.episode_id: e.closest_gap() for e in episodes}}
    for method in METHODS:
        path = folder / f"{method}_predictions.json"
        write_rgbd_predictions(folder / "observations", path, method)
        predictions = load_predictions(path)
        result[method] = evaluate(episodes, predictions)
        if robot:
            result[method]["returned_rate"] = return_objects(episodes, predictions)
    return result


# Returns each object with the robot
def return_objects(episodes: list, predictions: list[Prediction]) -> float:
    by_id = {p.episode_id: p for p in predictions}
    wins = sum(restore(e, by_id[e.episode_id]).success for e in episodes)
    return wins / len(episodes)


# Prints the results table
def show(summary: dict) -> None:
    print(
        f"\n{'setup':<10}{'method':<10}{'identity':>9}{'start err':>11}"
        f"{'end err':>10}{'success':>9}{'returned':>10}"
    )
    for name, result in summary.items():
        for method in METHODS:
            m = result[method]
            print(
                f"{name:<10}{method:<10}"
                f"{m['identity_accuracy']:>9.0%}"
                f"{m['mean_original_position_error_m'] * 1000:>9.1f}mm"
                f"{m['mean_final_position_error_m'] * 1000:>8.1f}mm"
                f"{m['success_rate']:>9.0%}"
                f"{m.get('returned_rate', float('nan')):>10.0%}"
            )


if __name__ == "__main__":
    main()
