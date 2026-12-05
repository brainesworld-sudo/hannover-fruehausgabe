#!/usr/bin/env python3
"""Baut das Radar-Reel (1080x1920, MP4 mit Radar-Sound) und ein Titelbild zum Tipp des Tages.

Aufruf:  python3 werkzeuge/radar_reel.py post.json reel_JJJJ-MM-TT.mp4
         (legt zusätzlich zwei Titelbilder daneben: reel_JJJJ-MM-TT_titel_tipp.png
          und reel_JJJJ-MM-TT_titel_meter.png – im Profilraster abwechselnd verwenden –
          sowie die TikTok-Variante reel_JJJJ-MM-TT_tiktok.mp4: gleiches Reel, aber im Abspann
          „Kalender im Web“ + Web-Adresse statt „Link in Bio“, weil der TikTok-Bio-Link erst
          ab 1.000 Followern klickbar ist; Tipp-Karte (80 px) und Hörtipp-Folie (45 px) sitzen höher,
          weil TikTok die Bildunterschrift tiefer ins Bild legt. Mit --ohne-tiktok wird sie nicht gebaut.)

Nutzt dieselbe post.json wie insta_post.py, plus den Block "reel":
{
  "band": "MURPHY'S LAW",
  "support": "+ Clobber",                             (optional)
  "hook": "NYHC-Urgestein seit 1982 – Partystimmung garantiert.",
  "hoertipp": "Back with a Bong!",                    (optional)
  "reel": {
    "datum": "2026-11-19",          Pflicht, JJJJ-MM-TT (ein Termin, der wichtigste)
    "club": "Gulfhaus",             Pflicht
    "ort": "Vechta",                Pflicht; Stadt aus der eingebauten Liste
    "lat": 52.73, "lon": 8.29,      nur nötig, wenn der Ort nicht erkannt wird
    "hinweis": "Eintritt frei"      optional
  }
}
Vorlage ist werkzeuge/radar_reel.html (identisch mit dem Radar-Reel-Tool auf claude.ai).
Benötigt: python3-playwright mit Chromium, ffmpeg, npm (für die Schriften über @fontsource).
"""
import base64, json, os, shutil, subprocess, sys, tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
FPS = 30
SCHRIFTEN = [  # (Familie, Stil, Gewicht, Paket, Datei)
    ("Oswald", "normal", 400, "oswald", "oswald-latin-400-normal.woff2"),
    ("Oswald", "normal", 500, "oswald", "oswald-latin-500-normal.woff2"),
    ("Oswald", "normal", 700, "oswald", "oswald-latin-700-normal.woff2"),
    ("Barlow", "normal", 400, "barlow", "barlow-latin-400-normal.woff2"),
    ("Barlow", "italic", 400, "barlow", "barlow-latin-400-italic.woff2"),
]


