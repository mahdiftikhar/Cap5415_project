"""Render the built-in Panda PickPlace environment, without a custom task."""

from pathlib import Path

import numpy as np
import robosuite as suite
from PIL import Image


# Saves one picture of the robot
def main() -> None:
    """Run 20 simulation steps and save a validated frame, closing on failure."""
    env = suite.make(
        env_name="PickPlace",
        robots="Panda",
        has_renderer=False,
        has_offscreen_renderer=True,
        use_camera_obs=True,
        camera_names="agentview",
        camera_heights=720,
        camera_widths=960,
        seed=42,
    )
    try:
        observation = env.reset()

        # Exercise the simulation without a custom controller.
        action = np.zeros(env.action_dim)
        for _ in range(20):
            observation, _, _, _ = env.step(action)

        if not np.isfinite(env.sim.data.qpos).all():
            raise RuntimeError("Simulation produced non-finite joint positions")

        frame = observation["agentview_image"]
        if frame.shape != (720, 960, 3) or not frame.std() > 1:
            raise RuntimeError("Expected a nonblank 960x720 RGB camera frame")

        output = Path(__file__).resolve().parents[1] / "outputs" / "panda_pickplace.png"
        output.parent.mkdir(exist_ok=True)

        # robosuite's OpenGL image convention has its origin at bottom left.
        Image.fromarray(frame[::-1]).save(output)
        print(f"Saved {output.resolve()} (960x720); 20 simulation steps passed.")
    finally:
        env.close()


if __name__ == "__main__":
    main()
