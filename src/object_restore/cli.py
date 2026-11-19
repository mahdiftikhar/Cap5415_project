"""Small argparse entry points; generation is always an explicit operation."""

import argparse
from dataclasses import asdict, replace
from pathlib import Path

from object_restore.episodes.generator import (
    GeneratorConfig,
    generate_dataset,
    load_dataset,
    regenerate_episode,
)
from object_restore.episodes.schema import Episode, canonical_json
from object_restore.evaluation.evaluator import (
    evaluate,
    load_predictions,
    write_oracle_predictions,
)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("generate")
    generate.add_argument("--config", type=Path, default=Path("configs/dataset.toml"))
    generate.add_argument("--count", type=int)
    generate.add_argument("--output", type=Path)
    regenerate = commands.add_parser(
        "regenerate", help="Verify and reproduce one episode specification"
    )
    regenerate.add_argument("--episode", type=Path, required=True)
    regenerate.add_argument("--output", type=Path, required=True)
    play = commands.add_parser("replay")
    play.add_argument("--episode", type=Path, required=True)
    play.add_argument(
        "--render", action="store_true", help="Capture frames and MP4; no live viewer"
    )
    play.add_argument("--depth", action="store_true")
    play.add_argument(
        "--egocentric",
        action="store_true",
        help="Capture Panda wrist camera with a 100-degree vertical field of view",
    )
    play.add_argument("--no-video", action="store_true")
    play.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing observation frames/video in the capture directory",
    )
    play.add_argument("--observation-hz", type=float)
    play.add_argument("--output", type=Path)
    storm = commands.add_parser("storm", help="Simulate seeded tabletop wind gusts")
    storm.add_argument("--episode", type=Path, required=True)
    storm.add_argument("--seed", type=int, help="Defaults to the episode seed")
    storm_mode = storm.add_mutually_exclusive_group()
    storm_mode.add_argument(
        "--mixed",
        action="store_true",
        help="Use a block, cylinder, and ball with aerodynamic drag",
    )
    storm_mode.add_argument(
        "--gust-force-n",
        type=float,
        help="Override the peak force per object in newtons",
    )
    storm.add_argument(
        "--wind-speed-m-s",
        type=float,
        help="Peak gust speed for --mixed (default: 14 m/s)",
    )
    storm.add_argument(
        "--capture",
        type=Path,
        help="Save wrist-camera RGB-D and MP4 to a new directory",
    )
    tracks = commands.add_parser("track", help="Visualize RGB detections and tracks")
    tracks.add_argument("--observations", type=Path, required=True)
    tracks.add_argument("--output", type=Path, required=True)
    tracks.add_argument("--no-video", action="store_true")
    predict = commands.add_parser(
        "predict", help="Predict displacement from RGB-D caches"
    )
    predict.add_argument("--observations", type=Path, required=True)
    predict.add_argument("--output", type=Path, required=True)
    restoration = commands.add_parser(
        "restore", help="Pick and return one cube using saved displacement predictions"
    )
    restoration.add_argument("--episode", type=Path, required=True)
    restoration.add_argument("--predictions", type=Path, required=True)
    restoration.add_argument("--capture", type=Path, help="Save RGB frames and MP4")
    planned = commands.add_parser(
        "plan-restore",
        help="Restore an object using pretrained vision and motion planning",
    )
    planned.add_argument("--models", type=Path, default=Path("outputs/planning/models"))
    planned.add_argument("--seed", type=int, default=5)
    planned.add_argument("--move", choices=("can", "lemon", "bread"), default="can")
    planned.add_argument("--clutter", action="store_true", help="Add a tall cereal box")
    planned.add_argument(
        "--device",
        choices=("auto", "mps", "cpu"),
        default="auto",
        help="Model device. Auto uses MPS when available, otherwise CPU",
    )
    planned_output = planned.add_mutually_exclusive_group()
    planned_output.add_argument(
        "--capture", type=Path, help="Save external camera frames and MP4"
    )
    planned_output.add_argument(
        "--visualize",
        type=Path,
        metavar="VIDEO.mp4",
        help="Save displacement, wrist-camera predictions, and the robot return as an MP4",
    )
    oracle = commands.add_parser(
        "oracle", help="Write TEST ORACLE ground-truth predictions"
    )
    oracle.add_argument("--dataset", type=Path, required=True)
    oracle.add_argument("--output", type=Path, required=True)
    evaluation = commands.add_parser("evaluate")
    evaluation.add_argument("--dataset", type=Path, required=True)
    evaluation.add_argument("--predictions", type=Path, required=True)
    evaluation.add_argument("--tolerance-m", type=float, default=0.02)
    evaluation.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    if args.command == "generate":
        config = GeneratorConfig.load(args.config)
        if args.count is not None:
            config = replace(config, count=args.count)
        if args.output is not None:
            config = replace(config, output=str(args.output))
        print(f"Finalized dataset: {generate_dataset(config)}")
    elif args.command == "regenerate":
        regenerate_episode(Episode.load(args.episode), args.output)
        print(f"Regenerated and verified episode: {args.output}")
    elif args.command == "replay":
        from object_restore.episodes.replay import replay
        from object_restore.observations.camera import ObservationWriter

        if not args.render and (
            args.depth
            or args.output
            or args.no_video
            or args.egocentric
            or args.overwrite
        ):
            parser.error(
                "--depth, --output, --no-video, --egocentric, and --overwrite require --render"
            )
        episode = Episode.load(args.episode)
        hz = (
            args.observation_hz
            if args.observation_hz is not None
            else episode.generation_config["observation_hz"]
        )
        if args.render:
            output = (
                args.output
                or Path("outputs/observations")
                / args.episode.parent.name
                / episode.episode_id
            )
            if args.egocentric and args.output is None:
                output = output / "robot0_eye_in_hand"
            with ObservationWriter(
                output,
                episode.camera,
                hz,
                depth=args.depth,
                video=not args.no_video,
                egocentric=args.egocentric,
                overwrite=args.overwrite,
            ) as writer:
                result = replay(
                    episode, render=True, observation_hz=hz, on_frame=writer.record
                )
            print(f"Observations: {output}")
        else:
            result = replay(episode, observation_hz=hz)
        print(canonical_json(asdict(result)), end="")
    elif args.command == "storm":
        from object_restore.observations.camera import ObservationWriter
        from object_restore.simulation.storm import simulate_storm

        if args.wind_speed_m_s is not None and not args.mixed:
            parser.error("--wind-speed-m-s requires --mixed")
        episode = Episode.load(args.episode)
        hz = episode.generation_config["observation_hz"]
        if args.capture:
            with ObservationWriter(
                args.capture, episode.camera, hz, depth=True, egocentric=True
            ) as writer:
                result = simulate_storm(
                    episode,
                    seed=args.seed,
                    gust_force_n=args.gust_force_n,
                    mixed=args.mixed,
                    wind_speed_m_s=args.wind_speed_m_s,
                    render=True,
                    observation_hz=hz,
                    on_frame=writer.record,
                )
        else:
            result = simulate_storm(
                episode,
                seed=args.seed,
                gust_force_n=args.gust_force_n,
                mixed=args.mixed,
                wind_speed_m_s=args.wind_speed_m_s,
            )
        print(canonical_json(asdict(result)), end="")
    elif args.command == "track":
        from object_restore.perception.visualize import visualize_tracks

        count = visualize_tracks(
            args.observations, args.output, video=not args.no_video
        )
        print(f"Annotated {count} frames: {args.output}")
    elif args.command == "predict":
        from object_restore.perception.displacement import write_rgbd_predictions

        write_rgbd_predictions(args.observations, args.output)
        print(f"Vision predictions: {args.output}")
    elif args.command == "restore":
        from object_restore.observations.camera import ObservationWriter
        from object_restore.simulation.restoration import CAPTURE_HZ, restore

        episode = Episode.load(args.episode)
        matches = [
            prediction
            for prediction in load_predictions(args.predictions)
            if prediction.episode_id == episode.episode_id
        ]
        if len(matches) != 1:
            parser.error(f"Expected exactly one prediction for {episode.episode_id}")
        if args.capture:
            with ObservationWriter(args.capture, episode.camera, CAPTURE_HZ) as writer:
                result = restore(episode, matches[0], on_frame=writer.record)
        else:
            result = restore(episode, matches[0])
        print(canonical_json(asdict(result)), end="")
        if not result.success:
            raise SystemExit(1)
    elif args.command == "plan-restore":
        from object_restore.observations.camera import ObservationWriter
        from object_restore.planning.restore import CAPTURE_HZ, run_planned_trial
        from object_restore.planning.scene import CAMERA

        if args.visualize:
            from object_restore.planning.visualization import open_trial_video

            with open_trial_video(args.visualize, CAPTURE_HZ) as visualization:
                result = run_planned_trial(
                    args.models,
                    args.seed,
                    args.move,
                    clutter=args.clutter,
                    device=args.device,
                    visualization=visualization,
                )
        elif args.capture:
            with ObservationWriter(args.capture, CAMERA, CAPTURE_HZ) as writer:
                result = run_planned_trial(
                    args.models,
                    args.seed,
                    args.move,
                    clutter=args.clutter,
                    device=args.device,
                    writer=writer,
                )
        else:
            result = run_planned_trial(
                args.models,
                args.seed,
                args.move,
                clutter=args.clutter,
                device=args.device,
            )
        print(canonical_json(result), end="")
        if not result["success"]:
            raise SystemExit(1)
    elif args.command == "oracle":
        write_oracle_predictions(load_dataset(args.dataset), args.output)
        print(f"TEST ORACLE predictions: {args.output}")
    else:
        result = evaluate(
            load_dataset(args.dataset),
            load_predictions(args.predictions),
            tolerance_m=args.tolerance_m,
        )
        serialized = canonical_json(result)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x") as stream:
                stream.write(serialized)
        print(serialized, end="")
