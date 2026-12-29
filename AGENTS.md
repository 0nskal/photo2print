# Working agreements / Ustalenia robocze

For humans and AI agents (Claude Code, Codex, ...) working in this repository. `CLAUDE.md` points here.
Dla ludzi i agentów AI pracujących w tym repozytorium.

## What this is

Unflat (earlier Photo2Print) is a public, free hobby project: a local app (its own window on Windows and Mac, the browser elsewhere) that turns photos into printable 3D models. Claude Opus 5.6 writes a modelling script, the app builds it in a sandbox. It stands alone: no personal branding, no personal photos or paths in the repo.

## Rules

1. **Pull requests only.** The repo is public and `main` is protected (PR, code owner approval, checks `test`, `title`, `screenshots`). Outside contributors use forks; the maintainer (@0nskal) merges and may push release commits directly.
2. **Show what changed.** A visible change in the UI or docs comes with screenshots in the PR description, before and after if it already existed. If nothing visible changes, the description says "No UI change". More in [CONTRIBUTING.md](CONTRIBUTING.md).
3. **Title in Conventional Commits,** English (`feat: ...`, `fix: ...`, `docs: ...`). Description in English and Polish, from `.github/pull_request_template.md`.
4. **Screenshots live on the orphan branch `pr-screenshots`,** one folder per PR, linked by raw URL. Never commit them to `main`.
5. **Before a PR:** `python -m pytest` passes and the app starts with `python -m unflat --demo`. CI runs the same.
6. **Two languages:** UI text in Polish and English; `README.md` and `README.pl.md` change together.
7. **One way out:** photos and descriptions go to Claude and nowhere else, and the UI and README say so. The installed app also asks GitHub Releases for updates. The server binds to 127.0.0.1, no external scripts or fonts. No new dependency or network host without a reason in the PR.
8. **Generated scripts are untrusted.** They only run through `backend/sandbox.py`. A new function for them goes into `backend/kit.py` and the prompt; anything that widens the allowlist in `backend/runner.py` needs a test that tries to escape. API keys never reach that process and never get logged.
9. **Engines** implement `backend/engines/base.py`. Versions, the queue and cancelling live in `backend/projects.py`, files in `backend/mesh.py`. The Claude Code engine is only used when someone asks for it by name.
10. **A release** is a new `__version__` in `backend/__init__.py` on `main`. The `Apps` workflow builds, installs, tests and publishes it, and installed copies update themselves. The website is `site/`: build with `python site/build.py`, the output in `dist/site` goes to Cloudflare Pages (project `unflat`).

## Po polsku (skrót)

Repo publiczne; zmiany tylko przez PR z forka; widoczna zmiana = zrzuty ekranu w opisie (przed i po), niewidoczna = „No UI change”; tytuł w Conventional Commits po angielsku, opis po angielsku i polsku; zrzuty na gałęzi `pr-screenshots`; przed PR `python -m pytest`; teksty w dwóch językach; zdjęcia idą tylko do Claude, poza tym żadnych zewnętrznych zasobów (127.0.0.1); wygenerowane skrypty uruchamia tylko piaskownica; żadnych danych osobistych w repo; wydania robi opiekun: nowa `__version__` na `main` sama buduje i publikuje instalatory.
