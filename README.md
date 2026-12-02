<div align="center">

# Photo2Print

**Photo in, printable 3D model out. Runs on your own GPU.**

A local front end for Tencent's Hunyuan3D. You drop in one photo (or up to four), pick a quality and get a watertight mesh as STL, GLB and OBJ, with a 3D preview on a print bed. Nothing is uploaded anywhere.

![Status: demo engine](https://img.shields.io/badge/status-demo%20engine-0B1016?style=flat-square)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-0B1016?style=flat-square&logo=python&logoColor=DCEFF8)
![NVIDIA 8 GB+](https://img.shields.io/badge/GPU-NVIDIA%208%20GB%2B-0B1016?style=flat-square&logo=nvidia&logoColor=DCEFF8)
[![MIT](https://img.shields.io/badge/license-MIT-0B1016?style=flat-square)](LICENSE)

[**Run the demo**](#run) &nbsp;·&nbsp; [**Settings**](#settings) &nbsp;·&nbsp; [FAQ](#faq) &nbsp;·&nbsp; [Report an issue](https://github.com/0nskal/photo2print/issues)

**English** · [Polski](README.pl.md)

<img src="docs/screenshot-result.png" alt="A finished model in the preview, with stats and downloads" width="880">

</div>

## Status

The app, the API, the job queue and the UI are finished and tested with a demo engine that needs no GPU. The real Hunyuan3D engine (`backend/engines/hunyuan.py`) and the installers are not written yet. Until then the app starts in demo mode and says so in the top bar.

## What you get

- **One photo** (Hunyuan3D-2.1) or **several photos** (Hunyuan3D-2mv: front required, back, left and right optional).
- Shape only, no texture. The mesh is closed (watertight), so a slicer accepts it without repair.
- STL (Z-up, sitting on the build plate), GLB and OBJ.
- Live progress with the overall percentage, the current stage and a time estimate, plus cancel. Jobs queue up, one runs at a time.
- 3D preview with orbit, front/side/top views and solid/wireframe.
- Polish and English UI (follows the browser language).
- Works offline. The server listens on 127.0.0.1 only.

![Generating: percentage, stages and the layers rising in the preview](docs/screenshot-progress.png)

## Requirements

Demo mode (no AI, to try the app): Python 3.10 or newer, any OS.

Real generation (once the engine lands):

- Windows or Linux
- NVIDIA GPU with at least 8 GB VRAM
- about 20 GB of free disk space for the models
- Python 3.10

## Install

The installer is in preparation. This is the plan, the commands do not exist yet:

```
git clone https://github.com/0nskal/photo2print
cd photo2print
.\install.ps1        # Windows
./install.sh         # Linux
```

It will create a virtual environment, install the dependencies and download the models from the official Hugging Face repositories.

To run the demo today:

```
git clone https://github.com/0nskal/photo2print
cd photo2print
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
```

## Run

```
python -m photo2print            # opens http://127.0.0.1:7870/
python -m photo2print --demo     # force the demo engine
python -m photo2print --no-browser
```

Environment variables:

| Variable | Meaning |
|---|---|
| `P2P_ENGINE` | `hunyuan` (default, falls back to the demo engine with a message in the UI) or `mock` |
| `P2P_PORT` | port, default 7870 |
| `P2P_MOCK_SECONDS` | how long a demo job takes at 50 steps, default 15 |
| `P2P_DATA_DIR` | where finished jobs are kept, default a temp folder (the last 20 are kept) |

### Demo mode

The demo engine ignores your photo. It builds a small robot figurine from a signed distance field, pacing the stages like the real thing, so you can see the whole flow: upload, queue, progress, 3D preview, downloads, cancel, errors. The seed changes the pose, and the same seed gives the same figurine. The UI marks demo mode in the top bar and in a banner.

## Settings

The same explanations are in the app, next to each control.

| Setting | Default | What it does |
|---|---|---|
| Remove background | on | Cuts the background out of the photo so the model does not rebuild the wall behind the object. Turn it off only if your photo already has a transparent background (PNG). |
| Steps | 50 (10 to 100) | How many times the model refines the shape. Above about 50 it hardly changes anything while the time keeps growing. Below 30 the shape can get mushy. |
| Photo fidelity (guidance scale) | 5.0 (1 to 10) | How closely the model sticks to your photo. Lower is looser and smoother, higher is stricter but the surface can turn rough. Touch it when the shape clearly drifts from the photo. |
| Mesh resolution (octree resolution) | 256 (256, 384, 512) | How densely the model samples space when it builds the mesh. Higher gives finer detail, but takes longer and more VRAM. With little VRAM stay at 256. |
| Seed | -1 (random) | The starting number of the randomness. The same seed with the same settings gives the same model, so use it to repeat a good result and change one thing. |
| Max triangles | 200 000 (0 = off) | Caps the triangle count in the file. The raw mesh has around 650k, a heavy file that slicers load slowly. 0 turns the reduction off. |
| Largest dimension | 0 (off) | Scales the model so its longest side is this many millimetres. 0 keeps the size and you scale in the slicer. |

Presets: **Fast** (30 steps, 256), **Standard** (50, 256), **Detailed** (50, 384). Changing a value by hand switches the label to "Custom".

![Several photos: four slots around a top-down sketch](docs/screenshot-multi.png)

## Tips for photos

- One object in the frame, good even light, a plain background.
- In several-photo mode shoot exactly from the side (a clean profile, not a 3/4 angle) and from the same distance, so the scale matches.
- The side views help most. The back alone adds almost nothing.

## FAQ

**Why are the models so smooth?** Hunyuan3D produces a smooth surface from a volume (marching cubes), and this app asks for shape only. Fine texture, text and sharp small edges are not what it is good at. Print it, then sand or paint.

**How long does it take?** On an RTX 4070 about 90 to 120 seconds per model at 50 steps and resolution 256, and 20 to 30 seconds extra the first time while the model loads. Other cards differ. The demo engine takes about 15 seconds.

**How much VRAM?** At least 8 GB. If a job runs out of memory the app tells you to lower the mesh resolution to 256 or close other programs that use the GPU.

**Is my photo uploaded?** No. The server listens on 127.0.0.1 only and the models run on your machine. The page loads no external scripts or fonts.

**Can I print the result as is?** The mesh is closed and sits on the build plate, so it should slice. Check wall thickness and overhangs in your slicer like for any model.

## Licenses

The code in this repository is MIT licensed (see `LICENSE`). The bundled three.js and IBM Plex fonts keep their own licenses (`frontend/vendor/`).

The Hunyuan3D model weights are a separate matter. They come under the Tencent Hunyuan Community License, which does not apply in the European Union, the United Kingdom and South Korea:

> THIS LICENSE AGREEMENT DOES NOT APPLY IN THE EUROPEAN UNION, UNITED KINGDOM AND SOUTH KOREA AND IS EXPRESSLY LIMITED TO THE TERRITORY, AS DEFINED BELOW.

This repository does not distribute the weights. The installer downloads them from the official Hugging Face repositories, and you are responsible for using them in line with the license that applies to you. Read it before installing.

## Contributing

The repository is public and `main` is protected: changes come as pull requests from a fork. Visible changes need screenshots in the description (before and after for existing things), otherwise write `No UI change`. Title in Conventional Commits, tests green. Details in [CONTRIBUTING.md](CONTRIBUTING.md), rules for AI agents in [AGENTS.md](AGENTS.md).

## Development

```
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Layout:

```
backend/
  app.py            FastAPI routes, upload validation
  jobs.py           one-at-a-time queue, worker thread, events
  progress.py       overall percentage and smoothed ETA from stage weights
  mesh.py           decimation, scaling, orientation, STL/GLB/OBJ export
  engines/
    base.py         engine interface (read this first)
    mock.py         demo engine
    hunyuan.py      the real engine, to be implemented (see its docstring)
frontend/           plain HTML, CSS and ES modules, no build step
  vendor/           three.js and fonts, vendored for offline use
tests/              API contract, validation, SSE, units
```

### API

| Route | |
|---|---|
| `GET /api/health` | `{engine, ready, gpu, models, version, requested, fallback_reason, ...}` |
| `POST /api/jobs` | multipart: `front` (required), `back`, `left`, `right`, `settings` (JSON) returns `{job_id}`. Errors are `4xx` with `{detail: {code, message, field}}`. |
| `GET /api/jobs/{id}/events` | server-sent events: `{stage, progress, stage_progress, eta_s, message}`, ending in `done` (with `stats` and `files`) or `error` |
| `GET /api/jobs/{id}/files/{name}` | `model.stl`, `model.glb`, `model.obj` (add `?download=1` for an attachment) |
| `POST /api/jobs/{id}/cancel` | |

Stages: `queued`, `background`, `loading_model`, `diffusion`, `decoding`, `postprocess`, `done`, `error`.

### Writing the real engine

An engine only reports its stage and the progress inside that stage. The overall percentage, the stage weights and the ETA are computed in `backend/progress.py`, and decimation, scaling and export in `backend/mesh.py`. The checklist for `backend/engines/hunyuan.py` (models, hooks for diffusion and volume decoding, error handling) is in the docstring of that file.
