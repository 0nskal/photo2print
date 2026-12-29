"""python site/build.py [out]  ->  the finished website, ready to upload.

Fills template.html with texts.json (Polish, English) and copies three.js and
the font from the app, so the repo holds them once.
"""

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE.parent / "frontend" / "vendor"
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else HERE.parent / "dist" / "site")
WINDOWS = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M2 3.600 9 2.600v6.900H2zM10 2.450 18 1.300v8.200h-8zM2 10.500h7v6.900l-7-1zM10 10.500h8v8.200l-8-1.150z"/></svg>'
LATEST = "https://github.com/0nskal/unflat/releases/latest/download/"
FILES = {"win": LATEST + "Unflat-win-Setup.exe", "mac_arm": LATEST + "Unflat-mac-arm64-Setup.pkg", "mac_intel": LATEST + "Unflat-mac-intel-Setup.pkg"}


def page(lang: str, texts: dict, version: str) -> str:
    pl = lang == "pl"
    t = {k: v[0 if pl else 1] for k, v in texts.items()}
    t = {k: re.sub(r"(?<=[\s>(])([aiouwzAIOUWZ]) ", "\\1\u00a0", v) for k, v in t.items()}  # no single letters at line ends
    root = "../" if pl else "./"  # an import map takes no bare paths
    # the page offers Windows, main.js turns that into what the visitor has
    button = f'<a class="get" href="{FILES["win"]}" data-get data-send="{t["send_short"]}" data-copied="{t["copied"]}">{WINDOWS}<span>{t["download_short"]}</span></a>'
    big = f'<a class="get get--big" href="{FILES["win"]}" data-get data-mac="{t["download_mac"]}" data-send="{t["send"]}" data-copied="{t["copied"]}">{WINDOWS}<span>{t["download"]}</span></a>'
    meta = f'<p class="get-meta" data-meta="{t["meta"]}" data-win="{t["after_win"]}" data-mac="{t["after_mac"]}" aria-live="polite">{t["free"]}</p>'
    links = " ".join(f'<a href="{url}" data-os="{os}">{"Windows" if os == "win" else t[os]}</a>' for os, url in FILES.items())
    big = f'<div class="get-box">{big}{meta}<p class="get-other"><span>{t["other"]}</span> {links}</p></div>'
    # a Polish browser gets the Polish page, unless the visitor has picked a language
    redirect = "" if pl else "<script>try { const l = localStorage.lang; if (l ? l === 'pl' : /^pl/i.test(navigator.language)) location.replace('pl/' + location.hash) } catch {}</script>"
    fill = {
        **t, "lang": lang, "root": root, "path": "pl/" if pl else "", "v": version, "get": button, "get_big": big, "redirect": redirect,
        "to_pl": "./" if pl else "pl/", "to_en": "../" if pl else "./", "cur_pl": 'aria-current="page"' if pl else "", "cur_en": "" if pl else 'aria-current="page"',
    }  # fmt: skip
    html = (HERE / "template.html").read_text("utf-8")
    for key, value in fill.items():
        html = html.replace("{{" + key + "}}", value)
    assert "{{" not in html, html[html.index("{{") :][:60]
    return html


def main() -> None:
    texts = json.loads((HERE / "texts.json").read_text("utf-8"))
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "pl").mkdir(parents=True)
    for name in ("style.css", "main.js", "favicon.svg", "_headers"):
        shutil.copy(HERE / name, OUT)
    for name in ("img", "models"):
        shutil.copytree(HERE / name, OUT / name)
    shutil.copytree(VENDOR / "fonts", OUT / "fonts")
    shutil.copytree(VENDOR / "three", OUT / "vendor" / "three")
    shutil.copy(HERE / "meshopt_decoder.module.js", OUT / "vendor" / "three")
    version = hashlib.sha256((HERE / "main.js").read_bytes() + (HERE / "style.css").read_bytes()).hexdigest()[:8]
    (OUT / "index.html").write_text(page("en", texts, version), "utf-8")
    (OUT / "pl" / "index.html").write_text(page("pl", texts, version), "utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
