#!/usr/bin/env python3
"""RANDFALS — bygger js/data.js og sidene fra prosjektmappene.

Hvert prosjekt ligger i prosjekter/<mappenavn>/info.json, med samme navn som
mappen på skrivebordet (f.eks. «2026_OSLO_PAUSEBORD_SA STEINSKULPTUR»).

Bruk:
  python3 scripts/generate_prosjekter.py              mappene -> js/data.js og sidene
  python3 scripts/generate_prosjekter.py --fra-datajs js/data.js -> mappene (når data.js er endret for hånd)

Nye bilder, videoer og PDF-er som ligger rett i en prosjektmappe (for eksempel
lastet opp fra AW-appen) importeres på samme måte som fra skrivebordet: de
skaleres, legges i img/<slug>/ etter de bildene som finnes, og fjernes fra
prosjektmappen. Et nytt prosjekt får slug, forsidebilde og galleri automatisk.

Tekst kan skrives som én tekst i info.json. Hver linje blir et avsnitt.
"""
import json
import re
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROT / "verktoy"))
import importer  # noqa: E402

MEDIER = importer.BILDE | importer.VIDEO | {".pdf"}
REKKEFOLGE = ["slug", "tittel", "undertittel", "kategori", "aar", "sted", "forside", "tekst", "fakta", "bilder", "kilde"]
BARE_AW = {"bilder_first", "år", "i samarbeid med"}


def avsnitt(tekst):
    if isinstance(tekst, list):
        return tekst
    return [re.sub(r"\s+", " ", a).strip() for a in str(tekst or "").splitlines() if a.strip()]


def ny_slug(p, brukt):
    grunn = f"{p.get('tittel', '')}-{p.get('undertittel', '')}" if p.get("undertittel") else p.get("tittel", "")
    slug = importer.slugify(grunn) or importer.slugify(p["kilde"])
    kandidat, n = slug, 2
    while kandidat in brukt:
        kandidat, n = f"{slug}-{n}", n + 1
    return kandidat


def importer_mappe(mappe, p, brukt):
    """Importerer nye mediefiler som ligger i prosjektmappen. Returnerer prosjektet."""
    filer = sorted((f for f in mappe.iterdir() if f.is_file() and f.suffix.lower() in MEDIER), key=importer.naturlig)
    først = p.get("bilder_first")
    if først:
        filer.sort(key=lambda f: f.name != først)
    p["kilde"] = mappe.name
    if "år" in p and not p.get("aar"):
        p["aar"] = p["år"]
    if isinstance(p.get("aar"), str) and p["aar"].isdigit():
        p["aar"] = int(p["aar"])
    if "tekst" in p:
        p["tekst"] = avsnitt(p["tekst"])
    if not p.get("slug"):
        p["slug"] = ny_slug(p, brukt)
    brukt.add(p["slug"])
    if filer:
        slug = p["slug"]
        tall = [int(m.group(1)) for f in (importer.IMG / slug).glob("*") if (m := re.match(r"(\d+)", f.name))]
        nye = importer.lagre_medier(filer, slug, start=max(tall, default=0))
        if not p.get("forside") and nye:
            stille = [m for m in nye if m.get("type") != "video"]
            if først and stille:
                forsidebilde = stille[0]
            elif stille:
                forsidebilde = next((m for m in stille if max(m["w"], m["h"]) >= 1000), max(stille, key=lambda m: m["w"] * m["h"]))
            else:
                forsidebilde = {**nye[0], "src": nye[0]["plakat"]}
            p["forside"] = {"src": forsidebilde["src"], "w": forsidebilde["w"], "h": forsidebilde["h"], "alt": p.get("tittel", "")}
            nye = [m for m in nye if m is not forsidebilde]
        importer.sett_format(nye)
        p["bilder"] = (p.get("bilder") or []) + nye
        for f in filer:
            f.unlink()
        print(f"  {mappe.name}: {len(filer)} nye filer importert")
    for k in BARE_AW:
        p.pop(k, None)
    p.setdefault("undertittel", "")
    p.setdefault("kategori", p.get("tittel", ""))
    p.setdefault("sted", "")
    p.setdefault("tekst", [])
    p.setdefault("fakta", {})
    p.setdefault("bilder", [])
    return {**{k: p[k] for k in REKKEFOLGE if k in p}, **{k: v for k, v in p.items() if k not in REKKEFOLGE}}


def fra_mapper():
    hode, data = importer.les_datajs()
    if not importer.PROSJEKTER.is_dir():
        sys.exit("Fant ikke prosjekter/.")
    mapper = sorted(m for m in importer.PROSJEKTER.iterdir() if m.is_dir() and (m / "info.json").exists())
    brukt = set()
    for m in mapper:
        try:
            s = json.loads((m / "info.json").read_text(encoding="utf-8")).get("slug")
            if s:
                brukt.add(s)
        except json.JSONDecodeError:
            pass
    prosjekter = []
    for mappe in mapper:
        try:
            p = json.loads((mappe / "info.json").read_text(encoding="utf-8"))
        except json.JSONDecodeError as feil:
            print(f"Hopper over {mappe.name}: info.json er ugyldig ({feil})")
            continue
        p = importer_mappe(mappe, p, brukt)
        if not p.get("forside"):
            print(f"Hopper over {mappe.name}: ingen bilder ennå")
            (mappe / "info.json").write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            continue
        prosjekter.append(p)
    if not prosjekter:
        sys.exit("Fant ingen prosjekter i prosjekter/. Lar js/data.js være som den er.")
    importer.sorter(prosjekter)
    data["prosjekter"] = prosjekter
    importer.skriv_data(hode, data)


def fra_datajs():
    hode, data = importer.les_datajs()
    importer.skriv_prosjektmapper(data["prosjekter"])
    print("Prosjektmappene er oppdatert fra js/data.js")


if __name__ == "__main__":
    fra_datajs() if "--fra-datajs" in sys.argv else fra_mapper()
