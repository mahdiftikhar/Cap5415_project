# CAP5415 Project

Computer vision coursework project for CAP5415 at UCF, using [NVIDIA RoboLab](https://github.com/NVlabs/RoboLab) for robot manipulation simulation and evaluation.

RoboLab is tracked as a Git submodule in `third_party/RoboLab`. Project code belongs in `src/`; the submodule records the upstream version used by this project.

## Prerequisites

- Git and [Git LFS](https://git-lfs.com/) for RoboLab's simulation assets.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for Python and environment management.
- For simulation: an x86_64 Linux machine with an NVIDIA RTX GPU, an Isaac Sim 6 compatible NVIDIA driver, and `ffmpeg`. See [NVIDIA's Isaac Sim requirements](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/requirements.html) for supported OS and driver versions. This project's uv environment targets Linux x86_64; macOS can be used for editing project code.

Install uv on Linux or macOS:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Restart your terminal after installation, then check:

```bash
uv --version
```

On Ubuntu, install the system dependencies:

```bash
sudo apt update
sudo apt install git curl git-lfs ffmpeg
git lfs install
```

For the RTX 4090 lab workstation, use Ubuntu 22.04 or 24.04. Check the machine before installation:

```bash
nvidia-smi
getconf GNU_LIBC_VERSION
df -h .
```

Isaac Sim 6's Linux wheels require glibc 2.35+. NVIDIA lists Linux driver 580.95.05 as a tested version for Isaac Sim 6.0; check the [versioned requirements](https://docs.isaacsim.omniverse.nvidia.com/6.0.0/installation/requirements.html) when choosing a driver. Plan for at least 32 GB RAM and ample SSD space for simulator packages, assets, and caches. Install or update the system NVIDIA driver separately if needed; uv manages the Python packages.

## Clone the project

Clone with submodules so RoboLab is checked out at the version recorded by this project:

```bash
git clone --recurse-submodules https://github.com/mahdiftikhar/Cap5415_project.git
cd Cap5415_project
git -C third_party/RoboLab lfs pull
```

If you already cloned without submodules, run these commands from the project root:

```bash
git submodule update --init --recursive
git -C third_party/RoboLab lfs pull
```

After pulling project updates, repeat those last two commands to sync the recorded submodule revision and its assets.

## Set up the environment with uv

The target is the RTX 4090 lab workstation. See the [Newton investigation notes](docs/NEWTON_SETUP.md) for why the cluster's listed GPUs do not support the existing RoboLab camera-rendering setup.

The project uses **Python 3.12, Isaac Sim 6.0.1, and Isaac Lab 3.0.0b2.post1**, following [RoboLab's Isaac Sim 6 setup](third_party/RoboLab/docs/isaac_sim_6.md). Isaac Lab 3 is a beta release.

On the Linux GPU machine, run from the project root:

```bash
uv python install 3.12
uv sync --locked
uv run python --version
```

This creates the root `.venv` and installs RoboLab from the submodule in editable mode, including its `isaac60` dependencies. The root configuration includes the NVIDIA and CUDA PyTorch indexes and RoboLab's build settings. Downloads can be large.

Use this single root environment for project code and simulation. `uv run` selects it automatically, so shell activation is unnecessary. Running `uv sync` inside the submodule would create a separate environment using RoboLab's upstream configuration.

The root `uv.lock` records the project dependency resolution. Commit it alongside changes to `pyproject.toml`. Use `uv sync --locked` to require that exact resolution on subsequent installs. See [uv's project guide](https://docs.astral.sh/uv/guides/projects/) for the environment workflow.

### Verify the installation

Check the Python version and installed package metadata:

```bash
uv run python --version
uv run python -c 'from importlib.metadata import version; print({p: version(p) for p in ("robolab", "isaaclab", "isaacsim")})'
```

For an end-to-end simulation check, run an episode with random actions:

```bash
uv run python third_party/RoboLab/examples/run_empty.py --task BananaInBowlTask --headless
```

Isaac Sim requires acceptance of the NVIDIA Omniverse EULA. Follow the first-run prompt, or, after reviewing and accepting its terms, set `OMNI_KIT_ACCEPT_EULA=Y` in your shell before running headlessly.

## Repository layout

```text
.
├── README.md
├── pyproject.toml         # Python 3.12 and RoboLab / Isaac Sim 6 dependencies
├── uv.lock                # Resolved project dependencies
├── src/                  # Project code
└── third_party/
    └── RoboLab/           # Upstream Git submodule; editable dependency
```

For tasks, policies, assets, and evaluation examples, see the [RoboLab README](third_party/RoboLab/README.md) and [documentation](third_party/RoboLab/docs/README.md).
