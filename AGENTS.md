# Working agreements / Ustalenia robocze

For humans and AI agents (Claude Code, Codex, ...) working in this repository. `CLAUDE.md` points here.
Dla ludzi i agentów AI pracujących w tym repozytorium.

## What this is

Photo2Print is a public, free hobby project: a local web app that turns photos into printable 3D models with Hunyuan3D on the user's own GPU. It stands alone: no personal branding, no personal photos or paths in the repo.

## Rules

1. **Pull requests only.** The repo is public and `main` is protected (PR, code owner approval, checks `test`, `title`, `screenshots`). Outside contributors use forks; the maintainer (@0nskal) merges and may push release commits directly.
2. **Show what changed.** A visible change in the UI or docs comes with screenshots in the PR description, before and after if it already existed. If nothing visible changes, the description says "No UI change". More in [CONTRIBUTING.md](CONTRIBUTING.md).
3. **Title in Conventional Commits,** English (`feat: ...`, `fix: ...`, `docs: ...`). Description in English and Polish, from `.github/pull_request_template.md`.
4. **Screenshots live on the orphan branch `pr-screenshots`,** one folder per PR, linked by raw URL. Never commit them to `main`.
5. **Before a PR:** `python -m pytest` passes and the app starts with `python -m photo2print --demo`. CI runs the same.
6. **Two languages:** UI text in Polish and English; `README.md` and `README.pl.md` change together.
7. **Offline:** the server binds to 127.0.0.1, no external scripts or fonts, photos stay on the machine. No new dependency or network host without a reason in the PR.
8. **No weights in the repo.** The installer downloads them from the official Hugging Face repositories; the license note in the README stays.
9. **Engines** report stage and in-stage progress only. Percentages, ETA and mesh post-processing stay in `backend/progress.py` and `backend/mesh.py`. The real engine in `backend/engines/hunyuan.py` follows the checklist in its docstring.

## Po polsku (skrót)

Repo publiczne; zmiany tylko przez PR z forka; widoczna zmiana = zrzuty ekranu w opisie (przed i po), niewidoczna = „No UI change”; tytuł w Conventional Commits po angielsku, opis po angielsku i polsku; zrzuty na gałęzi `pr-screenshots`; przed PR `python -m pytest`; teksty w dwóch językach; aplikacja działa offline (127.0.0.1, bez zewnętrznych zasobów); żadnych wag modeli ani danych osobistych w repo; wydania robi opiekun.
