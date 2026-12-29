<div align="center">

# Unflat

**Ze zdjęcia robi model 3D, który możesz wydrukować.**

Aplikacja na Windows, macOS i Linuksa, w której modeluje Claude Opus 5.6. Wrzucasz zdjęcie, szkic albo zdanie i dostajesz szczelny, kolorowy plik 3MF z suwakami do wymiarów. Karta graficzna nie jest potrzebna.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-14171a?style=flat-square&logo=python&logoColor=white)
![Silnik: Claude Opus 5.6](https://img.shields.io/badge/silnik-Claude%20Opus%205.6-d8341a?style=flat-square)
[![MIT](https://img.shields.io/badge/licencja-MIT-14171a?style=flat-square)](LICENSE)

[**Pobierz na Windows**](https://github.com/0nskal/unflat/releases/latest/download/Unflat-win-Setup.exe) &nbsp;·&nbsp; [**na Maca**](#instalacja) &nbsp;·&nbsp; [Strona](https://unflat.pages.dev/pl/) &nbsp;·&nbsp; [**Instalacja**](#instalacja) &nbsp;·&nbsp; [**Podłącz Claude**](#podłącz-claude) &nbsp;·&nbsp; [Co potrafi](#co-potrafi) &nbsp;·&nbsp; [Zgłoś błąd](https://github.com/0nskal/unflat/issues)

[English](README.md) · **Polski**

<img src="docs/app-pl.png" alt="Gumowa kaczka zrobiona ze zdjęcia, z pinezką na głowie i prośbą o zmianę w tym miejscu" width="880">

</div>

Wcześniej projekt nazywał się Photo2Print i opierał się na Hunyuan3D, które wymaga mocnej karty NVIDIA.

## Jak to działa

1. Claude ogląda zdjęcie i pisze krótki skrypt modelujący (Python).
2. Aplikacja uruchamia skrypt w piaskownicy na Twoim komputerze i dostaje gotową bryłę.
3. Rysuje model z tego samego kąta co zdjęcie i odsyła obrazek. Claude porównuje oba i poprawia skrypt, do dwóch razy w jakości Zwykłej i do czterech w Wysokiej.

Wynikiem jest skrypt, więc wymiary da się zmieniać także po skończeniu modelu.

![Dwa zdjęcia i modele, które z nich powstały](docs/examples.png)

Każdy z tych modeli wyszedł z jednego przebiegu w jakości Zwykłej, w 90 i 143 sekundy.

## Co potrafi

| | |
|---|---|
| **Początek** | do 4 zdjęć, szkic, sam opis albo własny plik STL, 3MF lub OBJ |
| **Zmiany w rozmowie** | klikasz miejsce na modelu i piszesz, co ma się tam zmienić |
| **Wymiary** | suwaki i dokładne wartości, model przelicza się na Twoim komputerze w kilka sekund, bez pytania Claude |
| **Ręcznie** | wycięcie lub dodanie walca, kostki albo kuli tam, gdzie klikniesz |
| **Oglądanie** | pomiar między dwoma punktami, przekrój, rozsunięcie części |
| **Próba** | fizyka: ciągnij, pchnij i upuść model, zawiasy działają; kąt, przy którym się przewróci |
| **Wytrzymałość** | obciążasz wybrane miejsce i widzisz, ile model utrzyma z PLA, PETG lub ABS, gdzie jest najsłabszy i jak się ugnie |
| **Druk** | 12 drukarek z wymiarami stołu, elementy ułożone na stole, kroki druku i montażu, lista śrub i innych rzeczy |
| **Pliki** | 3MF z kolorami, STL, OBJ i sam skrypt |
| **Historia** | każda wersja zostaje, do dowolnej możesz wrócić i pracować dalej od niej |

![Wytrzymałość: wieszak na słuchawki pod obciążeniem 2 kg, kolory pokazują, jak mocno pracuje każde miejsce](docs/strength.png)

Ten wieszak powstał z jednego zdania w 37 sekund. Interfejs jest po polsku i angielsku.

## Instalacja

**Windows.** Pobierz [Unflat-win-Setup.exe](https://github.com/0nskal/unflat/releases/latest/download/Unflat-win-Setup.exe) i uruchom. Nie potrzebujesz uprawnień administratora ani Pythona. Aplikacja nie ma płatnego podpisu, więc Windows może ostrzec: kliknij „Więcej informacji”, a potem „Uruchom mimo to”.

**Mac.** Potrzebujesz macOS 14 lub nowszego. Pobierz plik na [Apple Silicon (M1 i nowsze)](https://github.com/0nskal/unflat/releases/latest/download/Unflat-mac-arm64-Setup.pkg) albo na [Intela](https://github.com/0nskal/unflat/releases/latest/download/Unflat-mac-intel-Setup.pkg) i otwórz go. Mac zablokuje pierwszą próbę, bo aplikacja nie jest zgłoszona w Apple: wejdź w Ustawienia systemowe, Prywatność i ochrona, przewiń w dół i kliknij „Otwórz mimo to”. Aplikacja trafi do folderu Aplikacje w Twoim katalogu domowym.

Obie aplikacje aktualizują się same. Unflat co kilka godzin sprawdza na GitHubie, czy jest nowa wersja, pobiera ją w tle i podmienia, gdy zamkniesz okno. Po aktualizacji Mac może jeszcze raz zapytać, czy Unflat może odczytać klucz API.

**Z kodu**, na Windows, macOS albo Linuksie. Potrzebujesz Pythona 3.10 lub nowszego, a aktualizujesz przez `git pull`.

```
git clone https://github.com/0nskal/unflat
cd unflat
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python -m unflat --demo                # Windows: .venv\Scripts\python
```

Tak uruchomione demo otwiera się w przeglądarce pod http://127.0.0.1:7870/ i odtwarza jeden nagrany przebieg, zawsze tę samą kaczkę. Suwaki, narzędzia, fizyka, wytrzymałość i pobieranie działają w nim normalnie. Tylko zmiany w rozmowie wymagają Claude.

## Podłącz Claude

**Kluczem API.** Utwórz go w [Claude Console](https://platform.claude.com/), a potem kliknij w aplikacji „Podłącz Claude” i wklej klucz. Leży w systemowym magazynie haseł (na Windows to Menedżer poświadczeń, na Macu Pęk kluczy) i służy tylko do zapytań wysyłanych do Anthropic. Możesz go też podać jako zmienną:

```
export ANTHROPIC_API_KEY=...          # Windows PowerShell: $env:ANTHROPIC_API_KEY="..."
.venv/bin/python -m unflat
```

Płacisz za zużyte tokeny. Dwa modele powyżej zużyły 27 i 40 tysięcy tokenów wejściowych oraz 8 i 15 tysięcy wyjściowych.

**Przez Claude Code.** Jeśli masz na swoim komputerze zainstalowane i zalogowane polecenie `claude`, `python -m unflat --engine claude-code` skorzysta z niego, a praca liczy się do limitów Twojego planu. To sposób na własny użytek, na własnym komputerze. Aplikacja nigdy nie wybiera go sama.

## Prywatność

Zdjęcia, opisy i podglądy modelu trafiają do Anthropic, bo tam działa Claude. Przy Opusie 5.6 Anthropic trzyma te dane przez 30 dni. Reszta zostaje na Twoim komputerze: modele leżą w `~/.unflat`, serwer słucha tylko na 127.0.0.1, a strona niczego nie ładuje z internetu. Zainstalowana aplikacja pyta jeszcze GitHuba o nowe wersje, bez zdjęć i opisów.

## Warto wiedzieć

- Claude zgaduje to, czego nie widać na zdjęciu. Dodaj inne ujęcie albo napisz, co jest z drugiej strony.
- Zdjęcie nie ma skali. Jeśli model ma do czegoś pasować, podaj najdłuższy bok albo wymiar, który się liczy.
- Najlepiej wychodzą kształty gładkie, proste i techniczne. Nie licz na podobieństwo twarzy ani na futro.
- Wytrzymałość to tylko szacunek dla pełnego wypełnienia. Belka testowa wyszła około 20% poniżej naprężenia z podręcznika. Rzeczy, od których zależy bezpieczeństwo, sprawdź naprawdę.
- Nie ma eksportu STEP, bo modele są siatkami.

## Ustawienia

| Zmienna | Znaczenie |
|---|---|
| `UNFLAT_ENGINE` | `auto` (domyślnie: API, jeśli jest klucz, inaczej demo), `api`, `claude-code` albo `demo` |
| `UNFLAT_PORT` | port, domyślnie 7870 |
| `UNFLAT_DATA_DIR` | gdzie leżą modele, domyślnie `~/.unflat` |
| `UNFLAT_HOSTS` | dodatkowe nazwy hosta, pod którymi wolno otworzyć stronę, po przecinku, np. za prywatnym proxy. Aplikacja nie ma logowania, więc nie wystawiaj jej do internetu |
| `UNFLAT_MODEL` | inny model Claude |

## Stan

Sprawdzone: demo i cały interfejs w Chromium w rozmiarze komputera i telefonu, prawdziwe przebiegi przez Claude Code (ze zdjęć, z samego opisu i zmiana w rozmowie), wszystkie formaty plików, testy na Linuksie. Na Windows i na obu rodzajach Maców każda zmiana przechodzi automatyczny test, który instaluje aplikację, robi model z demo i aktualizuje ją do nowszej wersji.

Jeszcze niesprawdzone: prawdziwy przebieg z kluczem API (testy używają zastępczego serwera), dłuższa praca na domowym komputerze z Windows lub macOS.

## Rozwój

```
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -n auto
```

```
backend/
  app.py          API HTTP i sprawdzanie plików
  projects.py     projekty na dysku, wersje, kolejka
  engines/        rozmowa z Claude, prompty, demo
  sandbox.py      uruchamia skrypt w osobnym procesie; tym procesem jest runner.py
  kit.py          funkcje modelowania dostępne w skryptach
  render.py       obrazki dla Claude
  stress.py       wytrzymałość
  mesh.py         GLB, 3MF, STL i OBJ
frontend/         zwykły HTML, CSS i moduły ES, bez budowania
  vendor/         dołączone three.js, Rapier i font
unflat/           uruchamia aplikację; desktop.py to aplikacja z własnym oknem
packaging/        instalatory i ich test
site/             unflat.pages.dev, buduje ją python site/build.py
```

Skrypty działają w osobnym procesie, bez Twoich zmiennych środowiskowych. Przechodzą tylko dozwolone operacje, z limitem czasu i pamięci. Na Windows i macOS brakuje limitu pamięci.

Zmiany idą przez pull requesty, zasady są w [CONTRIBUTING.md](CONTRIBUTING.md) i [AGENTS.md](AGENTS.md).

## Licencja

MIT, patrz [LICENSE](LICENSE). three.js (MIT), Rapier (Apache 2.0) i Schibsted Grotesk (OFL) mają własne licencje w `frontend/vendor/`. Zdjęcia w przykładach są na CC0.

Unflat to niezależny projekt, niezwiązany z Anthropic.
