"""Compares both predictors on different paths of objects."""

import argparse
import csv
from dataclasses import replace
from pathlib import Path

import numpy as np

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

# Lists the start times to test
STARTS = tuple(round(0.1 * i, 1) for i in range(1, 20))


# Creates setups that start moving at different times
def sweep_setups() -> dict:
    return {
        f"start_{t:.1f}s": {
            "initial_stationary_s": t,
            "final_stationary_s": round(2.0 - t, 3),
        }
        for t in STARTS
    }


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
    parser.add_argument(
        "--sweep", action="store_true", help="Test different move start times instead"
    )
    parser.add_argument(
        "--wrist", action="store_true", help="Use the robot hand camera"
    )
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=False)
    setups = sweep_setups() if args.sweep else SETUPS
    summary = {}
    for name, changes in setups.items():
        folder = args.output / name
        config = replace(
            GeneratorConfig(),
            count=args.count,
            output=str(folder / "dataset"),
            **changes,
        )
        print(f"Running {name}...", flush=True)
        summary[name] = run(folder, config, args.hz, args.restore, args.wrist)
    (args.output / "summary.json").write_text(canonical_json(summary))
    save_table(summary, args.output / "results.csv")
    show(summary)


# Runs one test setup and scores it
def run(
    folder: Path, config: GeneratorConfig, hz: float, robot: bool, wrist: bool
) -> dict:
    episodes = load_dataset(generate_dataset(config))
    for episode in episodes:
        output = folder / "observations" / episode.episode_id
        with ObservationWriter(
            output, episode.camera, hz, depth=True, video=False, egocentric=wrist
        ) as writer:
            replay(episode, render=True, observation_hz=hz, on_frame=writer.record)

    result = {"closest_gap_m": {e.episode_id: e.closest_gap() for e in episodes}}
    for method in METHODS:
        path = folder / f"{method}_predictions.json"
        write_rgbd_predictions(folder / "observations", path, method)
        predictions = load_predictions(path)
        result[method] = evaluate(episodes, predictions)
        add_spread(result[method])
        if robot:
            result[method]["returned_rate"] = return_objects(episodes, predictions)
    return result


# Adds the spread and worst errors
def add_spread(score: dict) -> None:
    for side in ("original", "final"):
        errors = [e[f"{side}_position_error_m"] for e in score["episodes"]]
        score[f"{side}_error_std_m"] = float(np.std(errors))
        score[f"{side}_error_max_m"] = float(np.max(errors))


# Returns each object with the robot
def return_objects(episodes: list, predictions: list[Prediction]) -> float:
    by_id = {p.episode_id: p for p in predictions}
    wins = sum(restore(e, by_id[e.episode_id]).success for e in episodes)
    return wins / len(episodes)


# Saves the results for graphs
def save_table(summary: dict, path: Path) -> None:
    with path.open("x", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "setup",
                "method",
                "identity",
                "start_mean_mm",
                "start_std_mm",
                "start_max_mm",
                "end_mean_mm",
                "end_std_mm",
                "end_max_mm",
                "success",
                "returned",
            ]
        )
        for name, result in summary.items():
            for method in METHODS:
                m = result[method]
                writer.writerow(
                    [
                        name,
                        method,
                        m["identity_accuracy"],
                        *mm(m, "original"),
                        *mm(m, "final"),
                        m["success_rate"],
                        m.get("returned_rate", ""),
                    ]
                )


# Gets mean, spread, and worst error in mm
def mm(m: dict, side: str) -> list[float]:
    return [
        round(m[f"mean_{side}_position_error_m"] * 1000, 2),
        round(m[f"{side}_error_std_m"] * 1000, 2),
        round(m[f"{side}_error_max_m"] * 1000, 2),
    ]


# Prints the results table
def show(summary: dict) -> None:
    print(
        f"\n{'setup':<11}{'method':<10}{'identity':>9}"
        f"{'start err (sd)':>17}{'worst':>8}{'end err (sd)':>17}{'worst':>8}"
        f"{'success':>9}{'returned':>10}"
    )
    for name, result in summary.items():
        for method in METHODS:
            m = result[method]
            start, start_std, start_max = mm(m, "original")
            end, end_std, end_max = mm(m, "final")
            returned = m.get("returned_rate")
            print(
                f"{name:<11}{method:<10}"
                f"{m['identity_accuracy']:>9.0%}"
                f"{start:>9.1f} ({start_std:.1f})mm{start_max:>6.1f}mm"
                f"{end:>9.1f} ({end_std:.1f})mm{end_max:>6.1f}mm"
                f"{m['success_rate']:>9.0%}"
                f"{'-' if returned is None else f'{returned:.0%}':>10}"
            )


if __name__ == "__main__":
    main()
