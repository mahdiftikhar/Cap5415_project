# RoboLab on UCF Newton

## Status

Prepared from the adjacent `cuMotion-setup-test` repository's
`docs/NEWTON_SETUP.md` and `docs/NEWTON_ROBOTICS_BASE.md` on 2026-11-15.
No RoboLab installation or simulator execution has been verified on Newton.
The root dependency lock resolves Python 3.12, RoboLab's `isaac60` extra,
Isaac Lab 3.0.0b2.post1, and Isaac Sim 6.0.1.0. A Linux x86_64 / glibc 2.35
installation dry run passed locally; this does not validate cluster execution.

## What we can reuse

The cuMotion experiment recorded these observations on 2026-10-31:

| Component | Previously observed |
| --- | --- |
| Access | `NID@newton.ist.ucf.edu`, with UCF network/VPN and ARCC access |
| Slurm account / partition | `course_cap5415` / `normal` |
| Host | x86_64, Rocky Linux 8.10, glibc 2.28 |
| Apptainer module | `apptainer/apptainer-1.5.3-go-1.25.7` |
| GPU / driver | H100 PCIe / 580.178.04 |
| uv | 0.12.17 |
| Working cuMotion image | CUDA 12.6.3 runtime / Ubuntu 22.04.5 / glibc 2.35 |
| Existing cuMotion installation | `~/cumotion` |

Reuse the Slurm + Apptainer workflow and existing uv executable. Give this
project a separate Python environment and caches. The cuMotion image and
environment were validated for planning, not Isaac Sim graphics or cameras.
Leave the working cuMotion installation intact.

## Resolve hardware and OS compatibility first

The resource listing supplied for this project on 2026-11-15 shows:

| Partitions | Advertised GPUs |
| --- | --- |
| `normal`, `preemptable` | H100 PCIe, V100 16 GB, V100 32 GB |
| `highgpu` | H100 80 GB HBM3 |
| `short`, `ucfit` | H200 NVL |

No RTX-capable GPU appears in this listing. H200 NVL does not resolve the
RTX requirement either; NVIDIA's support discussion identifies H200 as not
RTX compatible. Partition visibility also does not establish account access.
[NVIDIA support discussion](https://forums.developer.nvidia.com/t/questions-on-aodt-gpu-requirement/339708)

Isaac Sim 6 requires a supported GPU with RT cores. NVIDIA explicitly excludes
H100 and A100. Headless camera rendering still requires supported graphics
hardware. The previous notes list V100, H100, and H200 resources, but no
confirmed accessible RTX-capable allocation.
[Isaac Sim 6 requirements](https://docs.isaacsim.omniverse.nvidia.com/6.0.0/installation/requirements.html)

The locked Isaac Sim wheels target glibc 2.35, so `uv sync` directly on the
previously observed Rocky 8 host is insufficient. Use a compatible container
with the host NVIDIA driver exposed through Apptainer. The container must
also supply the simulator's required graphics libraries; the prior CUDA-only
image is not a verified simulator runtime. A container cannot supply RT cores.

## Next commands: discover available allocations

On the Mac, connect using your existing SSH setup or:

```bash
ssh NID@newton.ist.ucf.edu
```

On the Newton login node, run these lightweight checks:

```bash
sinfo -o '%P %a %l %D %G'
LMOD_PAGER=cat PAGER=cat module -t avail apptainer 2>&1
uv --version
uname -m
getconf GNU_LIBC_VERSION
```

These refresh the older resource/module observations. If no supported GPU is
listed, ask ARCC whether the course allocation can access an RTX-capable node
for Isaac Sim 6 camera rendering, and obtain its partition and GPU resource
name. Do not substitute the previously working H100 request.

Once an appropriate GPU resource is identified, request it through Slurm
using that actual resource name, account, and partition. Inside the allocated
compute shell, capture:

```bash
hostname
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
```

GPU jobs, large downloads, container preparation, and environment installation
belong in compute allocations. The earlier working CPU allocation request was:

```bash
srun --account=course_cap5415 --partition=normal --time=00:30:00 --cpus-per-task=2 --mem=8G --pty bash
```

That is a preparation allocation, not a resource recommendation for simulation.
[UCF Slurm instructions](https://arcc.ist.ucf.edu/docs/scheduler/scripts/)

## Runtime layout and installation plan

Reuse the layout proposed by the earlier robotics guide, choosing storage
with sufficient quota:

```text
~/robotics/
  containers/                       versioned Apptainer images
  tools/uv                          existing Newton uv executable
  projects/Cap5415_project/         repository and RoboLab submodule/assets
  runtimes/cap5415-isaac60-py312/    environment, managed Python, caches
  runs/cap5415/                     logs and results
```

The layout was proposed in the earlier guide; its existence on Newton has not
been confirmed. Clone this repository recursively on Newton, or transfer the
initialized source and real LFS assets without Mac virtual environments.

After hardware confirmation, prepare a versioned Ubuntu-based Apptainer
runtime with the libraries needed for the **pip-installed** simulator stack.
Run the project's existing `uv sync --locked` inside that runtime, with:

- `UV_PROJECT_ENVIRONMENT` pointing to the runtime's `.venv`.
- `UV_CACHE_DIR` and `UV_PYTHON_INSTALL_DIR` pointing to runtime-owned paths.
- `UV_LINK_MODE=copy` if shared storage cannot hardlink the cache.
- The project, runtime, tools, and output directories bound at stable paths.

For execution, use the same image and paths, `--cleanenv --nv`, and explicitly
preserve Slurm's `CUDA_VISIBLE_DEVICES` when set. Use `uv run --no-sync` after
installation. Apptainer GPU/graphics compatibility must be checked on the
allocated node. [Apptainer GPU support](https://apptainer.org/docs/user/main/gpu.html)

An alternative is adapting RoboLab's official Isaac Lab 3 beta container
route. That uses the image's bundled environment and needs a separate
installation plan; do not blindly sync over it with the root environment.
See [RoboLab's Isaac Sim 6 guide](../third_party/RoboLab/docs/isaac_sim_6.md).

## Validation required before calling this working

1. Confirm the allocated GPU and driver support Isaac Sim 6.
2. Confirm the container's OS libraries, GPU visibility, and graphics access.
3. Install the locked environment and report installed versions.
4. Initialize Isaac Sim headlessly and step physics.
5. Run the README's single-task RoboLab check and inspect an actual nonempty
   camera image/video, including the robot's gripper behavior on Isaac Lab 3 beta.

Record the successful image checksum, allocation resource, versions, commands,
and output. Simulator startup alone does not verify the vision workload.
If no supported GPU is accessible, use Newton for policy inference/training
and run RoboLab simulation on a supported RTX workstation/server; RoboLab's
policy server/client architecture allows those workloads to be separate.
