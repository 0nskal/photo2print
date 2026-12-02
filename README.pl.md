<div align="center">

# Photo2Print

**Zdjęcie na wejściu, model 3D do druku na wyjściu. Liczone na Twojej karcie.**

Lokalna nakładka na Hunyuan3D od Tencenta. Wrzucasz jedno zdjęcie (albo do czterech), wybierasz jakość i dostajesz szczelną siatkę jako STL, GLB i OBJ z podglądem 3D na stole drukarki. Nic nie jest nigdzie wysyłane.

![Stan: silnik demo](https://img.shields.io/badge/stan-silnik%20demo-0B1016?style=flat-square)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-0B1016?style=flat-square&logo=python&logoColor=DCEFF8)
![NVIDIA 8 GB+](https://img.shields.io/badge/GPU-NVIDIA%208%20GB%2B-0B1016?style=flat-square&logo=nvidia&logoColor=DCEFF8)
[![MIT](https://img.shields.io/badge/licencja-MIT-0B1016?style=flat-square)](LICENSE)

[**Uruchom demo**](#uruchomienie) &nbsp;·&nbsp; [**Ustawienia**](#ustawienia) &nbsp;·&nbsp; [FAQ](#faq) &nbsp;·&nbsp; [Zgłoś błąd](https://github.com/0nskal/photo2print/issues)

[English](README.md) · **Polski**

<img src="docs/screenshot-result.png" alt="Gotowy model w podglądzie, ze statystykami i przyciskami pobierania" width="880">

</div>

## Stan

Aplikacja, API, kolejka zadań i interfejs są skończone i przetestowane z silnikiem demo, który nie potrzebuje GPU. Prawdziwy silnik Hunyuan3D (`backend/engines/hunyuan.py`) i instalatory jeszcze nie powstały. Do tego czasu aplikacja startuje w trybie demo i pisze o tym na górnym pasku.

## Co dostajesz

- **Jedno zdjęcie** (Hunyuan3D-2.1) albo **kilka zdjęć** (Hunyuan3D-2mv: przód wymagany, tył, lewy i prawy bok opcjonalne).
- Sam kształt, bez tekstury. Siatka jest szczelna, więc slicer przyjmie ją bez naprawiania.
- STL (Z do góry, model leży na stole), GLB i OBJ.
- Postęp na żywo: procent całości, bieżący etap i szacowany czas, plus anulowanie. Zadania ustawiają się w kolejce, jedno liczy się naraz.
- Podgląd 3D z obracaniem, widokami z przodu, z boku i z góry oraz przełącznikiem wypełnienie/siatka.
- Interfejs po polsku i angielsku (według języka przeglądarki).
- Działa offline. Serwer słucha tylko na 127.0.0.1.

![Generowanie: procenty, etapy i warstwy wznoszące się w podglądzie](docs/screenshot-progress.png)

## Wymagania

Tryb demo (bez AI, żeby wypróbować aplikację): Python 3.10 lub nowszy, dowolny system.

Prawdziwe generowanie (gdy powstanie silnik):

- Windows albo Linux
- karta NVIDIA z co najmniej 8 GB VRAM
- około 20 GB wolnego miejsca na modele
- Python 3.10

## Instalacja

Instalator jest w przygotowaniu. Poniżej plan, tych komend jeszcze nie ma:

```
git clone https://github.com/0nskal/photo2print
cd photo2print
.\install.ps1        # Windows
./install.sh         # Linux
```

Utworzy środowisko wirtualne, doinstaluje zależności i pobierze modele z oficjalnych repozytoriów Hugging Face.

Żeby uruchomić demo już teraz:

```
git clone https://github.com/0nskal/photo2print
cd photo2print
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
```

## Uruchomienie

```
python -m photo2print            # otwiera http://127.0.0.1:7870/
python -m photo2print --demo     # wymusza silnik demo
python -m photo2print --no-browser
```

Zmienne środowiskowe:

| Zmienna | Znaczenie |
|---|---|
| `P2P_ENGINE` | `hunyuan` (domyślnie, a gdy go brak, spada na demo i pokazuje komunikat w interfejsie) albo `mock` |
| `P2P_PORT` | port, domyślnie 7870 |
| `P2P_MOCK_SECONDS` | ile trwa zadanie demo przy 50 krokach, domyślnie 15 |
| `P2P_DATA_DIR` | gdzie leżą gotowe wyniki, domyślnie folder tymczasowy (zostaje ostatnie 20) |

### Tryb demo

Silnik demo ignoruje Twoje zdjęcie. Buduje małą figurkę robota z pola odległości (signed distance field), a etapy rozkłada w czasie jak prawdziwy silnik, więc możesz obejrzeć cały przepływ: wrzucenie zdjęcia, kolejkę, postęp, podgląd 3D, pobieranie, anulowanie i błędy. Seed zmienia pozę, a ten sam seed daje tę samą figurkę. Interfejs oznacza tryb demo na górnym pasku i w banerze.

## Ustawienia

Te same opisy są w aplikacji, przy każdej kontrolce.

| Ustawienie | Domyślnie | Co robi |
|---|---|---|
| Usuń tło | włączone | Wycina tło ze zdjęcia, żeby model nie odtwarzał ściany za przedmiotem. Wyłącz tylko wtedy, gdy zdjęcie ma już przezroczyste tło (PNG). |
| Liczba kroków | 50 (10 do 100) | Ile razy model poprawia kształt. Powyżej około 50 prawie nic to nie zmienia, a czas rośnie. Poniżej 30 kształt bywa mętny. |
| Wierność zdjęciu (guidance scale) | 5,0 (1 do 10) | Jak mocno model trzyma się zdjęcia. Niżej jest swobodniej i gładziej, wyżej ściślej, ale powierzchnia może wyjść szorstka. Rusz to, gdy kształt wyraźnie odbiega od zdjęcia. |
| Rozdzielczość siatki (octree resolution) | 256 (256, 384, 512) | Jak gęsto model próbkuje przestrzeń przy budowie siatki. Wyżej to drobniejsze detale, ale dłużej i więcej VRAM. Przy małym VRAM zostań na 256. |
| Seed | -1 (losowy) | Liczba startowa losowania. Ten sam seed z tymi samymi ustawieniami daje ten sam model, więc użyj go, gdy chcesz powtórzyć udany wynik i zmienić jedną rzecz. |
| Maks. trójkątów | 200 000 (0 = bez redukcji) | Ogranicza liczbę trójkątów w pliku. Surowa siatka ma około 650 tys., co daje ciężki plik, który slicer wczytuje wolno. 0 wyłącza redukcję. |
| Największy wymiar | 0 (bez skalowania) | Skaluje model tak, żeby jego najdłuższy bok miał tyle milimetrów. 0 zostawia rozmiar bez zmian i skalujesz w slicerze. |

Presety: **Szybko** (30 kroków, 256), **Standard** (50, 256), **Dokładnie** (50, 384). Ręczna zmiana wartości przełącza etykietę na „Własne”.

![Kilka zdjęć: cztery sloty wokół schematu z góry](docs/screenshot-multi.png)

## Wskazówki do zdjęć

- Jeden przedmiot w kadrze, dobre równe światło, jednolite tło.
- W trybie kilku zdjęć rób kadry dokładnie z boku (czysty profil, nie pod kątem 3/4) i z tej samej odległości, żeby skala się zgadzała.
- Najwięcej daje widok z boku. Sam tył prawie nic nie dodaje.

## FAQ

**Czemu modele są takie gładkie?** Hunyuan3D buduje gładką powierzchnię z objętości (marching cubes), a ta aplikacja prosi tylko o kształt. Drobna faktura, napisy i ostre małe krawędzie to nie jest jego mocna strona. Wydrukuj, a potem przeszlifuj albo pomaluj.

**Ile to trwa?** Na RTX 4070 około 90 do 120 sekund na model przy 50 krokach i rozdzielczości 256, plus 20 do 30 sekund za pierwszym razem, gdy ładuje się model. Inne karty będą się różnić. Silnik demo liczy około 15 sekund.

**Ile VRAM?** Co najmniej 8 GB. Gdy zadaniu zabraknie pamięci, aplikacja podpowie, żeby zmniejszyć rozdzielczość siatki do 256 albo zamknąć inne programy używające GPU.

**Czy moje zdjęcie gdzieś trafia?** Nie. Serwer słucha tylko na 127.0.0.1, a modele liczą się na Twoim komputerze. Strona nie ładuje zewnętrznych skryptów ani fontów.

**Czy wynik da się wydrukować bez poprawek?** Siatka jest zamknięta i leży na stole, więc powinna się pociąć. Grubość ścianek i nawisy sprawdź w slicerze, jak przy każdym modelu.

## Licencje

Kod w tym repozytorium jest na licencji MIT (plik `LICENSE`). Dołączony three.js i fonty IBM Plex mają własne licencje (`frontend/vendor/`).

Wagi modelu Hunyuan3D to osobna sprawa. Są na licencji Tencent Hunyuan Community License, która nie obowiązuje w Unii Europejskiej, Wielkiej Brytanii i Korei Południowej:

> THIS LICENSE AGREEMENT DOES NOT APPLY IN THE EUROPEAN UNION, UNITED KINGDOM AND SOUTH KOREA AND IS EXPRESSLY LIMITED TO THE TERRITORY, AS DEFINED BELOW.

To repozytorium nie rozprowadza wag. Instalator pobiera je z oficjalnych repozytoriów Hugging Face, a za zgodność użycia z licencją, która Cię dotyczy, odpowiadasz Ty. Przeczytaj ją przed instalacją.

## Współtworzenie

Repozytorium jest publiczne, a `main` chroniony: zmiany przychodzą jako pull requesty z forka. Widoczna zmiana wymaga zrzutów ekranu w opisie (przed i po dla rzeczy, które już były), inaczej napisz `No UI change`. Tytuł w formacie Conventional Commits, testy na zielono. Szczegóły w [CONTRIBUTING.md](CONTRIBUTING.md), zasady dla agentów AI w [AGENTS.md](AGENTS.md).

## Rozwój

```
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Układ katalogów, opis API i lista rzeczy do zrobienia przy prawdziwym silniku są w [README.md](README.md#development).
