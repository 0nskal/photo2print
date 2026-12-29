<div align="center">

# Unflat

**Turns a photo into a 3D model you can print.**

An app for Windows, macOS and Linux that lets Claude Opus 5.6 do the modelling. Drop in a photo, a sketch or a sentence, and get a watertight, coloured 3MF with sliders for the sizes. No graphics card needed.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-14171a?style=flat-square&logo=python&logoColor=white)
![Engine: Claude Opus 5.6](https://img.shields.io/badge/engine-Claude%20Opus%205.6-d8341a?style=flat-square)
[![MIT](https://img.shields.io/badge/license-MIT-14171a?style=flat-square)](LICENSE)

[**Download for Windows**](https://github.com/0nskal/unflat/releases/latest/download/Unflat-win-Setup.exe) &nbsp;·&nbsp; [**for Mac**](#install) &nbsp;·&nbsp; [Website](https://unflat.pages.dev/) &nbsp;·&nbsp; [**Install**](#install) &nbsp;·&nbsp; [**Connect Claude**](#connect-claude) &nbsp;·&nbsp; [What it can do](#what-it-can-do) &nbsp;·&nbsp; [Report an issue](https://github.com/0nskal/unflat/issues)

**English** · [Polski](README.pl.md)

<img src="docs/app-en.png" alt="A rubber duck made from a photo, with a pin on its head and a request to change that spot" width="880">

</div>

This project used to be called Photo2Print and was built around Hunyuan3D, which needs a strong NVIDIA card.

## How it works

1. Claude looks at the photo and writes a short modelling script (Python).
2. The app runs the script in a sandbox on your computer and gets a solid model.
3. It renders the model from the same angle as the photo and sends the picture back. Claude compares the two and corrects the script, up to two times in Standard and four in High quality.

Because the result is a script, the sizes stay adjustable after the model is done.

![Two photos and the models made from them](docs/examples.png)

Both models came out of a single run each, in Standard quality, in 90 and 143 seconds.

## What it can do

| | |
|---|---|
| **Start from** | up to 4 photos, a sketch, a description, or your own STL, 3MF or OBJ |
| **Change by talking** | click a spot on the model and write what should be different there |
| **Sizes** | sliders and exact values, rebuilt on your computer in a few seconds without asking Claude |
| **By hand** | cut or add a cylinder, box or sphere where you click |
| **Inspect** | measure between two points, look inside with a section, pull the parts apart |
| **Try it** | physics: drag, push and drop it, with working hinges; how far it tilts before it falls |
| **Strength** | put a load on a spot and see how much it holds in PLA, PETG or ABS, where it is weakest and how it bends |
| **Print** | 12 printers with their bed size, pieces laid out on the bed, print and assembly steps, list of screws and other parts |
| **Files** | 3MF with colours, STL, OBJ and the script itself |
| **History** | every version is kept, and you can go back and continue from any of them |

![Strength check: a headphone hook under 2 kg, coloured by how hard each spot works](docs/strength.png)

The hook above was made from one sentence in 37 seconds. The interface is in Polish and English.

## Install

**Windows.** Download [Unflat-win-Setup.exe](https://github.com/0nskal/unflat/releases/latest/download/Unflat-win-Setup.exe) and run it. It needs no administrator rights and no Python. The app has no paid signature, so Windows may warn you: click "More info", then "Run anyway".

**Mac.** You need macOS 14 or newer. Download the file for [Apple Silicon (M1 or newer)](https://github.com/0nskal/unflat/releases/latest/download/Unflat-mac-arm64-Setup.pkg) or for [Intel](https://github.com/0nskal/unflat/releases/latest/download/Unflat-mac-intel-Setup.pkg) and open it. Your Mac blocks the first try, because the app is not registered with Apple: go to System Settings, Privacy & Security, scroll down and click "Open Anyway". The app then goes to the Applications folder in your home folder.

Both apps update themselves. Unflat looks for a new version on GitHub every few hours, downloads it in the background and puts it in when you close the window. After an update a Mac may ask once more whether Unflat can read your API key.

**From the code**, on Windows, macOS or Linux. You need Python 3.10 or newer, and you update with `git pull`.

```
git clone https://github.com/0nskal/unflat
cd unflat
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python -m unflat --demo                # Windows: .venv\Scripts\python
```

Run this way, the demo opens in your browser at http://127.0.0.1:7870/ and replays one recorded run, always the same duck. Sliders, tools, physics, the strength check and downloads all work in it. Only changes by chat need Claude.

## Connect Claude

**With an API key.** Create one in the [Claude Console](https://platform.claude.com/), then click "Connect Claude" in the app and paste the key. It is kept in your system's password store (Credential Manager on Windows, Keychain on a Mac) and is only used for requests to Anthropic. You can also pass it as a variable:

```
export ANTHROPIC_API_KEY=...          # Windows PowerShell: $env:ANTHROPIC_API_KEY="..."
.venv/bin/python -m unflat
```

You pay for the tokens you use. The two models above took 27 and 40 thousand input tokens and 8 and 15 thousand output tokens.

**With Claude Code.** If you have the `claude` command installed and signed in on your own computer, `python -m unflat --engine claude-code` uses it, and the work counts towards your plan's limits. This is meant for your own use on your own machine. The app never picks this way by itself.

## Privacy

Your photos, descriptions and renders of the model go to Anthropic, because that is where Claude runs. For Opus 5.6 Anthropic keeps this data for 30 days. Everything else stays on your computer: models live in `~/.unflat`, the server listens on 127.0.0.1 only and the page loads nothing from the internet. The installed app also asks GitHub for new versions; no photos or descriptions are part of that.

## Good to know

- Claude guesses what the photo does not show. Add another angle or write what is on the other side.
- A photo has no scale. If the model must fit something, give the size of the longest side or the dimension that matters.
- Smooth, simple and technical shapes come out best. Do not expect a likeness of a face or fine fur.
- The strength check assumes solid infill and is only an estimate. A test beam came out about 20% below the textbook stress. Test anything that safety depends on for real.
- There is no STEP export, because the models are meshes.

## Settings

| Variable | Meaning |
|---|---|
| `UNFLAT_ENGINE` | `auto` (default: the API if there is a key, else the demo), `api`, `claude-code` or `demo` |
| `UNFLAT_PORT` | port, 7870 by default |
| `UNFLAT_DATA_DIR` | where models are kept, `~/.unflat` by default |
| `UNFLAT_HOSTS` | extra host names the page may be opened under, comma separated, for example behind a private proxy. The app has no login, so never put it on the open internet |
| `UNFLAT_MODEL` | another Claude model |

## Status

Checked: the demo and the whole interface on desktop and phone sizes in Chromium, real runs through Claude Code (from photos, from a description, and a change by chat), all file formats, the test suite on Linux. On Windows and on both kinds of Mac, every change goes through an automatic test that installs the app, builds the demo model and updates to a newer version.

Not checked yet: a real run with an API key (tests cover it with a stand-in server), and a long session on a home computer with Windows or macOS.

## Development

```
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -n auto
```

```
backend/
  app.py          HTTP API and checking of uploads
  projects.py     designs on disk, versions, the queue
  engines/        the conversation with Claude, prompts, the demo
  sandbox.py      starts the script in a separate process; runner.py is that process
  kit.py          modelling functions the scripts may use
  render.py       pictures for Claude
  stress.py       strength check
  mesh.py         GLB, 3MF, STL and OBJ
frontend/         plain HTML, CSS and ES modules, no build step
  vendor/         three.js, Rapier and the font, bundled
unflat/           starts the app; desktop.py is the app with its own window
packaging/        the installers and their test
site/             unflat.pages.dev, built with python site/build.py
```

Scripts run in a separate process without your environment variables. Only a list of allowed operations gets through, with limits on time and memory. On Windows and macOS the memory limit is missing.

Changes come as pull requests, see [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

## License

MIT, see [LICENSE](LICENSE). three.js (MIT), Rapier (Apache 2.0) and Schibsted Grotesk (OFL) keep their own licenses in `frontend/vendor/`. The example photos are CC0.

Unflat is an independent project and is not affiliated with Anthropic.
