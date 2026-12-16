"""Suivi des probabilités des scénarios d'une analyse à l'autre (Gauthier, 16/12).

Lit les notes archivées (`analyses/<actif>_<tf>/AAAA-MM-JJ_HHMM.json`) et rend, pour chaque
scénario, la suite de ses probabilités au fil des mises à jour : de quoi voir d'un coup d'œil
quels scénarios prennent du poids et lesquels en perdent.

Les noms D1, D2… changent de sens d'une analyse à l'autre (renumérotés par probabilité, redécoupés
selon le tracé des premières bougies). Le suivi se fait donc par **trajet** : clé `track` du
scénario dans les notes (à mettre désormais), à défaut son `label`, rapproché par `LABEL_TRACK`.
Familles (D, A, B) : somme des sous-scénarios en %, ou, quand les parts étaient écrites en
fraction (« 3/4 de D », avant le 15/12), 100 − les autres familles.

CLI : `python -m screener.prob_track analyses/btc_4h --last 8`
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# libellés des analyses passées → trajet suivi (même idée de scénario, nom changeant)
LABEL_TRACK = {
    "Troisième test sec de la zone": "test-sec-zone",
    "Second LPSY dans la zone": "test-sec-zone",
    "Redistribution : back-up puis LPSY": "test-sec-zone",
    "Cassure directe du creux 44 127": "cassure-directe",
    "Le LPSY de 19h tient": "cassure-directe",
    "Cassure directe": "cassure-directe",
    "Redistribution sans back-up": "cassure-directe",
    "LPSY sous T3": "lpsy-sous-t3",
    "Balayage au-dessus de 46 880": "balayage-46880",
    "Redistribution par le bas": "redistrib-bas",
    "Redistribution par le haut (UTAD)": "redistrib-utad",
    "Spring repris": "spring",
    "Test sec au-dessus du SC": "test-sec-sc",
    "Accumulation": "accumulation",
    "Phase B prolongée": "phase-b",
}
_FRAC = re.compile(r"(\d+)\s*/\s*(\d+)")
_PCT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")


def _track(sc: dict) -> str:
    return sc.get("track") or LABEL_TRACK.get(sc.get("label", ""), sc.get("label") or sc.get("id", "?"))


def snapshot(notes: dict) -> dict:
    """{"families": {"D": 60.0, …}, "tracks": {track: (id, prob %, label)}} d'une analyse."""
    scs = (notes.get("forecast") or {}).get("scenarios", [])
    fam_pct: dict[str, float] = {}
    fam_frac: dict[str, list] = {}
    for sc in scs:
        f, p = str(sc.get("id", "?"))[:1], str(sc.get("prob", ""))
        m = _PCT.search(p)
        if m:
            fam_pct[f] = fam_pct.get(f, 0.0) + float(m.group(1).replace(",", "."))
        elif _FRAC.search(p):
            fam_frac.setdefault(f, []).append(sc)
    for f in fam_frac:                     # parts en fraction : la famille = le reste à 100 %
        fam_pct[f] = 100.0 - sum(v for k, v in fam_pct.items() if k != f)
    tracks = {}
    for sc in scs:
        f, p = str(sc.get("id", "?"))[:1], str(sc.get("prob", ""))
        m, fr = _PCT.search(p), _FRAC.search(p)
        val = (float(m.group(1).replace(",", ".")) if m
               else fam_pct.get(f, 0.0) * int(fr.group(1)) / int(fr.group(2)) if fr else None)
        tracks[_track(sc)] = (sc.get("id", ""), val, sc.get("label", ""))
    return dict(families=fam_pct, tracks=tracks)


def history(folder: str | Path, last: int = 8) -> list[tuple[str, dict]]:
    """[(« 16/12 6h35 », snapshot), …] des `last` dernières analyses archivées, de la plus ancienne
    à la plus récente."""
    out = []
    for f in sorted(Path(folder).glob("*.json"))[-last:]:
        m = re.match(r"\d{4}-(\d{2})-(\d{2})_(\d{2})(\d{2})", f.stem)
        stamp = f"{m.group(2)}/{m.group(1)} {int(m.group(3))}h{m.group(4)}" if m else f.stem
        out.append((stamp, snapshot(json.loads(f.read_text(encoding="utf-8")))))
    return out


def _lc(t: str) -> str:
    """Minuscule initiale, sauf pour un sigle (« LPSY sous T3 » reste tel quel)."""
    return t if len(t) > 1 and t[1].isupper() else t[:1].lower() + t[1:]


def _delta(d) -> str:
    return "—" if d is None else ("+" if d > 0 else "−" if d < 0 else "±") + f"{abs(d):.0f}"


def _fmt(v) -> str:
    return "—" if v is None else f"{v:.0f}"


def recap(folder: str | Path, last: int = 8) -> str:
    """Une ligne par famille puis par sous-scénario : « D 65 → 70 → 65 → 60 » (en %, sans variation
    calculée ; Gauthier, 16/12). Familles : probabilité totale ; sous-scénarios : probabilité
    **sachant leur famille** (D1 sachant D), comme sur les boutons du graphe. Familles d'abord, puis les trajets de la dernière
    analyse (dans son ordre), puis ceux qui ont disparu."""
    hist = history(folder, last)
    if not hist:
        return ""
    stamps = " → ".join(s for s, _ in hist)
    cur = hist[-1][1]
    rows = []

    def cond(s, tr):              # sous-scénario : probabilité sachant sa famille (16/12)
        sid, v, _ = s["tracks"].get(tr, (None, None, None))
        fam = s["families"].get(str(sid)[:1]) if sid else None
        return v / fam * 100 if v is not None and fam else None

    def row(name, seq):
        rows.append(f"- {name} {' → '.join(_fmt(v) for v in seq)}")

    for f in sorted(cur["families"], key=lambda k: -cur["families"][k]):
        row(f"**{f}**", [s["families"].get(f) for _, s in hist])
    seen = []
    for tr, (sid, _, label) in cur["tracks"].items():
        if sid[:1] and len([1 for t in cur["tracks"].values() if t[0][:1] == sid[:1]]) > 1:
            seen.append(tr)
            row(f"{sid} ({_lc(label)})", [cond(s, tr) for _, s in hist])
    gone = []
    for _, s in hist:
        for tr, (sid, _, label) in s["tracks"].items():
            # un trajet qui couvrait toute sa famille (A, B non découpés) est déjà suivi par la ligne de famille
            solo = len([1 for t in s["tracks"].values() if t[0][:1] == sid[:1]]) == 1
            if tr not in cur["tracks"] and tr not in gone and not solo:
                gone.append(tr)
    for tr in gone:
        lab = next(s["tracks"][tr][2] for _, s in hist if tr in s["tracks"])
        row(f"abandonné ({_lc(lab)})", [cond(s, tr) for _, s in hist])
    return (f"Analyses : {stamps} (en % ; familles : probabilité totale ; sous-scénarios : "
            f"probabilité sachant leur famille)\n" + "\n".join(rows))


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Suivi des probabilités des scénarios")
    p.add_argument("folder")
    p.add_argument("--last", type=int, default=8)
    a = p.parse_args(argv)
    print(recap(a.folder, a.last))


if __name__ == "__main__":
    main()