def schriften_css():
    tmp = tempfile.mkdtemp()
    subprocess.run(["npm", "i", "--silent", "--prefix", tmp, "@fontsource/oswald", "@fontsource/barlow"], check=True)
    css = []
    for fam, stil, gew, pkg, datei in SCHRIFTEN:
        pfad = os.path.join(tmp, "node_modules", "@fontsource", pkg, "files", datei)
        b64 = base64.b64encode(open(pfad, "rb").read()).decode()
        css.append(f"@font-face{{font-family:'{fam}';font-style:{stil};font-weight:{gew};"
                   f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    shutil.rmtree(tmp, ignore_errors=True)
    return "<style>" + "".join(css) + "</style>"


def daten(d):
    r = d.get("reel") or {}
    for k in ("datum", "club", "ort"):
        if not r.get(k):
            sys.exit(f"post.json: reel.{k} fehlt")
    return {
        "band": d["band"], "support": d.get("support", ""), "date": r["datum"], "club": r["club"],
        "city": r["ort"], "lat": r.get("lat", ""), "lon": r.get("lon", ""),
        "line": d.get("hook", ""), "hoer": d.get("hoertipp", ""), "note": r.get("hinweis", ""), "cities": True,
    }


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    mit_tiktok = "--ohne-tiktok" not in sys.argv
    if len(args) < 2:
        sys.exit(__doc__)
    d = json.load(open(args[0], encoding="utf-8"))
    ziel = os.path.abspath(args[1])
    basis = os.path.splitext(ziel)[0]
    html = open(os.path.join(HIER, "radar_reel.html"), encoding="utf-8").read()
    html = html.replace("</head>", schriften_css() + "</head>", 1)
    arbeit = tempfile.mkdtemp()
    seite = os.path.join(arbeit, "reel.html")
    open(seite, "w", encoding="utf-8").write(html)
    bilder = os.path.join(arbeit, "f")
    os.makedirs(bilder)

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1200, "height": 900})
        fehler = []
        pg.on("pageerror", lambda e: fehler.append(str(e)))
        pg.goto("file://" + seite)
        pg.wait_for_function("window.__radar && document.fonts.status==='loaded'", timeout=20000)
        pg.evaluate("Promise.all(['700 100px Oswald','500 40px Oswald','400 40px Oswald','400 40px Barlow','italic 400 40px Barlow'].map(f=>document.fonts.load(f)))")
        geo = pg.evaluate("o=>window.__radar.set(o)", daten(d))
        if not geo:
            sys.exit("Ort nicht erkannt: reel.lat und reel.lon in post.json eintragen.")
        n = int(round(pg.evaluate("window.__radar.D") * FPS))
        for i in range(n + 1):
            url = pg.evaluate(f"(window.__radar.draw({i / FPS:.4f}), document.getElementById('cv').toDataURL('image/png'))")
            open(os.path.join(bilder, f"{i:04d}.png"), "wb").write(base64.b64decode(url.split(",", 1)[1]))
        titel = []
        for art, t in pg.evaluate("window.__radar.TITEL").items():
            url = pg.evaluate(f"(window.__radar.draw({t:.4f}), document.getElementById('cv').toDataURL('image/png'))")
            titel.append(f"{basis}_titel_{art}.png")
            open(titel[-1], "wb").write(base64.b64decode(url.split(",", 1)[1]))
        bilder_tt = None
        if mit_tiktok:
            # TikTok-Variante: ab der Tipp-Karte anders (Karte/Hörtipp-Folie höher, Abspann mit Web-Adresse),
            # die Bilder davor werden übernommen
            bilder_tt = os.path.join(arbeit, "tt")
            os.makedirs(bilder_tt)
            ab = int(pg.evaluate("window.__radar.T_CARD") * FPS) - 1
            pg.evaluate("o=>window.__radar.set(o)", dict(daten(d), tiktok=True))
            for i in range(n + 1):
                pfad = os.path.join(bilder_tt, f"{i:04d}.png")
                if i < ab:
                    os.link(os.path.join(bilder, f"{i:04d}.png"), pfad)
                    continue
                url = pg.evaluate(f"(window.__radar.draw({i / FPS:.4f}), document.getElementById('cv').toDataURL('image/png'))")
                open(pfad, "wb").write(base64.b64decode(url.split(",", 1)[1]))
        ton = os.path.join(arbeit, "ton.wav")
        open(ton, "wb").write(base64.b64decode(pg.evaluate("window.__radar.audioWav()")))
        b.close()
        if fehler:
            sys.exit("Fehler in der Vorlage: " + "; ".join(fehler))

    def video(ordner, datei):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(ordner, "%04d.png"),
                        "-i", ton, "-map", "0:v", "-map", "1:a",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
                        "-movflags", "+faststart", datei], check=True)
    video(bilder, ziel)
    tt = basis + "_tiktok.mp4"
    if bilder_tt:
        video(bilder_tt, tt)
    shutil.rmtree(arbeit, ignore_errors=True)
    print(f"Reel: {ziel}  ({geo['dist']} km {geo['dir']} von Hannover)\nTitelbilder: {', '.join(titel)}"
          + (f"\nTikTok: {tt}" if bilder_tt else ""))


if __name__ == "__main__":
    main()
