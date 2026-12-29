# Contributing

Unflat is a small hobby project. Fixes, better prompts and modelling functions, better texts and tests on Windows and macOS are all welcome. For anything bigger than a fix, open an issue first so we agree on the approach before you write code.

## Setup

```bash
git clone https://github.com/<you>/photo2print.git
cd photo2print
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt     # Windows: .venv\Scripts\pip
.venv/bin/python -m pytest
python -m unflat --demo                       # runs without Claude
```

The frontend is plain HTML, CSS and ES modules, so there is no build step.

## Pull requests

You cannot push to this repo. Every change comes as a pull request from your fork, and only the maintainer (@0nskal) approves and merges it. `main` is protected: a PR, an approval from the code owner and green checks `test`, `title` and `screenshots`.

1. Fork, then branch: `feat/<name>`, `fix/<name>` or `docs/<name>`.
2. Keep the PR to one thing. Add or update tests in `tests/` when you change logic.
3. Run `python -m pytest` and try the change in the demo.
4. Open the PR against `main` and fill in the template.

The first PR from a new contributor waits for the maintainer to approve the workflow run. That is a GitHub rule for forks and not a sign of a problem.

### Title

[Conventional Commits](https://www.conventionalcommits.org) in English: `feat: add a retry button`, `fix: keep the photo after a failed run`, `docs: ...`. A check enforces it.

### Screenshots

A change you can see in the app or in the docs needs a screenshot or a short video in the PR description. If you change something that already exists, show before and after. If you touched texts, check both languages. A change nobody can see gets the line `No UI change`; a check looks for an image or that line.

Put the images on the orphan branch `pr-screenshots` (one folder per PR, for example `pr-12/before.png`) and link them by raw URL. Do not commit them to `main`.

## Rules for content

- **Two languages.** UI text exists in Polish and English. README stays in `README.md` and `README.pl.md`.
- **One way out.** Photos and descriptions go to Claude and nowhere else. The server listens on 127.0.0.1 and the page loads no external scripts or fonts. A new network call or dependency needs a reason in the PR.
- **Generated scripts are untrusted.** They only run through `backend/sandbox.py`. If you allow them something new, add a test that tries to abuse it.
- **No personal data** in code, issues or screenshots: no real photos of people, no paths with your username.
- **Engines** implement `backend/engines/base.py`. Versions and the queue live in `backend/projects.py`, files in `backend/mesh.py`.

By contributing you agree that your change is licensed under the [MIT license](LICENSE).

---

# Współtworzenie

Unflat to mały projekt hobbystyczny. Poprawki, lepsze prompty i funkcje modelowania, lepsze teksty oraz testy na Windows i macOS są mile widziane. Przy czymś większym niż poprawka najpierw otwórz issue, żebyśmy ustalili podejście przed pisaniem kodu.

## Przygotowanie

```bash
git clone https://github.com/<ty>/photo2print.git
cd photo2print
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt     # Windows: .venv\Scripts\pip
.venv/bin/python -m pytest
python -m unflat --demo                       # działa bez Claude
```

Frontend to zwykły HTML, CSS i moduły ES, więc nie ma kroku budowania.

## Pull requesty

Nie możesz pushować do tego repo. Każda zmiana idzie jako pull request z Twojego forka, a zatwierdza i scala ją tylko opiekun (@0nskal). `main` jest chroniony: PR, akceptacja code ownera i zielone checki `test`, `title` oraz `screenshots`.

1. Zrób fork i gałąź: `feat/<nazwa>`, `fix/<nazwa>` albo `docs/<nazwa>`.
2. Jeden PR = jedna sprawa. Przy zmianie logiki dodaj lub zaktualizuj testy w `tests/`.
3. Uruchom `python -m pytest` i sprawdź zmianę w trybie demo.
4. Otwórz PR do `main` i wypełnij szablon.

Pierwszy PR nowej osoby czeka, aż opiekun zatwierdzi uruchomienie workflow. To zasada GitHuba dla forków, nie znak, że coś jest nie tak.

### Tytuł

[Conventional Commits](https://www.conventionalcommits.org) po angielsku: `feat: add a retry button`, `fix: keep the photo after a failed run`, `docs: ...`. Pilnuje tego automatyczny check.

### Zrzuty ekranu

Zmiana widoczna w aplikacji albo w dokumentacji wymaga zrzutu ekranu lub krótkiego wideo w opisie PR. Jeśli zmieniasz coś, co już istnieje, pokaż przed i po. Przy zmianie tekstów sprawdź oba języki. Zmiana, której nikt nie zobaczy, dostaje linijkę `No UI change`; check szuka obrazka albo tej linijki.

Obrazy wrzucaj na osieroconą gałąź `pr-screenshots` (folder na PR, np. `pr-12/before.png`) i linkuj surowym URL-em. Nie commituj ich do `main`.

## Zasady treści

- **Dwa języki.** Teksty interfejsu są po polsku i angielsku. README zostaje w `README.md` i `README.pl.md`.
- **Jedna droga na zewnątrz.** Zdjęcia i opisy idą tylko do Claude. Serwer słucha na 127.0.0.1, a strona nie ładuje zewnętrznych skryptów ani fontów. Nowe połączenie sieciowe lub zależność wymaga uzasadnienia w PR.
- **Wygenerowane skrypty są niezaufane.** Uruchamia je tylko `backend/sandbox.py`. Jeśli pozwalasz im na coś nowego, dodaj test, który próbuje to nadużyć.
- **Żadnych danych osobistych** w kodzie, zgłoszeniach i zrzutach: bez prawdziwych zdjęć ludzi, bez ścieżek z Twoją nazwą użytkownika.
- **Silniki** implementują `backend/engines/base.py`. Wersje i kolejka są w `backend/projects.py`, pliki w `backend/mesh.py`.

Wnosząc zmianę, zgadzasz się na [licencję MIT](LICENSE).
