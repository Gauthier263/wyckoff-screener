# -*- coding: utf-8 -*-
"""Génère memos/memo_oi.html — « Dossier rappel : l'Open Interest ».

Mémo autonome (aucune dépendance externe, aucun lien réseau) sur ce que l'OI permet
de conclure, ce qu'il interdit de conclure, et pourquoi. Deux étages séparés et jamais
mélangés :

  · **identité comptable** — vrai par construction, indépendant de tout échantillon ;
  · **mesure** — vérifiée sur BTC/USDT H1, 2008 barres, 12/09 → 05/12/2026,
    par `research/oi_study.py` (résultats et limites : `research/oi_limits.md`).

Toutes les valeurs chiffrées ci-dessous sortent de ce script. Aucune n'est inventée.
Régénérer : `python memos/build_memo_oi.py` (puis PDF : cf. memos/README.md).
"""
from __future__ import annotations

import html
import os

# ── palette (dataviz : paire divergente bleu/rouge + slot 2 orange, validée
#    en clair ET en sombre ; l'orange est sous 3:1 en clair → étiquettes visibles
#    sur chaque barre, ce qui est le cas partout ici).
BLUE, BLUE_D = "#257de0", "#338ced"
RED, RED_D = "#ec4647", "#eb6263"
ORANGE, ORANGE_D = "#f47230", "#e76624"

ECHANTILLON = ("BTC/USDT perp, 2 008 barres H1, du 12/09/2026 18:00 au 05/12/2026 08:00 "
               "(heure de Paris) — OI de 90 653 à 124 223 BTC, prix de 43 370 à 87 167")

# ─────────────────────────────────────────────────────────────── mesures (research/oi_study.py)

M = {
    # A. masquage
    "flat_part": "30,7 %", "flat_vol": "18,5 %", "flat_hivol": "2,59 %", "flat_hivol_n": 52,
    "net_brut": "4,11 %", "somme_doi": "624 699", "vol_perp": "15 211 635",
    "q25": "0,079 %", "q50": "0,182 %", "q75": "0,398 %",
    "dec_n": 166, "dec_from": "28/11 10:00", "dec_to": "05/12 07:00",
    "dec_ratio": "45,2 %", "dec_up": "99 %", "dec_dn": "100 %",
    "dec_up_med": 4, "dec_dn_med": 5,
    "ex_ts": "03/12 01:00", "ex_net": "+13", "ex_gross": "590",
    "ex_seg": [-29, 45, 27, 16, -94, -56, -8, 19, -49, 44, -52, 150],
    "ex_px": "58 935 → 59 261 (+0,55 %)", "ex_rvol": "×0,72",
    # C. niveau vs variation
    "niv_liq_hi": "1 882", "niv_liq_lo": "548", "niv_rng_hi": "5,67 %", "niv_rng_lo": "3,21 %",
    "niv_dir_hi": "−1,80 %", "niv_dir_lo": "−0,06 %",
    "niv_rng_ic": "[+0,21 ; +2,65]", "niv_liq_ic": "[−0,11 ; +1,24]",
    "rho_niv_liq": "+0,205", "rho_niv_rng": "+0,207", "rho_niv_dir": "−0,121",
    "rho_var_liq": "+0,043", "rho_var_rng": "+0,076", "rho_var_dir": "+0,053",
    "var_liq_hi": "1 492", "var_liq_lo": "833", "var_rng_hi": "4,61 %", "var_rng_lo": "3,61 %",
    # D. delta
    "cor_spot": "+0,010 / +0,013 / +0,030", "cor_perp": "+0,053 / +0,015 / +0,025",
    "cor_sp_pp": "+0,536",
    # E. décidabilité
    "agr_up": "22 %", "agr_dn": "23 %", "agr_flat": "8 %",
    "calm_up": "43 %", "calm_dn": "46 %", "calm_flat": "68 %",
    "rota_up": "24 %", "rota_dn": "23 %", "rota_flat": "8 %",
    "up_long": "10 %", "up_short": "12 %", "up_indec": "75 %",
    "dn_forced": "26 %", "dn_volont": "41 %",
}

# B. direction : 27 tests, les quatre seules cellules dont l'IC95 exclut zéro
DIRECTION = [
    ("OI en hausse", "4 h", "+0,059 %", "[+0,004 ; +0,099]", "hors de zéro, de justesse"),
    ("OI en baisse", "4 h", "−0,059 %", "[−0,100 ; −0,004]", "hors de zéro, de justesse"),
    ("OI plat", "24 h", "+0,221 %", "[+0,022 ; +0,386]", "hors de zéro, de justesse"),
    ("prix en hausse & OI en hausse", "24 h", "+0,186 %", "[+0,002 ; +0,406]", "hors de zéro, de justesse"),
    ("OI en hausse", "12 h / 24 h", "+0,059 % / +0,019 %", "[−0,039 ; +0,148] / [−0,093 ; +0,190]", "nul"),
    ("OI en baisse", "12 h / 24 h", "−0,060 % / −0,020 %", "[−0,150 ; +0,040] / [−0,189 ; +0,092]", "nul"),
    ("OI dans le top 10 % des hausses", "12 h / 24 h", "−0,291 % / −0,552 %", "[−0,615 ; +0,178] / [−0,882 ; +0,119]", "nul"),
    ("OI dans le top 10 % des baisses", "12 h / 24 h", "−0,193 % / −0,300 %", "[−0,409 ; +0,204] / [−0,609 ; +0,058]", "nul"),
    ("prix en hausse & OI en baisse", "12 h / 24 h", "−0,066 % / +0,019 %", "[−0,238 ; +0,046] / [−0,262 ; +0,181]", "nul"),
    ("prix en baisse & OI en hausse", "12 h / 24 h", "−0,022 % / −0,112 %", "[−0,128 ; +0,125] / [−0,307 ; +0,176]", "nul"),
    ("prix en baisse & OI en baisse", "12 h / 24 h", "−0,046 % / −0,052 %", "[−0,149 ; +0,137] / [−0,206 ; +0,120]", "nul"),
]

# F. tests sur une borne (volume sec), par état d'OI
TESTS = [
    ("Support", "OI plat", 26, "−0,443 %", "42,3 %", "8,0", "×0,62"),
    ("Support", "OI en hausse", 34, "−0,218 %", "47,1 %", "26,3", "×0,68"),
    ("Support", "OI en baisse", 13, "−0,584 %", "30,8 %", "21,4", "×0,72"),
    ("Résistance", "OI plat", 38, "+0,109 %", "57,9 %", "4,5", "×0,62"),
    ("Résistance", "OI en hausse", 28, "−0,042 %", "50,0 %", "3,9", "×0,66"),
    ("Résistance", "OI en baisse", 35, "+0,083 %", "62,9 %", "9,2", "×0,60"),
]

# A bis. seuil « plat » par TF = premier tercile de |ΔOI| de cette TF
TERCILES = [("15 m", "0,049 %", "0,083 %", "0,142 %"), ("30 m", "0,072 %", "0,130 %", "0,218 %"),
            ("1 h", "0,113 %", "0,189 %", "0,323 %"), ("2 h", "0,166 %", "0,278 %", "0,445 %"),
            ("4 h", "0,300 %", "0,493 %", "0,756 %")]

# §12. cas réels, tous vérifiés sur les données (research/oi_study.py, mêmes séries)
CAS = [
    {"ts": "29/10 02:00", "titre": "Le net dit « rien », la barre liquide des longs",
     "px": "81 106 → 80 020 (−1,34 %)", "vol": "×2,43 perp / ×1,52 spot",
     "oi": "−6 BTC (−0,007 %)", "delta": "perp −3 018 BTC · spot −275 BTC",
     "liq": "154 BTC de longs, 0 short", "fund": "+0,0062 %",
     "lire": "Vente agressive massive côté perp, 154 BTC de longs sortis de force, "
             "et un OI net qui ne bouge pas de 6 BTC sur 95 000. Les fermetures forcées ont été "
             "compensées, contrat pour contrat, par des ouvertures neuves.",
     "ok": "Le levier a changé de mains sans se réduire : les longs liquidés ont été remplacés.",
     "non": "« L'OI est stable donc la barre est calme » — elle est à ×2,43 de volume."},
    {"ts": "21/10 16:00", "titre": "OI qui gonfle sur une poussée — et ce que ça ne dit pas",
     "px": "83 826 → 84 576 (+0,89 %)", "vol": "×5,52 perp / ×4,14 spot",
     "oi": "+1 583 BTC (+1,633 %)", "delta": "perp +2 880 BTC · spot +532 BTC",
     "liq": "155 BTC de shorts, 2 BTC de longs", "fund": "+0,0085 %",
     "lire": "Achat agressif, des shorts sortis de force, et 1 583 contrats nets ouverts : "
             "des longs neufs ET des shorts neufs se sont positionnés, les longs à l'initiative.",
     "ok": "Du levier neuf est en place au-dessus de 84 000, du collatéral y est exposé.",
     "non": "« La demande entre, c'est haussier » — 24 h plus tard : −3,18 %."},
    {"ts": "23/11 14:00", "titre": "Hausse violente portée par des sorties de shorts",
     "px": "61 326 → 63 841 (+4,10 %)", "vol": "×4,19 perp / ×3,81 spot",
     "oi": "−2 084 BTC (−2,248 %)", "delta": "perp +7 411 BTC · spot +393 BTC",
     "liq": "545 BTC de shorts, 7 BTC de longs", "fund": "+0,0036 %",
     "lire": "4,10 % de hausse avec 2 084 contrats nets FERMÉS : des shorts sortent ou sont "
             "liquidés (achat agressif perp), face à des longs qui prennent leurs profits. "
             "Aucun engagement neuf ne porte la hausse.",
     "ok": "Le carburant de la hausse est l'épuisement des shorts : il s'arrête avec eux.",
     "non": "« Jump across the creek » — 12 h plus tard : −4,31 %. Squeeze, pas SOS."},
    {"ts": "21/11 07:00", "titre": "Le spot seul donne le sens INVERSE",
     "px": "55 793 → 58 067 (+4,08 %)", "vol": "×1,97 perp / ×2,03 spot",
     "oi": "−566 BTC (−0,594 %)", "delta": "perp +5 285 BTC · spot −447 BTC",
     "liq": "308 BTC de shorts, 248 BTC de longs", "fund": "−0,0061 %",
     "lire": "Le delta spot est négatif (−447) : lu seul, il dirait « vente absorbée par des "
             "acheteurs passifs ». Le delta perp vaut +5 285 : la poussée est une sortie de shorts "
             "au marché. Les deux doivent être lus ensemble, toujours.",
     "ok": "La hausse est agressive côté perp et sans engagement neuf (OI en baisse).",
     "non": "Toute lecture fondée sur le seul delta spot — elle inverse le sens du flux."},
]


# ─────────────────────────────────────────────────────────────── figures (SVG inline)

def _esc(s):
    return html.escape(str(s))


def fig_segments() -> str:
    """Barres signées : les 12 segments de 5 min d'une barre H1 à OI net plat.

    Le signe est porté par la POSITION (au-dessus / en dessous de la ligne zéro) et par
    l'étiquette chiffrée, pas seulement par la couleur.
    """
    vals = M["ex_seg"]
    w, h, pl, pr, pt, pb = 760, 250, 46, 16, 26, 56
    mx = max(abs(v) for v in vals) * 1.18
    slot = (w - pl - pr) / len(vals)
    bw = slot * 0.58
    y0 = pt + (h - pt - pb) / 2

    def y(v):
        return y0 - v / mx * ((h - pt - pb) / 2)

    P = [f'<svg class="fig" viewBox="0 0 {w} {h}" role="img" '
         f'aria-label="Variation de l\'Open Interest par segment de 5 minutes dans la barre H1 '
         f'du {M["ex_ts"]} : {", ".join(f"{v:+d} BTC" for v in vals)}. Net de la barre : '
         f'{M["ex_net"]} BTC pour {M["ex_gross"]} BTC de mouvement brut.">']
    # grille horizontale + axe zéro
    for frac in (0.5, 1.0):
        for sgn in (1, -1):
            yy = y0 - sgn * frac * ((h - pt - pb) / 2)
            P.append(f'<line class="grid" x1="{pl}" y1="{yy:.1f}" x2="{w-pr}" y2="{yy:.1f}"/>')
            P.append(f'<text class="ax" x="{pl-8}" y="{yy+3.5:.1f}" text-anchor="end">'
                     f'{sgn*frac*mx:+.0f}</text>')
    P.append(f'<line class="zero" x1="{pl}" y1="{y0:.1f}" x2="{w-pr}" y2="{y0:.1f}"/>')
    P.append(f'<text class="ax" x="{pl-8}" y="{y0+3.5:.1f}" text-anchor="end">0</text>')
    P.append(f'<text class="axtitle" x="{pl}" y="{pt-12}">ΔOI (BTC)</text>')
    for i, v in enumerate(vals):
        cx = pl + slot * (i + 0.5)
        top, bot = (y(v), y0) if v >= 0 else (y0, y(v))
        hh = max(bot - top, 2.0)
        cls = "up" if v >= 0 else "dn"
        r = min(4, bw / 2)
        P.append(f'<g class="bar" data-tip="segment {i+1} sur 12 — ΔOI {v:+d} BTC">'
                 f'<rect class="{cls}" x="{cx-bw/2:.1f}" y="{top:.1f}" width="{bw:.1f}" '
                 f'height="{hh:.1f}" rx="{r}" ry="{r}"/>'
                 f'<rect class="hit" x="{cx-slot/2:.1f}" y="{pt}" width="{slot:.1f}" '
                 f'height="{h-pt-pb:.1f}"/></g>')
        ly = top - 6 if v >= 0 else bot + 13
        P.append(f'<text class="val" x="{cx:.1f}" y="{ly:.1f}" text-anchor="middle">{v:+d}</text>')
        P.append(f'<text class="ax" x="{cx:.1f}" y="{h-30:.1f}" text-anchor="middle">{i+1}</text>')
    P.append(f'<text class="ax" x="{(pl+w-pr)/2:.1f}" y="{h-12:.1f}" text-anchor="middle">'
             f'segments de 5 minutes de la barre H1 du {M["ex_ts"]}</text>')
    P.append("</svg>")
    return "".join(P)


def _hbars(rows, maxv, unit="", width=680, label_w=190) -> str:
    """Barres horizontales à série unique, valeur écrite au bout de chaque barre.

    `rows` : (étiquette, valeur numérique, valeur affichée, infobulle).
    """
    rh, gap = 30, 12
    h = len(rows) * (rh + gap) + 34
    P = [f'<svg class="fig" viewBox="0 0 {width} {h}" role="img" aria-label="'
         + _esc(" ; ".join(f"{a} : {t}{unit}" for a, _, t, _ in rows)) + '">']
    for i, (lab, num, val, tip) in enumerate(rows):
        yy = 6 + i * (rh + gap)
        bl = (width - label_w - 86) * (num / maxv)
        P.append(f'<text class="rowlab" x="{label_w-10}" y="{yy+rh*0.68:.0f}" text-anchor="end">'
                 f'{_esc(lab)}</text>')
        P.append(f'<g class="bar" data-tip="{_esc(tip)}">'
                 f'<rect class="h1bar" x="{label_w}" y="{yy}" width="{max(bl,2):.1f}" '
                 f'height="{rh}" rx="4" ry="4"/>'
                 f'<rect class="hit" x="{label_w}" y="{yy}" width="{width-label_w}" '
                 f'height="{rh}"/></g>')
        P.append(f'<text class="val" x="{label_w+bl+10:.1f}" y="{yy+rh*0.68:.0f}">'
                 f'{_esc(val)}{_esc(unit)}</text>')
    P.append("</svg>")
    return "".join(P)


def fig_decidabilite() -> str:
    """Deux séries (légende + étiquette chiffrée sur chaque barre) : part des barres
    où l'histoire canonique tient, et part où le côté agresseur est identifiable."""
    data = [("OI plat", 68, 8), ("OI en baisse", 46, 23), ("OI en hausse", 43, 22)]
    w, h, pl, pt, pb, pr = 700, 250, 150, 44, 46, 54
    rowh = (h - pt - pb) / len(data)
    bh = rowh * 0.30
    P = [f'<svg class="fig" viewBox="0 0 {w} {h}" role="img" aria-label="Par état d\'OI : '
         'part des barres au volume bas (histoire « rien de neuf » cohérente) et part des barres '
         'où le côté agresseur est identifiable. OI plat : 68 % et 8 %. OI en baisse : 46 % et 23 %. '
         'OI en hausse : 43 % et 22 %.">']
    span = w - pl - pr
    for g in (0, 25, 50, 75, 100):
        x = pl + span * g / 100
        P.append(f'<line class="grid" x1="{x:.1f}" y1="{pt-6}" x2="{x:.1f}" y2="{h-pb+4}"/>')
        P.append(f'<text class="ax" x="{x:.1f}" y="{h-pb+20}" text-anchor="middle">{g} %</text>')
    for i, (lab, a, b) in enumerate(data):
        yy = pt + i * rowh + rowh / 2 - bh - 2
        P.append(f'<text class="rowlab" x="{pl-12}" y="{yy+bh+6:.0f}" text-anchor="end">{lab}</text>')
        for j, (v, cls, name) in enumerate(((a, "s1", "volume bas"), (b, "s2", "côté agresseur identifiable"))):
            by = yy + j * (bh + 4)
            bl = span * v / 100
            P.append(f'<g class="bar" data-tip="{lab} — {name} : {v} %">'
                     f'<rect class="{cls}" x="{pl}" y="{by:.1f}" width="{max(bl,2):.1f}" '
                     f'height="{bh:.1f}" rx="4" ry="4"/>'
                     f'<rect class="hit" x="{pl}" y="{by:.1f}" width="{span}" height="{bh:.1f}"/></g>')
            P.append(f'<text class="val" x="{pl+bl+8:.1f}" y="{by+bh*0.78:.1f}">{v} %</text>')
    P.append(f'<g><rect class="s1" x="{pl}" y="12" width="13" height="13" rx="3"/>'
             f'<text class="leg" x="{pl+19}" y="23">volume bas (histoire « rien de neuf » cohérente)</text>'
             f'<rect class="s2" x="{pl+330}" y="12" width="13" height="13" rx="3"/>'
             f'<text class="leg" x="{pl+349}" y="23">côté agresseur identifiable</text></g>')
    P.append("</svg>")
    return "".join(P)


def fig_niveau() -> str:
    """Niveau d'OI (quintile haut vs bas) face aux liquidations et à l'amplitude futures."""
    a = _hbars([("OI élevé (quintile haut)", 1882, "1 882", "Liquidations des 24 h suivantes : 1 882 BTC en moyenne"),
                ("toutes les barres", 908, "908", "Liquidations des 24 h suivantes : 908 BTC en moyenne"),
                ("OI bas (quintile bas)", 548, "548", "Liquidations des 24 h suivantes : 548 BTC en moyenne")],
               maxv=1882)
    b = _hbars([("OI élevé (quintile haut)", 5.67, "5,67", "Amplitude des 24 h suivantes : 5,67 % du prix"),
                ("toutes les barres", 3.62, "3,62", "Amplitude des 24 h suivantes : 3,62 % du prix"),
                ("OI bas (quintile bas)", 3.21, "3,21", "Amplitude des 24 h suivantes : 3,21 % du prix")],
               maxv=5.67, unit=" %")
    return (f'<div class="figpair"><figure><figcaption>Liquidations des 24 h suivantes (BTC)'
            f'</figcaption>{a}</figure><figure><figcaption>Amplitude des 24 h suivantes '
            f'(% du prix)</figcaption>{b}</figure></div>')


# ─────────────────────────────────────────────────────────────── style

CSS = f"""
:root {{
  --surface: #ffffff; --surface-2: #f7f8fa; --surface-3: #eef1f5;
  --ink: #14181d; --ink-2: #4a5360; --ink-3: #727d8b;
  --rule: #dde2e9; --rule-2: #c3cbd6;
  --s1: {BLUE}; --s2: {ORANGE}; --up: {BLUE}; --dn: {RED};
  --accent: #0f3b6e;
}}
@media (prefers-color-scheme: dark) {{
  :root:where(:not([data-theme="light"])) {{
    --surface: #15181c; --surface-2: #1b2026; --surface-3: #232a32;
    --ink: #e9edf2; --ink-2: #b2bcc8; --ink-3: #8b96a3;
    --rule: #2c343d; --rule-2: #3c4651;
    --s1: {BLUE_D}; --s2: {ORANGE_D}; --up: {BLUE_D}; --dn: {RED_D};
    --accent: #9cc4f2;
  }}
}}
* {{ box-sizing: border-box; }}
html {{ scroll-behavior: smooth; }}
body {{
  margin: 0; background: var(--surface); color: var(--ink);
  font: 16px/1.62 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  -webkit-text-size-adjust: 100%;
}}
.wrap {{ max-width: 1000px; margin: 0 auto; padding: 0 22px 90px; }}
header {{ border-bottom: 2px solid var(--rule-2); padding: 40px 0 22px; margin-bottom: 0; }}
header h1 {{ font-size: 30px; line-height: 1.22; margin: 0 0 8px; letter-spacing: -0.015em; }}
header .sub {{ color: var(--ink-2); font-size: 17px; margin: 0 0 16px; }}
header .meta {{ color: var(--ink-3); font-size: 13.5px; line-height: 1.55; }}
header .meta b {{ color: var(--ink-2); font-weight: 600; }}
nav {{ background: var(--surface);
  border-bottom: 1px solid var(--rule); padding: 11px 0; margin-bottom: 34px; }}
nav ol {{ list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 6px 14px; }}
nav a {{ color: var(--ink-2); text-decoration: none; font-size: 13.5px; border-bottom: 1px solid transparent; }}
nav a:hover {{ color: var(--accent); border-bottom-color: var(--accent); }}
section {{ margin: 0 0 46px; scroll-margin-top: 14px; }}
h2 {{ font-size: 21px; margin: 38px 0 14px; padding-bottom: 7px; border-bottom: 1px solid var(--rule-2);
  letter-spacing: -0.01em; }}
h2 .num {{ color: var(--ink-3); font-weight: 400; margin-right: 9px; }}
h3 {{ font-size: 16.5px; margin: 26px 0 9px; color: var(--ink); }}
h4 {{ font-size: 14.5px; margin: 20px 0 7px; color: var(--ink-2); text-transform: uppercase;
  letter-spacing: 0.06em; font-weight: 700; }}
p {{ margin: 0 0 13px; }}
ul, ol {{ margin: 0 0 13px; padding-left: 22px; }}
li {{ margin-bottom: 7px; }}
b, strong {{ font-weight: 650; }}
code {{ font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  background: var(--surface-3); padding: 1px 5px; border-radius: 3px; }}
table {{ width: 100%; border-collapse: collapse; margin: 14px 0 18px; font-size: 14px; }}
caption {{ text-align: left; color: var(--ink-3); font-size: 13px; padding-bottom: 7px; }}
th, td {{ text-align: left; vertical-align: top; padding: 8px 11px; border-bottom: 1px solid var(--rule); }}
thead th {{ background: var(--surface-2); font-size: 12.5px; text-transform: uppercase;
  letter-spacing: 0.05em; color: var(--ink-2); border-bottom: 1px solid var(--rule-2); }}
tbody tr:hover {{ background: var(--surface-2); }}
td.num, th.num {{ font-variant-numeric: tabular-nums; white-space: nowrap; }}
.st {{ font-size: 11.5px; letter-spacing: 0.07em; text-transform: uppercase; font-weight: 700;
  color: var(--ink-2); white-space: nowrap; }}
.callout {{ border-left: 3px solid var(--rule-2); background: var(--surface-2);
  padding: 13px 17px; margin: 16px 0; border-radius: 0 5px 5px 0; }}
.callout.key {{ border-left-color: var(--accent); }}
.callout p:last-child {{ margin-bottom: 0; }}
.callout h4 {{ margin-top: 0; }}
.lede {{ font-size: 17px; color: var(--ink-2); margin-bottom: 18px; }}
.quad {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 16px 0 20px; }}
.quad > div {{ border: 1px solid var(--rule-2); border-radius: 6px; padding: 13px 15px;
  background: var(--surface-2); }}
.quad h5 {{ margin: 0 0 7px; font-size: 14px; font-variant-numeric: tabular-nums; }}
.quad p {{ margin: 0 0 7px; font-size: 13.5px; }}
.quad .lbl {{ font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--ink-3); font-weight: 700; display: block; margin-top: 9px; }}
figure {{ margin: 18px 0; }}
figcaption {{ color: var(--ink-3); font-size: 13px; margin-bottom: 7px; }}
.figpair {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
svg.fig {{ width: 100%; height: auto; display: block; overflow: visible; }}
svg.fig .grid {{ stroke: var(--rule); stroke-width: 1; }}
svg.fig .zero {{ stroke: var(--rule-2); stroke-width: 1.5; }}
svg.fig text {{ font: 11.5px/1 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }}
svg.fig .ax {{ fill: var(--ink-3); }}
svg.fig .axtitle {{ fill: var(--ink-3); font-size: 11px; }}
svg.fig .val {{ fill: var(--ink-2); font-size: 11.5px; font-weight: 600;
  font-variant-numeric: tabular-nums; }}
svg.fig .rowlab {{ fill: var(--ink); font-size: 13px; }}
svg.fig .leg {{ fill: var(--ink-2); font-size: 12.5px; }}
svg.fig .up {{ fill: var(--up); stroke: var(--surface); stroke-width: 2; }}
svg.fig .dn {{ fill: var(--dn); stroke: var(--surface); stroke-width: 2; }}
svg.fig .s1, svg.fig .h1bar {{ fill: var(--s1); }}
svg.fig .s2 {{ fill: var(--s2); }}
svg.fig .hit {{ fill: transparent; }}
svg.fig .bar {{ cursor: default; }}
svg.fig .bar:hover rect:not(.hit) {{ opacity: 0.74; }}
#tip {{ position: fixed; pointer-events: none; opacity: 0; transition: opacity .1s;
  background: var(--ink); color: var(--surface); font-size: 12.5px; padding: 6px 9px;
  border-radius: 5px; max-width: 280px; z-index: 50; }}
footer {{ border-top: 1px solid var(--rule-2); margin-top: 48px; padding-top: 18px;
  color: var(--ink-3); font-size: 13px; }}
@media (max-width: 760px) {{
  .quad, .figpair {{ grid-template-columns: 1fr; }}
  header h1 {{ font-size: 25px; }}
  table {{ font-size: 13px; }}
  th, td {{ padding: 7px 8px; }}
}}
@media print {{
  :root {{ --surface: #fff; --surface-2: #fafbfc; --surface-3: #f0f2f5; --ink: #000; }}
  nav {{ display: none; }}
  section {{ page-break-inside: auto; }}
  h2 {{ page-break-after: avoid; }}
  table, figure, .callout, .quad > div {{ page-break-inside: avoid; }}
  body {{ font-size: 10.5pt; line-height: 1.5; }}
  .wrap {{ max-width: none; padding: 0; }}
}}
"""


def table(cols, rows, caption="", classes=None) -> str:
    """Tableau HTML. `classes` : classe CSS par colonne (ex. ['', 'num', 'st'])."""
    classes = classes or [""] * len(cols)
    head = "".join(f'<th class="{c}">{_esc(t)}</th>' for t, c in zip(cols, classes))
    body = ""
    for r in rows:
        body += "<tr>" + "".join(
            f'<td class="{c}">{v}</td>' for v, c in zip(r, classes)) + "</tr>"
    cap = f"<caption>{caption}</caption>" if caption else ""
    return f"<table>{cap}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


# ─────────────────────────────────────────────────────────────── sections

SECTIONS = []  # (ancre, titre court de nav, titre long, html)


def sec(anchor, nav, titre, body):
    SECTIONS.append((anchor, nav, titre, body))


# ── 0 · à retenir ────────────────────────────────────────────────────────────
sec("retenir", "À retenir", "À retenir en quatorze lignes", f"""
<p class="lede">Si rien d'autre n'est lu, ce sont ces quatorze lignes qui évitent les erreurs.</p>
<ol>
<li><b>L'OI compte des contrats ouverts, et chaque contrat a un long et un short.</b> Le nombre
de longs est <i>toujours</i> égal au nombre de shorts. L'OI ne peut donc jamais dire qui est
majoritaire : cette question n'a pas de sens.</li>
<li><b>ΔOI est un NET</b> : ouvertures moins fermetures. Sur BTC, la somme des |ΔOI| ne
représente que <b>{M['net_brut']}</b> du volume perp échangé : <b>96 % de l'activité ne laisse
aucune trace dans l'OI.</b></li>
<li><b>Deux transactions sur quatre sont invisibles pour l'OI</b> (les transferts de position).
C'est structurel, pas un défaut de donnée.</li>
<li><b>Oui, l'intentionnalité peut être entièrement masquée.</b> {M['flat_part']} des barres H1
ont un OI net plat ; elles portent {M['flat_vol']} du volume.</li>
<li><b>Oui, un OI qui monte signifie que des longs ET des shorts se sont ouverts</b>, en nombre
égal de contrats. L'asymétrie n'est jamais dans le compte : elle est dans qui a été agressif,
qui est fragile, et <i>où</i> cela s'est passé.</li>
<li><b>Aucun état de l'OI ne prédit la direction.</b> 27 tests, aucun effet qui tienne d'un
horizon à l'autre. C'est le résultat le plus solide de ce dossier.</li>
<li><b>Ce que l'OI dit vraiment, c'est le POTENTIEL, pas le sens.</b> Et c'est son
<b>niveau</b> (le stock de levier en place) qui le dit, pas sa variation :
ρ(niveau, liquidations) = {M['rho_niv_liq']} contre {M['rho_var_liq']} pour la variation.</li>
<li><b>Le prix est l'arbitre, l'OI l'engagement, le delta l'agression.</b> Trois mesures
distinctes. Le delta <b>attribue</b> (il dit quel côté frappe) mais ne <b>prédit</b> pas
(|r| ≤ 0,05 sur tous les horizons).</li>
<li><b>Ni le spot ni le perp ne révèle l'intention.</b> Le spot dit la <i>qualité</i> de
l'engagement (non liquidable) ; le perp dit sa <i>quantité</i> et sa <i>fragilité</i>.
L'intention ne se lit que dans la divergence effort/résultat.</li>
<li><b>« OI plat sur un test » n'est pas une prévision</b> : c'est un critère de
<i>qualification</i> de l'étiquette. Il sert à <b>refuser</b> le mot « test », pas à annoncer
la suite.</li>
<li><b>L'état le plus sûr à interpréter est l'OI plat ; le plus trompeur est l'OI en hausse</b>
— l'inverse de l'intuition. Un OI en hausse n'a d'un côté identifiable que dans
{M['agr_up']} des cas.</li>
<li><b>Quand rien ne tranche, écrire « indécidable » est une conclusion valide.</b> Une vision
juste mais limitée vaut mieux qu'une vision riche et fausse.</li>
<li><b>La théorie classique de l'OI a été écrite pour une donnée QUOTIDIENNE publiée en J+1</b>,
et elle qualifiait une <i>tendance</i>, pas une bougie. Le seul résultat académique solide en
faveur de l'OI (Hong &amp; Yogo, 2012) porte sur un OI <i>agrégé</i>, lissé sur <i>12 mois</i>,
à horizon <i>mensuel</i>, pour un R² de ~5 %. Rien dans la littérature ne couvre l'attribution
barre par barre.</li>
<li><b>Le chiffre d'OI publié n'est pas toujours exact.</b> Sur certaines plateformes il viole
l'identité comptable tous les jours. Notre source (Binance) n'est pas la pire, mais elle est
concernée — une raison de plus de ne pas faire dire à de petits écarts plus qu'ils ne
valent.</li>
</ol>
""")

# ── 1 · identité comptable ───────────────────────────────────────────────────
_T4 = table(
    ["L'acheteur…", "Le vendeur…", "Effet sur l'OI", "Nom usuel", "Visible dans ΔOI ?"],
    [["ouvre un long", "ouvre un short", "+1 contrat", "ouverture nette", "oui (+)"],
     ["ferme un short", "ferme un long", "−1 contrat", "fermeture nette", "oui (−)"],
     ["ouvre un long", "ferme un long", "0", "transfert du côté long", "<b>non</b>"],
     ["ferme un short", "ouvre un short", "0", "transfert du côté short", "<b>non</b>"]],
    caption="Les quatre transactions possibles sur un contrat à terme. Deux ne bougent pas l'OI.",
    classes=["", "", "num", "", "st"])

sec("identite", "1 · Identité comptable", "L'identité comptable : le socle qui ne dépend d'aucun échantillon", f"""
<p>Tout ce dossier repose sur une définition, pas sur une statistique. L'<b>Open Interest</b> est
le nombre de contrats <b>ouverts</b> à un instant donné. Un contrat est un accord entre deux
parties : il existe <b>un long et un short pour chaque contrat</b>. Toujours. Sans exception.</p>

<div class="callout key">
<p>Première conséquence, à ne jamais perdre de vue : <b>« il y a plus de longs que de shorts »
est une phrase sans signification.</b> En nombre de contrats, c'est exactement 50/50 par
construction. Ce qui peut être déséquilibré, c'est le <i>nombre de comptes</i> (d'où le ratio
long/short), la <i>taille moyenne</i> des positions, le <i>levier</i>, et l'<i>urgence</i> de
chaque côté. Rien de cela n'est dans l'OI.</p>
</div>

<h3>Les quatre transactions, dont deux sont invisibles</h3>
<p>Chaque transaction a un acheteur et un vendeur, et chacun des deux est soit en train
d'<b>ouvrir</b>, soit en train de <b>fermer</b>. Quatre combinaisons, trois effets :</p>
{_T4}
<p>D'où l'identité fondamentale, la seule chose que ΔOI mesure :</p>
<div class="callout">
<p style="text-align:center;font-size:17px;margin:4px 0">
<b>ΔOI = (ouvertures nettes) − (fermetures nettes)</b></p>
<p style="text-align:center;color:var(--ink-2);font-size:14px;margin:0">
Les deux types de transfert n'y figurent pas. Ils sont pourtant du volume, parfois l'essentiel.</p>
</div>

<h3>Combien d'activité l'OI laisse-t-il passer ? La mesure</h3>
<p>Sur l'échantillon, la somme de toutes les variations d'OI barre par barre vaut
<b>{M['somme_doi']} BTC</b>, pour un volume perp échangé de <b>{M['vol_perp']} BTC</b> :
un rapport net/brut de <b>{M['net_brut']}</b>. Autrement dit, <b>pour 100 BTC échangés sur le
perp, 4 seulement se traduisent par une variation nette d'OI</b> ; les 96 autres sont des
positions qui changent de mains.</p>
<p>La même chose vue de l'intérieur d'une barre : en découpant chaque barre H1 en segments de
5 minutes ({M['dec_n']} barres complètes, du {M['dec_from']} au {M['dec_to']}), le net d'une
barre ne vaut en médiane que <b>{M['dec_ratio']} du mouvement brut</b> qu'elle contient. Et
surtout :</p>
<ul>
<li><b>{M['dec_up']} des barres dont l'OI monte</b> contiennent au moins un segment de 5 min où
l'OI <i>baisse</i> (médiane : {M['dec_up_med']} segments sur 12).</li>
<li><b>{M['dec_dn']} des barres dont l'OI baisse</b> contiennent au moins un segment où l'OI
<i>monte</i> (médiane : {M['dec_dn_med']} sur 12).</li>
</ul>
<p>Un ΔOI de barre n'est donc jamais « le flux de la barre » : c'est le <b>solde</b> de flux
opposés qui se sont neutralisés en grande partie. Exemple réel — la barre H1 du
{M['ex_ts']} ({M['ex_px']}, volume perp {M['ex_rvol']}) affiche un net de
<b>{M['ex_net']} BTC</b> pour <b>{M['ex_gross']} BTC</b> de mouvement brut interne :</p>
<figure>
<figcaption>Variation d'OI par segment de 5 minutes dans une barre H1 dont le net est
quasi nul. Le signe est porté par la position par rapport à la ligne zéro et par le chiffre,
pas seulement par la couleur.</figcaption>
{fig_segments()}
</figure>
<div class="callout">
<p><b>Lecture.</b> Le net (+13) est 45 fois plus petit que le brut (590). Si l'on ne regarde que
le net, « il ne s'est rien passé ». En réalité l'OI a bougé dans les deux sens neuf fois en une
heure, avec un dernier segment de +150 BTC qui, lui, est une vraie prise de position.</p>
</div>
""")

# ── 2 · les deux questions ───────────────────────────────────────────────────
sec("questions", "2 · Les deux questions", "Les deux questions de départ, répondues précisément", f"""
<h3>« Si des longs ouvrent en masse mais que des shorts ferment, l'OI est neutre ?
L'intentionnalité est donc cachée ? »</h3>
<p><b>Oui — et le mécanisme exact mérite d'être énoncé, parce qu'il est un cran plus subtil que
la formulation ne le laisse croire.</b></p>
<p>Un long qui <i>ouvre</i> est un <b>acheteur</b>. Un short qui <i>ferme</i> est aussi un
<b>acheteur</b> (il rachète pour se déboucler). Deux acheteurs ne peuvent pas se traiter l'un
avec l'autre : chacun a besoin de son propre vendeur. Donc le scénario décrit implique
<b>quatre flux simultanés</b>, pas deux :</p>
<ul>
<li>les <b>longs neufs</b> (acheteurs ouvrants) sont servis par des <b>shorts neufs</b>
(vendeurs ouvrants) → OI <b>+</b> ;</li>
<li>les <b>shorts sortants</b> (acheteurs fermants) sont servis par des <b>longs sortants</b>
(vendeurs fermants) → OI <b>−</b>.</li>
</ul>
<p>Si ces deux volumes s'équilibrent, <b>ΔOI = 0</b>. Et pourtant le livre d'ordres a été
intégralement renouvelé : le côté long a changé de propriétaire, le côté short aussi. Le
positionnement est <i>nouveau</i>, avec des prix d'entrée nouveaux donc des niveaux de
liquidation nouveaux — et l'OI affiche « rien ».</p>
<div class="callout key">
<p><b>Donc oui, l'intentionnalité est masquée — mais pas de façon aléatoire.</b> Ce qui est perdu
est précisément la <b>rotation</b> : qui a remplacé qui. Ce qui n'est pas perdu, c'est le
<b>stock</b> : combien de contrats restent ouverts. L'OI est un bon compteur de stock et un
mauvais compteur de flux. Toute lecture qui le traite comme un flux est exposée.</p>
</div>
<h4>Ce que ça coûte en pratique</h4>
<p>{M['flat_part']} des barres H1 ont un OI net plat (|ΔOI| ≤ 0,10 %), et ces barres portent
<b>{M['flat_vol']} du volume perp</b> de la période. Le cas vraiment piégeux — <b>gros volume
et OI plat</b> — représente {M['flat_hivol']} des barres ({M['flat_hivol_n']} barres sur
2 008) : rare, mais c'est là que l'erreur de lecture est la plus coûteuse, parce que le net dit
« calme » pendant qu'il se passe quelque chose. Le garde-fou est gratuit : <b>toujours lire le
volume avant l'OI</b> — ce que la hiérarchie volume → OI → tierces impose déjà.</p>

<h3>« Si l'OI monte, ça veut dire que des longs ouvrent, mais aussi des shorts ? »</h3>
<p><b>Oui, exactement, et c'est une certitude comptable, pas une interprétation.</b> Un contrat
ne peut naître que si un acheteur ouvrant trouve un vendeur ouvrant. <b>+1 000 contrats d'OI
signifie : 1 000 longs neufs et 1 000 shorts neufs.</b></p>
<p>C'est pour cela que la phrase « l'OI monte, la demande entre » est une faute de
raisonnement et non une approximation : elle décrit la moitié d'un événement symétrique en
oubliant que l'autre moitié existe, et qu'elle est exactement de même taille.</p>
<p>Ce qui reste à trancher, et qui n'est <b>jamais</b> dans l'OI :</p>
<ul>
<li><b>Qui a été à l'initiative</b> (qui a pris le marché, qui a posé un ordre limite) →
c'est le <b>delta</b> qui le dit, pas l'OI ;</li>
<li><b>Qui est fragile</b> (levier, prix d'entrée, coût de portage) → funding, carte de
liquidations, niveau d'OI ;</li>
<li><b>Où</b> cela s'est produit → la structure (borne de plage, cadre top-down). Un OI qui
monte à la résistance d'un <i>downtrend</i> et un OI qui monte sur un spring sont deux
événements opposés avec la même donnée d'OI.</li>
</ul>
<div class="callout">
<p><b>La formulation juste, à réutiliser telle quelle :</b> « l'OI gagne 1 633 contrats :
des longs neufs et des shorts neufs se sont positionnés en nombre égal ; le delta perp
(+2 880) dit que l'<i>acheteur</i> était à l'initiative ; reste à savoir lequel des deux
camps est piégé, ce que seul le comportement du prix à cette borne dira. »</p>
<p>Noter l'ordre des attributions : c'est le <b>delta</b> qui désigne l'agresseur, jamais le
sens du prix sur la barre. Un prix qui monte parce que l'offre passive s'est retirée monte
sans acheteur agressif — c'est le cas <i>no-demand</i>, et il est fréquent. Écrire « le prix
monte donc l'acheteur agresse » est un raccourci qui marche souvent et qui, justement pour
cette raison, passe inaperçu quand il est faux.</p>
</div>
""")


# ── 3 · ce que dit la théorie ────────────────────────────────────────────────
_TREGLES = table(
    ["Règle traditionnelle (volume + OI)", "Verdict du marché", "Ce que la règle suppose"],
    [["prix en hausse, volume <b>et</b> OI en hausse", "marché fort",
      "l'avance est financée par de l'argent neuf, pas par des sorties"],
     ["prix en hausse, volume et OI en repli", "marché faible",
      "l'avance n'est qu'un débouclage : rien de neuf ne la porte"],
     ["prix en baisse, volume et OI en hausse", "marché faible",
      "la baisse est financée par des positions neuves vendeuses"],
     ["prix en baisse, volume et OI en repli", "marché fort",
      "la baisse n'est qu'une liquidation qui s'épuise"]],
    caption="Les « règles traditionnelles » telles que les énoncent encore les centres de "
            "formation des courtiers (StoneX / FutureSource). Noter qu'elles qualifient une "
            "TENDANCE sur données quotidiennes — elles ne prévoient pas une barre.",
    classes=["", "st", ""])

_TACAD = table(
    ["Travail", "Ce qui est établi", "Portée exacte", "Ce que ça n'autorise pas"],
    [["<b>Hong &amp; Yogo (2012)</b><br><i>Journal of Financial Economics</i> 105(3), 473-490",
      "Le taux de croissance de l'OI prédit les rendements des matières premières, des "
      "obligations et les mouvements du taux court, « même après contrôle des autres "
      "prédicteurs connus ». Coefficient 0,73, t = 2,50 : +1 σ d'OI ⇒ +0,73 % de rendement "
      "mensuel attendu ; le R² passe de 2,58 % à 4,96 %.",
      "OI en <b>dollars</b>, <b>agrégé</b> sur quatre secteurs, en <b>taux de croissance</b> "
      "(et non en niveau — explicitement, « parce qu'il existe une tendance stochastique »), "
      "<b>lissé par une moyenne géométrique sur 12 mois</b> parce que le taux mensuel est "
      "bruité. Horizon : le <b>mois</b>. Échantillon 1965-2008.",
      "En déduire quoi que ce soit sur une barre. L'objet mesuré est une variable "
      "macro-financière lissée sur un an, pas un flux intrabougie."],
     ["<b>Bessembinder &amp; Seguin (1993)</b><br><i>JFQA</i> 28(1), 21-39",
      "L'OI y sert de mesure de la <b>profondeur</b> du marché, et un OI élevé <b>réduit</b> "
      "la volatilité (relation négative, retrouvée ensuite par Fung &amp; Patterson 2001 et "
      "Floros &amp; Salvador 2016).",
      "Futures de matières premières et de change, où l'OI est majoritairement porté par des "
      "<b>couvertures</b>.",
      "Transposer la relation aux perps crypto : nous y mesurons l'inverse (§5)."],
     ["<b>Littérature crypto</b> (études de prédictibilité des rendements BTC)",
      "L'OI apparaît comme prédicteur parmi d'autres (avec le funding) dans des études de "
      "rendements <b>quotidiens</b> à changement de régime ; et la prédictibilité des "
      "cryptos est globalement <b>plus faible</b> que celle des classes d'actifs "
      "traditionnelles (Bianchi, Guidolin &amp; Pedio, 2022).",
      "Horizon quotidien et au-delà, en régression multifactorielle.",
      "Une lecture barre par barre : aucune de ces études ne la couvre."],
     ["<b>Giagkiozis &amp; Said (2024)</b><br><i>Ledger</i> 9, 1-15",
      "L'OI des perps BTC est « systématiquement mal rapporté par certaines des plus grandes "
      "plateformes de dérivés », à des degrés variables. Sur une plateforme, l'OI est faux "
      "« tous les jours, presque toutes les heures, et sur plus de 70 % des sous-périodes "
      "d'une minute ».",
      "Test d'identité comptable sur 7 plateformes et 12 marchés, données tick par tick, "
      "janvier 2023 et juillet-septembre 2023.",
      "Traiter l'OI d'une plateforme comme une mesure exacte. Il est bruité <b>à la source</b>, "
      "en plus de l'être par le net."]],
    caption="Ce que la recherche établit réellement, et à quelle échelle. La colonne « portée » "
            "est la plus importante : c'est elle qui décide si un résultat s'applique à notre usage.",
    classes=["", "", "", ""])

sec("theorie", "3 · Ce que dit la théorie",
    "Ce que dit la théorie : origine des règles, et ce que la recherche établit vraiment", f"""
<p class="lede">La littérature n'est pas en désaccord avec les mesures du dossier. Elle parle
d'un <b>autre objet</b>, à une <b>autre échelle</b>. Confondre les deux est la source la plus
fréquente de sur-interprétation — et elle est d'autant plus tenace qu'on peut invoquer une
référence académique pour la justifier.</p>

<h3>D'où viennent les règles — et pour quelle donnée elles ont été écrites</h3>
<p>L'Open Interest est un objet des <b>marchés à terme</b>. L'appareil de Wyckoff, lui, est
antérieur et porte sur les actions : il est bâti sur le couple <b>prix + volume</b>, sans OI.
Les règles d'interprétation de l'OI sont une greffe venue de la tradition des futures sur
matières premières, formalisée dans les manuels d'analyse technique des futures que les
centres de formation des courtiers citent encore : Kaufman (1978), Murphy,
<i>Technical Analysis of the Futures Markets</i> (1986), LeBeau &amp; Lucas (1992).</p>
<div class="callout key">
<h4>Le point que presque personne ne mentionne</h4>
<p><b>Tout ce corpus a été écrit pour une donnée quotidienne, publiée avec un jour de
retard.</b> La même source qui énonce les règles précise que l'OI « n'est pas applicable aux
graphiques intraday », et que « les chiffres de volume et d'open interest ont toujours un jour
de retard sur le prix » — on ne connaît l'OI du lundi que le mardi vers midi.</p>
<p>Le perp crypto, lui, diffuse l'OI en continu, à la seconde. Appliquer à une bougie de
15 minutes un corpus conçu pour une barre quotidienne connue le lendemain, <b>ce n'est pas
l'appliquer plus finement : c'est changer d'objet</b>. Les règles qualifiaient la santé d'une
<i>tendance</i> sur plusieurs séances ; on leur fait dire la nature d'une <i>bougie</i>.
C'est l'origine mécanique de la majorité des sur-interprétations — y compris des nôtres.</p>
</div>

<h3>Les règles canoniques, telles qu'elles sont réellement écrites</h3>
{_TREGLES}
<p>Deux remarques, qui comptent plus que les règles elles-mêmes.</p>
<ul>
<li><b>La source canonique se désavoue à moitié.</b> Elle écrit que le couple volume/OI
« n'a pas de règles de trading simples et directes », qu'il « soulève beaucoup de questions
mais apporte peu de réponses simples », et reconnaît qu'au premier regard « ces règles
semblent en conflit ». Elle précise que l'intérêt est surtout dans les <b>écarts</b> au
comportement attendu — c'est-à-dire dans la <b>divergence</b>, exactement comme en VSA.</li>
<li><b>Et elle dit elle-même ce que l'OI mesure seul</b> : employé isolément, il « ne montre
que la liquidité d'un contrat ou d'un marché ». C'est, mot pour mot, la conclusion à laquelle
nos mesures arrivent par un autre chemin (§5) : l'OI est un indicateur de <b>profondeur et de
potentiel</b>, pas de direction.</li>
</ul>
<div class="callout">
<p><b>Un mot sur la table « prix × OI » en quatre cases</b> (prix↑/OI↑ = longs neufs,
prix↑/OI↓ = sorties de shorts, prix↓/OI↓ = liquidation de longs, prix↓/OI↑ = shorts neufs).
Elle circule partout dans la littérature de courtage et dans les contenus crypto. Nous
n'avons <b>pas trouvé de source primaire</b> qui la formule ainsi sous la plume des auteurs
auxquels on l'attribue d'ordinaire : les pages qui la reprennent sont des blogs de courtiers
et de plateformes. À traiter comme du <b>folklore consolidé</b>, pas comme une citation.
Sa <i>première moitié</i> est de toute façon vraie par identité comptable (§1) ; c'est la
conclusion directionnelle qu'on y accroche qui n'a aucune source.</p>
</div>

<h3>Ce que la recherche académique établit — et à quelle échelle</h3>
{_TACAD}

<h4>Hong &amp; Yogo, lu correctement</h4>
<p>C'est le résultat le plus favorable à l'OI, et il vaut la peine d'être compris exactement,
parce qu'il est souvent cité pour justifier des lectures qu'il ne couvre pas. Leur argument
de départ : « l'open interest pourrait être plus informatif que les prix à terme en présence
d'une demande de couverture et d'une capacité limitée d'absorption du risque ». Le mécanisme
qu'ils proposent n'est pas une histoire de flux d'ordres mais une <b>sous-réaction des prix à
l'information</b> : la croissance de l'OI « signale sans ambiguïté une bonne nouvelle sur
l'économie », là où les rendements passés ne le font pas, puisque le signe de leur
autocorrélation dépend de la demande de couverture. Les mouvements d'OI sont, chez eux,
<b>fortement pro-cycliques</b>.</p>
<div class="callout key">
<p><b>Autrement dit : l'OI prédit, mais comme variable de cycle économique, agrégée sur un
marché entier, lissée sur douze mois, à horizon mensuel, pour un R² d'environ 5 %.</b>
Notre mesure — aucun effet directionnel sur une barre H1 de BTC — ne contredit rien de tout
cela. Ce ne sont pas le même objet, pas la même échelle, pas le même mécanisme. La seule
erreur serait d'invoquer l'un pour autoriser l'autre.</p>
</div>

<h4>Bessembinder &amp; Seguin, et pourquoi la crypto inverse le signe</h4>
<p>Sur les futures traditionnels, un OI élevé est associé à <b>moins</b> de volatilité : l'OI
y mesure la profondeur apportée par les couvertures. Nous mesurons l'inverse sur BTC (§5) :
un OI élevé précède une amplitude plus large et trois fois plus de liquidations.</p>
<p>Ce n'est pas une contradiction, et l'explication la plus simple est une <b>différence de
composition</b> : sur les matières premières, l'OI est largement porté par des hedgers — des
positions adossées à un besoin physique, que le prix ne peut pas forcer à sortir. Sur les
perps crypto, il est largement porté par du <b>levier spéculatif liquidable</b>. Le même
chiffre mesure de la profondeur dans un cas et de la fragilité dans l'autre.</p>
<p><b>Cette explication est une hypothèse de notre part</b>, cohérente avec les deux jeux de
résultats mais non testée ici : il faudrait décomposer l'OI par type de participant, ce que
les données crypto ne permettent pas. Ce qu'il faut en retenir opérationnellement est plus
sobre et plus sûr : <b>ne jamais transposer une régularité d'OI d'un marché à l'autre sans
se demander qui porte les positions.</b></p>

<h3>Et un étage en dessous : la donnée elle-même est suspecte</h3>
<p>Tout ce qui précède suppose que le chiffre d'OI publié est juste. Il ne l'est pas toujours,
et le test qui le montre est le même que celui du §1 — une identité comptable.
Giagkiozis &amp; Said partent de l'évidence suivante : <b>sur un intervalle donné, la variation
absolue d'OI ne peut pas dépasser le volume échangé</b> (chaque contrat créé ou détruit exige
une transaction). Tout excédent est une incohérence que la plateforme ne peut pas expliquer.
Appliqué tick par tick à 7 plateformes et 12 marchés, sur janvier 2023 puis
juillet-septembre 2023 :</p>
<ul>
<li>sur une grande plateforme, l'incohérence apparaît sur <b>100 % des journées</b>,
98,5 à 99,8 % des heures et plus de 70 % des minutes, pour des dizaines de milliards de
dollars de volume manquant ;</li>
<li><b>Binance</b> — notre source — n'est pas dans le pire groupe, mais les auteurs y relèvent
des écarts à partir de leur seconde fenêtre, et une probabilité d'incohérence à la minute de
l'ordre de 40 % sur un de ses marchés ;</li>
<li>les plateformes les plus cohérentes de l'étude (Kraken, HTX) tombent à 4 à 12 % ;</li>
<li>les auteurs ne peuvent pas trancher si c'est l'OI ou le volume qui est faux — « les deux »
étant le plus probable — et évoquent la possibilité que des liquidations soient retardées,
voire <b>jamais publiées</b>, « un nombre élevé de liquidations pouvant alarmer les
participants ».</li>
</ul>
<div class="callout key">
<p>Deux conséquences directes, et elles sont inconfortables.</p>
<p><b>Pour nos chiffres :</b> l'OI que nous lisons vient de Binance. Les mesures de ce dossier
sont donc affectées d'une erreur de mesure à la source, en plus de toutes les limites du §13.
Cela ne remet pas en cause les conclusions <i>négatives</i> (du bruit supplémentaire ne crée
pas un effet directionnel qui n'existe pas — il rendrait plutôt plus difficile d'en détecter
un), mais cela affaiblit les conclusions <i>positives</i>, en particulier l'ampleur exacte de
l'effet du niveau d'OI (§5).</p>
<p><b>Pour la lecture en séance :</b> les auteurs notent que des plateformes « pourraient
générer de faux signaux en modulant artificiellement l'open interest », et que ce serait
« quasi impossible à prouver ». Leur remarque la plus utile est pourtant ailleurs : au sujet
de l'heuristique prix/OI, ils écrivent que « sa validité importe moins que le fait que les
participants y prêtent attention ». C'est exactement le bon cadre — une partie de ce que
l'OI « dit » est un <b>fait social</b> sur ce que les autres croient qu'il dit, pas une
mesure de la réalité du positionnement.</p>
</div>

<h3>Ce que la théorie autorise, au total</h3>
<ul>
<li><b>Elle autorise</b> : lire l'OI comme une mesure de <b>profondeur, d'engagement et de
potentiel</b> ; lui demander de <b>qualifier la santé d'une tendance</b> sur plusieurs
séances ; chercher la <b>divergence</b> entre comportement attendu et observé.</li>
<li><b>Elle n'autorise pas</b> : une conclusion directionnelle tirée d'une barre ; la
transposition d'un marché à l'autre ; et l'oubli que la donnée elle-même est bruitée au
niveau de la plateforme.</li>
<li><b>Elle ne dit rien</b> sur l'attribution barre par barre — qui est pourtant l'usage que
nous en faisons en analyse de séquence. Cet usage n'est pas illégitime, mais il est
<b>hors du domaine couvert par la littérature</b> : il repose sur l'identité comptable (§1),
qui le borne strictement, et sur rien d'autre. D'où la prudence de rédaction imposée au
§9.</li>
</ul>
""")

# ── 4 · conclure / ne pas conclure ───────────────────────────────────────────
_TSTATUT = table(
    ["Affirmation", "Statut", "Pourquoi"],
    [["ΔOI = ouvertures nettes moins fermetures nettes", "CERTAIN",
      "Définition. Indépendant de tout échantillon."],
     ["OI en hausse ⇒ des longs <i>et</i> des shorts se sont ouverts, en nombre égal", "CERTAIN",
      "Un contrat ne naît qu'appairé."],
     ["OI en baisse ⇒ moins de contrats ouverts, donc moins de collatéral exposé", "CERTAIN",
      "Le marché se désendette, quelle qu'en soit la raison."],
     ["OI plat ⇒ aucun engagement <i>net</i> nouveau à ce prix", "CERTAIN",
      "Mais dit zéro sur le brut : vérifier le volume."],
     ["OI plat ⇒ il ne s'est rien passé", "FAUX",
      f"{M['flat_part']} des barres sont plates et portent {M['flat_vol']} du volume."],
     ["Les liquidations font monter l'OI", "FAUX",
      "Une liquidation est une fermeture forcée : elle fait <i>baisser</i> l'OI, ou rien."],
     ["Il y a plus de longs que de shorts", "SANS SENS",
      "50/50 en contrats par construction. Parler de comptes ou de levier, pas de nombre."],
     ["OI en hausse ⇒ la demande entre, c'est haussier", "INTERDIT",
      "Confond une identité symétrique avec un déséquilibre."],
     ["OI en baisse ⇒ baissier (ou haussier)", "INTERDIT",
      "Un désendettement n'a pas de signe directionnel."],
     ["Prix en hausse + OI en baisse ⇒ des shorts sortent ou sont liquidés", "PROBABLE",
      "Juste, mais incomplet : des longs prennent aussi leurs profits en face. Les liquidations "
      "disent si c'est forcé."],
     ["L'état de l'OI permet d'anticiper la direction", "RÉFUTÉ",
      "27 tests, aucun effet qui tienne d'un horizon à l'autre (table ci-dessous)."],
     ["Un OI élevé rend les mouvements plus amples", "MESURÉ, NON PROUVÉ",
      "Signe constant et mécanisme comptable, mais hors seuil de 95 % sur 84 jours (§5)."]],
    caption="Ce que l'OI autorise, ce qu'il interdit. Les quatre premières lignes ne peuvent pas "
            "être fausses ; les dernières dépendent de la mesure.",
    classes=["", "st", ""])

_TDIR = table(
    ["État de l'OI", "Horizon", "Écart à la dérive", "IC 95 %", "Effet"],
    [[a, b, c, d, e] for a, b, c, d, e in DIRECTION],
    caption="Rendement futur moyen de chaque état d'OI, exprimé en écart à la dérive de la "
            "période (−0,10 % à 4 h, −0,30 % à 12 h, −0,54 % à 24 h). IC 95 % par bootstrap "
            "par blocs, obligatoire ici parce que les fenêtres futures se chevauchent.",
    classes=["", "num", "num", "num", "st"])

sec("conclure", "4 · Conclure ou non", "Ce que l'OI permet de conclure, ce qu'il interdit", f"""
{_TSTATUT}

<h3>La preuve que l'OI ne donne pas la direction</h3>
<p>Un piège méthodologique d'abord : sur ces 84 jours, BTC a dérivé de <b>−0,54 % par 24 h</b>
en moyenne. Toute moyenne de rendement futur y paraît baissière — ce n'est pas un signal, c'est
la dérive. Les écarts ci-dessous sont donc exprimés <b>par rapport à cette dérive</b>, et
assortis d'un intervalle de confiance calculé par blocs (les fenêtres futures se chevauchent :
un bootstrap naïf donnerait des intervalles faussement étroits).</p>
{_TDIR}
<div class="callout key">
<h4>Comment lire ce tableau</h4>
<p>Quatre cellules sur 27 ont un intervalle qui exclut zéro — mais <b>de justesse, et sans
cohérence</b> : « OI en hausse » serait légèrement haussier à 4 h (+0,06 %) et nul à 12 h et
24 h ; « OI plat » serait légèrement haussier à 24 h et nul à 4 h. Avec 27 tests au seuil de
5 %, on attend environ 1,4 faux positif par pur hasard. Et l'ordre de grandeur achève la
démonstration : <b>+0,06 % quand l'écart-type horaire est de 0,54 %</b>, soit un neuvième du
bruit d'une seule barre, et moins que les frais.</p>
<p><b>Conclusion : il n'y a pas d'effet directionnel exploitable dans l'état de l'OI.</b>
Ni dans son signe, ni dans son intensité (top 10 %), ni croisé avec le signe du prix. C'est le
résultat le plus robuste du dossier, et c'est un résultat <i>négatif</i> — ce qui le rend
d'autant plus utile : il ferme une porte.</p>
</div>

<h3>Les quatre combinaisons prix × OI, énoncées correctement</h3>
<p>La règle de rédaction : <b>toujours énoncer les deux côtés</b>, puis <b>nommer explicitement
ce qui reste à trancher</b>. La colonne « reste à trancher » n'est pas un aveu de faiblesse,
c'est le contenu informatif de l'observation.</p>
<div class="quad">
<div><h5>Prix en hausse + OI en hausse</h5>
<p><b>Juste :</b> des longs neufs et des shorts neufs se sont ouverts en nombre égal, et le
prix a monté sur la barre.</p>
<span class="lbl">Fautif</span><p>« La demande entre, c'est haussier. »</p>
<span class="lbl">Reste à trancher</span><p>Qui était à l'initiative — le <b>delta</b> le
dit, pas la hausse du prix (une hausse peut venir d'une offre passive qui se retire : c'est le
cas <i>no-demand</i>). Puis lequel des deux camps est piégé — le lieu et la tenue du prix.</p></div>

<div><h5>Prix en hausse + OI en baisse</h5>
<p><b>Juste :</b> des positions se ferment des deux côtés — des shorts sortent ou sont liquidés
(acheteurs), face à des longs qui prennent leurs profits (vendeurs). Aucun engagement neuf ne
porte la hausse.</p>
<span class="lbl">Fautif</span><p>« Les shorts rachètent » (vocabulaire proscrit), ou
« jump across the creek ».</p>
<span class="lbl">Reste à trancher</span><p>Sorties volontaires ou liquidations forcées : les
liquidations tranchent. Dans les deux cas le carburant s'épuise avec les shorts.</p></div>

<div><h5>Prix en baisse + OI en hausse</h5>
<p><b>Juste :</b> des shorts neufs et des longs neufs se sont ouverts en nombre égal, et le
prix a baissé sur la barre.</p>
<span class="lbl">Fautif</span><p>« Les longs sont piégés » — c'est l'hypothèse la plus
probable, pas une lecture de l'OI. Et « le prix baisse donc le vendeur agresse » reste à
vérifier au delta : une baisse peut venir d'une demande passive qui se retire.</p>
<span class="lbl">Reste à trancher</span><p>Qui agresse (delta), puis qui perd : ratio
long/short, funding et liquidations ultérieures le disent. Le ratio compte des comptes, pas
des montants.</p></div>

<div><h5>Prix en baisse + OI en baisse</h5>
<p><b>Juste :</b> désendettement — des longs ferment ou sont liquidés (vendeurs), face à des
shorts qui prennent leurs profits (acheteurs).</p>
<span class="lbl">Fautif</span><p>« Capitulation », employé avant d'avoir vérifié si les
fermetures étaient forcées.</p>
<span class="lbl">Reste à trancher</span><p>Flush forcé ou sortie ordonnée : les liquidations
donnent une borne basse des fermetures forcées, jamais leur total.</p></div>
</div>
""")

# ── 5 · niveau plutôt que variation ──────────────────────────────────────────
_TNIV = table(
    ["Ce qu'on mesure", "Liquidations des 24 h suivantes", "Amplitude des 24 h suivantes",
     "Direction des 24 h suivantes"],
    [["<b>Niveau</b> d'OI (quintile haut)", f"{M['niv_liq_hi']} BTC", M['niv_rng_hi'], M['niv_dir_hi']],
     ["<b>Niveau</b> d'OI (quintile bas)", f"{M['niv_liq_lo']} BTC", M['niv_rng_lo'], M['niv_dir_lo']],
     ["corrélation de rang avec le niveau", M['rho_niv_liq'], M['rho_niv_rng'], M['rho_niv_dir']],
     ["<b>Variation</b> d'OI sur 24 h (quintile haut)", f"{M['var_liq_hi']} BTC", M['var_rng_hi'], "−1,43 %"],
     ["<b>Variation</b> d'OI sur 24 h (quintile bas)", f"{M['var_liq_lo']} BTC", M['var_rng_lo'], "−1,18 %"],
     ["corrélation de rang avec la variation", M['rho_var_liq'], M['rho_var_rng'], M['rho_var_dir']]],
    caption="Le niveau d'OI (rapporté à sa moyenne 14 jours) sépare nettement ; sa variation "
            "sur 24 h ne sépare presque pas. Aucune des deux ne donne la direction.",
    classes=["", "num", "num", "num"])

sec("niveau", "5 · Le niveau, pas la variation",
    "Là où l'OI est réellement informatif : son niveau, pas sa variation", f"""
<p>C'est le point le plus utile du dossier, et il répond directement à la question « un OI qui
monte est-il plus intéressant par ses liquidations potentielles que par l'intentionnalité
qu'il révélerait ? ».</p>
<div class="callout key">
<p><b>Réponse : oui, et plus précisément encore — ce qui compte n'est pas que l'OI
<i>monte</i>, c'est le <i>niveau</i> qu'il atteint.</b> Le niveau est un <b>stock</b>, mesuré
directement et sans ambiguïté : il dit combien de contrats sont ouverts, donc combien de
collatéral est exposé à un appel de marge. La variation, elle, est un flux net mal mesuré
(§1). Le stock est la bonne quantité ; le flux est la mauvaise.</p>
</div>
{_TNIV}
<figure>
<figcaption>Niveau d'OI (rapporté à sa moyenne 14 jours) et ce qui se produit dans les 24 h
qui suivent.</figcaption>
{fig_niveau()}
</figure>
<p>Quand l'OI est dans son quintile haut, les 24 heures suivantes voient en moyenne
<b>{M['niv_liq_hi']} BTC liquidés contre {M['niv_liq_lo']}</b> dans le quintile bas (×3,4), et
une amplitude de <b>{M['niv_rng_hi']} contre {M['niv_rng_lo']}</b> du prix (×1,8). La variation
d'OI, elle, ne produit qu'un écart de {M['var_rng_hi']} contre {M['var_rng_lo']} sur
l'amplitude — cinq fois plus faible.</p>

<h3>Ce qui est prouvé et ce qui ne l'est pas — à lire avant d'en faire une règle</h3>
<ul>
<li><b>L'effet sur l'amplitude passe le test</b> : +2,05 points de range, IC 95 %
{M['niv_rng_ic']}. C'est le <b>seul</b> effet statistiquement significatif de toute l'étude.
Mais il n'est <b>pas stable sur les deux moitiés</b> de la période : nul sur la première
(2,66 % contre 2,60 %), fort sur la seconde (6,71 % contre 4,55 %). Il est donc porté par un
régime, pas établi comme une constante.</li>
<li><b>L'effet sur les liquidations ne passe pas le test</b> : IC 95 % {M['niv_liq_ic']} (en
milliers de BTC), donc compatible avec zéro. En revanche le <b>signe est le même sur les deux
moitiés</b> (526 contre 327, puis 2 358 contre 905), et surtout le mécanisme est une identité :
plus de contrats ouverts, c'est plus de collatéral susceptible d'être appelé. Statut :
<b>indication solide, loi non démontrée</b>.</li>
<li><b>L'effet directionnel apparent est à jeter.</b> Un OI élevé est suivi de −1,80 % contre
−0,06 % — tentant, mais non significatif, et surtout <b>propre à cet échantillon</b> : sur
84 jours de dérive baissière, l'OI a culminé près des sommets locaux. Généraliser serait
confondre un régime avec une loi.</li>
</ul>
<div class="callout">
<p><b>La formule à retenir : l'OI ne dit pas où ça va, il dit combien ça peut faire mal.</b>
Un OI élevé est une <b>condition de violence</b>, dans les deux sens. C'est exactement ce qui
en fait un outil de gestion du risque (taille de position, largeur de stop, probabilité d'être
balayé par une mèche) et non un outil de direction.</p>
<p>Corollaire pratique : « +1 % d'OI depuis un plancher d'OI » et « +1 % d'OI sur un sommet
d'OI » n'ont pas le même sens. Toujours situer la variation dans le niveau.</p>
</div>
""")


# ── 6 · prix et delta ────────────────────────────────────────────────────────
_TMAT = table(
    ["Delta perp", "ΔOI", "Qui frappe le marché", "Ce que ça n'autorise pas"],
    [["positif", "en baisse", "des shorts sortent au marché, ou sont liquidés",
      "en déduire une demande neuve : il n'y en a aucune"],
     ["positif", "en hausse", "des longs neufs agressifs (et des shorts neufs passifs en face)",
      "en déduire que la hausse tiendra : les longs neufs sont aussi du carburant"],
     ["négatif", "en baisse", "des longs sortent au marché, ou sont liquidés",
      "appeler cela une capitulation sans vérifier les liquidations"],
     ["négatif", "en hausse", "des shorts neufs d'initiative (et des longs neufs passifs en face)",
      "en déduire une baisse acquise : les shorts neufs peuvent être squeezés"],
     ["fort", "plat", "rotation : autant de fermetures que d'ouvertures",
      "en déduire <i>combien</i> de positions ont tourné — l'OI plat ne le dit pas "
      "(croiser volume perp, amplitude intra-barre de l'OI, liquidations)"]],
    caption="Le delta perp répare exactement le trou que laisse le net d'OI : il dit quel côté "
            "était à l'initiative. Il ne dit pas qui ouvre.",
    classes=["st", "st", "", ""])

sec("prixdelta", "6 · Prix et delta", "Ce que le prix et le delta ajoutent — et ce qu'ils n'ajoutent pas", f"""
<h3>Trois mesures distinctes, à ne jamais confondre</h3>
<ul>
<li><b>Volume</b> = activité brute. Combien a changé de main. Ne dit rien d'ouvert ou fermé.</li>
<li><b>ΔOI</b> = ouvertures nettes. Dit si l'engagement total augmente ou diminue. Ne dit rien
de qui agresse.</li>
<li><b>Delta</b> (taker buy − taker sell) = agression. Dit quel côté a pris le marché au prix
du carnet. Ne dit rien de qui ouvre ou ferme.</li>
</ul>
<p>Ces trois mesures sont <b>orthogonales</b> : aucune ne se déduit des autres. C'est pourquoi
la hiérarchie volume → OI → tierces n'est pas un rituel mais une décomposition.</p>

<h3>Ce que le PRIX ajoute : il est l'arbitre</h3>
<p>L'OI dit <i>qui est engagé</i> ; le prix dit <i>qui gagne</i>. C'est le prix, et lui seul,
qui tranche ce que l'OI laisse ouvert. À OI en hausse identique :</p>
<ul>
<li>si le prix <b>tient</b> au-dessus de la borne franchie, les longs neufs ont raison et les
shorts neufs deviennent le carburant du mouvement suivant ;</li>
<li>si le prix <b>reclôture dedans</b>, ce sont les longs neufs qui sont piégés. Même donnée
d'OI, conclusion inverse.</li>
</ul>
<p>Le <b>lieu</b> est l'autre moitié de l'arbitrage, et elle est antérieure : un OI qui monte à
la résistance d'une plage en <i>downtrend</i> est une demande qui se fait piéger ; le même OI
qui monte sur un spring est de l'argent neuf du bon côté. L'OI ne contient pas son contexte —
le cadre top-down doit être posé <b>avant</b> de le lire.</p>
<div class="callout key">
<p><b>C'est la règle d'or du couple :</b> l'OI décrit un <i>état de positionnement</i>, le prix
décrit le <i>verdict</i> rendu sur cet état. Lire l'OI sans attendre le verdict du prix, c'est
prendre un pari ; lire le prix en ignorant l'OI, c'est ignorer la violence possible du verdict.</p>
</div>

<h3>Ce que le DELTA ajoute : l'attribution, pas la prévision</h3>
<p>Le delta comble précisément le trou de l'OI : parmi les quatre flux de §1, il dit lequel des
deux camps a pris l'initiative. Croisé avec ΔOI, il produit la seule matrice d'attribution
fiable :</p>
{_TMAT}
<h4>Mais il ne prédit rien — mesuré</h4>
<p>Corrélations du delta normalisé avec le rendement des 4 h / 12 h / 24 h suivantes :
<b>delta spot {M['cor_spot']}</b>, <b>delta perp {M['cor_perp']}</b> (n ≈ 1 920). Toutes
inférieures à 0,06 en valeur absolue, c'est-à-dire indiscernables de zéro en pratique.</p>
<div class="callout">
<p><b>Donc le delta est un outil de lecture du passé immédiat, pas d'anticipation.</b> Sa valeur
est de rendre une phrase <i>juste</i> (« la poussée est portée par des sorties de shorts
agressives »), pas de dire ce qui suit. C'est exactement l'usage que lui donne le VSA :
qualifier l'effort, pas prédire le résultat.</p>
</div>

<h3>La limite structurelle : le système reste sous-déterminé</h3>
<p>Il vaut la peine de la poser formellement, parce qu'elle explique pourquoi aucune
combinaison d'indicateurs ne fermera jamais la question. Quatre inconnues (les quatre types de
transaction de §1), et seulement deux équations :</p>
<ul>
<li>volume = somme des quatre ;</li>
<li>ΔOI = ouvertures nettes − fermetures nettes.</li>
</ul>
<p>Le delta n'ajoute <b>pas</b> une troisième équation : il découpe les quatre types selon une
dimension différente (qui était preneur), orthogonale. Les liquidations n'ajoutent qu'une
<b>inégalité</b> (une borne basse des fermetures forcées). Il reste donc <b>deux degrés de
liberté indéterminés, définitivement</b>.</p>
<div class="callout key">
<p><b>Conséquence à accepter une fois pour toutes : l'indécidabilité d'une partie des barres
n'est pas un manque de données, c'est une propriété du marché.</b> Chercher plus
d'indicateurs pour la lever produit du bruit et du biais de confirmation, pas de
l'information. La bonne réponse est d'écrire « indécidable » et de s'appuyer sur le prix.</p>
</div>
""")

# ── 7 · spot ou futures ──────────────────────────────────────────────────────
sec("spotperp", "7 · Spot ou futures", "L'intentionnalité est-elle plus révélée par le spot que par les futures ?", f"""
<p>La réponse courte : <b>non, pas au sens d'une meilleure prévision — mais les deux ne disent
pas la même chose, et la division du travail est nette.</b></p>

<h3>Ce que le spot a de supérieur</h3>
<ul>
<li><b>Non liquidable.</b> Un achat spot est réglé : personne ne peut l'en faire sortir de
force. L'engagement ne peut pas être annulé par le prix lui-même. C'est la différence
qualitative majeure.</li>
<li><b>Sans coût de portage</b> : pas de funding à payer, donc pas d'horloge qui tourne contre
la position. Une position spot peut attendre ; une position perp paie pour attendre.</li>
<li><b>Il retire réellement de l'offre</b> du flottant, là où un long perp n'en retire aucune.</li>
</ul>

<h3>Ce qui plafonne le spot</h3>
<ul>
<li><b>Il ne porte aucun OI</b> : on ne peut pas mesurer le stock d'engagement spot. On voit
passer le flux, jamais la position.</li>
<li><b>Il est contaminé.</b> Un achat spot peut être un investisseur, mais aussi un
<b>arbitrage</b> (achat spot + short perp quand le funding est positif) qui est directionnellement
<i>neutre</i> tout en faisant monter l'OI perp, ou de la tenue de marché, ou un mouvement
inter-plateformes. Nos données ne les séparent pas.</li>
<li><b>Il est mal couvert</b> : notre delta spot ne voit que le spot Binance, soit environ 20 %
du volume BTC. Le delta perp en couvre ~80 %.</li>
<li><b>Il n'est pas le lieu de la formation du prix intrabougie</b> : le prix marginal est fait
là où est le levier et la vitesse, c'est-à-dire sur le perp.</li>
</ul>

<h3>La mesure</h3>
<p>Les deux deltas sont corrélés entre eux à <b>{M['cor_sp_pp']}</b> — ils partagent beaucoup,
mais 70 % de leur variance est spécifique, d'où les désaccords (cf. le cas du 21/11 en §12).
Face au rendement futur, <b>aucun des deux ne porte d'information</b> (|r| ≤ 0,06, §6).</p>
<p>Test plus direct de la doctrine « une hausse menée par le spot est plus durable » : en isolant
les hausses menées par le spot (n = 110) et celles menées par le perp (n = 126), l'écart de
continuation à 12 h est de −0,01 % et +0,10 % respectivement — <b>aucune séparation</b>, les
intervalles de confiance se recouvrant largement.</p>
<div class="callout key">
<p><b>Verdict honnête : la supériorité du spot est un argument de mécanisme, pas un avantage
mesuré.</b> Sur 84 jours en H1, « mené par le spot » ne prédit pas mieux que « mené par le
perp ». À conserver comme <i>qualification</i> (un mouvement spot ne peut pas être annulé par
une liquidation, donc il ne se rétracte pas pour des raisons mécaniques), pas comme signal de
durée.</p>
</div>
<div class="callout">
<h4>Et l'intentionnalité, alors ?</h4>
<p>Elle n'est révélée par <b>aucun</b> des deux, et c'est le fond de la question. Une intention
— « quelqu'un veut que le prix aille là » — n'est pas un agrégat de flux : elle ne devient
visible que dans une <b>divergence entre effort et résultat</b>. Beaucoup d'effort agressif pour
peu de résultat, c'est quelqu'un en face. C'est la lecture VSA, et elle se fait sur le couple
volume/prix, l'OI et le delta ne servant qu'à <b>nommer</b> les acteurs de la divergence une
fois qu'elle est repérée.</p>
<p>Division du travail à retenir : <b>le spot dit la qualité de l'engagement, le perp dit sa
quantité et sa fragilité, le prix dit le verdict, et l'intention ne se lit que dans l'écart
entre l'effort fourni et le résultat obtenu.</b></p>
</div>
""")


# ── 8 · l'OI plat sur un test ────────────────────────────────────────────────
_TTESTS = table(
    ["Borne testée", "État de l'OI", "n", "Rendement médian 12 h", "Part positive",
     "Liquidations sur la barre", "Volume perp"],
    [[a, b, str(c), d, e, f"{f} BTC", g] for a, b, c, d, e, f, g in TESTS],
    caption="Barres à volume sec (≤ 0,8× la moyenne) dont l'extrême touche le plus-bas ou le "
            "plus-haut des 20 barres précédentes, réparties par état de l'OI.",
    classes=["", "st", "num", "num", "num", "num", "num"])

_TTERC = table(
    ["Timeframe", "« plat » (1ᵉʳ tercile)", "médiane", "« engagement net franc » (3ᵉ tercile)"],
    [[a, f"≤ {b}", c, f"≥ {d}"] for a, b, c, d in TERCILES],
    caption="|ΔOI| par barre, en %. Le seuil de platitude doit être celui de la TF analysée : "
            "0,10 % est plat en H1, c'est un engagement franc en 15 m.",
    classes=["", "num", "num", "num"])

sec("testplat", "8 · L'OI plat sur un test",
    "« Sur un test, on veut un OI plat » : ce que ça veut dire exactement", f"""
<p>La phrase est juste, mais elle est souvent comprise comme une prévision. Elle n'en est pas
une. Voici son contenu exact.</p>
<div class="callout key">
<p><b>Un test, par définition, est un non-événement d'engagement.</b> Le prix revient sur un
niveau qui a déjà produit un climax, et la question posée est : <i>l'offre (ou la demande) qui
a créé ce climax est-elle encore là ?</i> La réponse souhaitée est « non, elle est épuisée ».
Et la signature d'un épuisement, c'est que <b>personne ne juge utile d'ouvrir ni de fermer quoi
que ce soit à ce prix</b> : volume sec, spread étroit, <b>et OI plat</b>. L'OI plat est le
troisième membre de la même famille que le volume sec — pas un indicateur séparé.</p>
</div>

<h3>Les trois cas, et ce que chacun signifie</h3>
<ul>
<li><b>OI plat</b> — aucun engagement net neuf à ce niveau. Le niveau n'attire plus de
positionnement : le déséquilibre précédent est <i>absent</i>, pas <i>vaincu</i>. L'étiquette
« test » est cohérente.</li>
<li><b>OI en hausse</b> — le niveau a bel et bien attiré de l'engagement neuf. Ce n'est plus un
test, c'est une <b>prise de position à une borne connue</b>. Dans un <i>downtrend</i>, à la
résistance, c'est la signature de la redistribution : de la demande qui vient se faire piéger.
L'étiquette « test » doit être refusée.</li>
<li><b>OI en baisse</b> — le débouclage est <i>encore en cours</i>. La purge n'est pas finie,
le niveau n'est pas encore « calme ». Un test pendant un désendettement actif est prématuré :
c'est la queue du mouvement précédent, pas un test de la nouvelle borne.</li>
</ul>
<p>Autrement dit, la fonction logique de « OI plat » est de <b>pouvoir refuser l'étiquette</b>,
pas de prédire la suite. C'est un critère de <b>cohérence interne</b>, au même titre que
« un AR à fort volume n'est pas un AR ».</p>

<h3>Ce que la mesure confirme — et ce qu'elle ne confirme pas</h3>
{_TTESTS}
<ul>
<li><b>La cohérence interne est vérifiée.</b> Les barres de test à OI plat sont exactement
celles où il se passe le moins de choses : volume perp ×0,62 (le plus bas des trois états) et
liquidations les plus faibles (8,0 BTC au support, 4,5 BTC à la résistance, contre 26,3 et
9,2 quand l'OI monte). L'OI plat décrit bien un niveau qui ne réveille personne.</li>
<li><b>L'avantage directionnel n'est pas démontré.</b> À la résistance, l'OI plat est suivi
d'une hausse dans 57,9 % des cas contre 50,0 % quand l'OI monte — dans le bon sens. Mais au
support, c'est l'inverse (42,3 % contre 47,1 %), et les effectifs sont de 13 à 38 barres. Signes
contradictoires, échantillons trop petits : <b>aucune conclusion prédictive</b>.</li>
</ul>
<div class="callout">
<p><b>Donc : « on veut un OI plat sur un test » veut dire « on veut que l'étiquette <i>test</i>
soit méritée », et rien de plus.</b> Un test validé par un OI plat ne dit pas que le prix va
remonter ; il dit que si le prix remonte, ce sera sur une base saine, et que si l'on cherchait
une demande neuve ici, elle n'y est pas.</p>
</div>

<h3>Un piège technique : « plat » dépend de la timeframe</h3>
<p>Le seuil de platitude n'est pas absolu. En H1, 0,10 % par barre correspond au premier tercile
des |ΔOI| ; en 15 m le même 0,10 % est déjà un <b>engagement franc</b> (3ᵉ tercile à 0,142 %).
Utiliser un seuil fixe entre TF inverse donc la lecture.</p>
{_TTERC}
<p>Et rappel du cadre général : l'attribution (prix↑ + OI↑ = longs neufs, etc.) ne vaut que si
<b>une barre ≈ un événement cohérent</b>. Le cœur exploitable va de 15 m à H4 ; en 5 m il faut
lisser ; en Daily seulement sur une journée franchement directionnelle ; au-delà de 3 jours, le
net mélange trop de flux opposés pour vouloir dire quoi que ce soit.</p>
""")

# ── 9 · décidabilité ─────────────────────────────────────────────────────────
_TDECID = table(
    ["État de l'OI", "Part des barres", "Ce qui est certain", "Ce qui reste à trancher",
     "Part décidable", "Rang"],
    [["<b>OI plat</b>", "30,7 %",
      "aucun engagement net neuf",
      "si c'est du vrai calme ou une rotation masquée — une seule donnée suffit : le volume",
      f"{M['calm_flat']} de vrai calme, {M['rota_flat']} de rotation masquée", "1 — le plus sûr"],
     ["<b>OI en baisse</b>", "34,7 %",
      "des positions se ferment, le levier diminue",
      "si les fermetures sont volontaires ou forcées — les liquidations répondent directement",
      f"{M['dn_forced']} clairement forcé, {M['dn_volont']} clairement volontaire", "2"],
     ["<b>OI en hausse</b>", "34,6 %",
      "des longs et des shorts se sont ouverts en nombre égal",
      "quel côté était à l'initiative, et lequel est piégé — rien dans l'OI ne le dit",
      f"côté agresseur identifiable dans {M['agr_up']} des cas seulement", "3 — le plus trompeur"]],
    caption="Pour chaque état, ce qui est acquis par identité, ce qui demande une tierce, et "
            "quelle part des barres laisse effectivement survivre une seule lecture.",
    classes=["", "num", "", "", "num", "st"])

sec("decidabilite", "9 · Plat, baisse ou hausse ?",
    "Est-il plus facile de conclure sur un OI plat, en baisse, ou en hausse ?", f"""
<p>C'est la question la plus utile du lot, et la réponse est contre-intuitive.</p>
<div class="callout key">
<p><b>Classement, du plus sûr au plus trompeur : OI plat, puis OI en baisse, puis OI en
hausse.</b> Exactement l'inverse de l'ordre dans lequel on a envie de les commenter.</p>
</div>
{_TDECID}
<figure>
<figcaption>Par état d'OI : part des barres au volume bas (l'histoire « rien de neuf » tient
alors entièrement) et part des barres où le côté agresseur est identifiable
(|delta perp| ≥ 1 σ).</figcaption>
{fig_decidabilite()}
</figure>

<h3>Pourquoi cet ordre</h3>
<h4>L'OI plat est le plus sûr parce que sa conclusion est négative</h4>
<p>« Aucun engagement net neuf » ne demande <b>aucune attribution</b> : il n'y a personne à
identifier. C'est une quasi-tautologie, et c'est ce qui la rend robuste. Mieux : son unique mode
d'erreur — la rotation masquée — se détecte avec <b>une seule donnée supplémentaire</b>, le
volume. {M['calm_flat']} des barres plates sont effectivement à volume bas (l'histoire tient
complètement), et seulement {M['rota_flat']} cachent un gros volume. <b>Erreur rare et
détectable : c'est la définition d'un indicateur fiable.</b></p>
<h4>L'OI en baisse vient ensuite parce qu'il ne reste qu'une question binaire</h4>
<p>Le <i>fait</i> est certain par identité : des positions se ferment, le levier diminue. Ce
qui reste est une seule alternative — volontaire ou forcé — et une tierce y répond directement.
Les liquidations caractérisent clairement {M['dn_forced']} des cas comme forcés et
{M['dn_volont']} comme volontaires, soit environ <b>deux tiers de barres tranchées avec une
seule tierce</b>.</p>
<h4>L'OI en hausse est le plus trompeur parce que son énoncé naïf ressemble à une conclusion</h4>
<p>Le fait est certain lui aussi (des deux côtés en nombre égal), mais il est <b>vide pris
seul</b> : tout le sens dépend de l'attribution, et l'attribution n'est jamais dans l'OI. Or
elle échoue le plus souvent : le côté agresseur n'est identifiable que dans {M['agr_up']} des
barres à OI en hausse ({M['up_long']} de longs agressifs, {M['up_short']} de shorts agressifs,
et <b>{M['up_indec']} d'indécidable</b>). Le danger n'est donc pas qu'il soit pauvre, c'est
qu'il <i>semble</i> riche : « la demande entre » a l'allure d'une conclusion alors que ce n'est
qu'une moitié d'identité.</p>
<div class="callout">
<p><b>Règle de rédaction qui découle de ce classement :</b> plus l'OI est spectaculaire, plus la
phrase doit être prudente. Un OI plat autorise une affirmation nette (« rien ne s'est engagé
ici »). Un OI en forte hausse n'autorise qu'une description bilatérale plus une liste de ce qui
reste à trancher.</p>
</div>
""")


# ── 10 · formulations ─────────────────────────────────────────────────────────
_TFORM = table(
    ["Ne plus écrire", "Écrire", "Pourquoi"],
    [["« les shorts rachètent », « rachat de shorts »",
      "« des shorts sortent » ; « des shorts sortent ou sont liquidés » si on ne peut pas "
      "trancher ; « des shorts sont liquidés » si les liquidations le prouvent",
      "Vocabulaire proscrit. Et la version longue force à dire si c'est volontaire ou forcé."],
     ["« l'OI monte, la demande entre »",
      "« l'OI gagne N contrats : des longs neufs et des shorts neufs en nombre égal ; "
      "le delta dit qui était à l'initiative »",
      "La hausse d'OI est symétrique par construction."],
     ["« l'OI est stable, barre calme »",
      "« aucun engagement net neuf ; volume perp ×N » (puis conclure)",
      f"{M['flat_hivol']} des barres sont plates <i>et</i> à gros volume."],
     ["« OI stable donc rotation »",
      "« OI plat : autant de fermetures que d'ouvertures, ampleur inconnue » — puis chiffrer "
      "avec le volume perp, l'amplitude intra-barre de l'OI et les liquidations",
      "Un OI plat ne dit pas <i>combien</i> de positions ont tourné."],
     ["« les liquidations ont fait monter l'OI »",
      "« les shorts liquidés ont été remplacés par des positions neuves ouvertes par-dessus »",
      "Une liquidation est une fermeture : elle fait baisser l'OI."],
     ["« il y a plus de longs que de shorts »",
      "« N % des comptes sont longs » (en précisant : des comptes, pas des montants)",
      "50/50 en contrats par construction."],
     ["« rebond honnête »",
      "« achat agressif non absorbé, OI plat : sortie de shorts ou achats spot, pas de "
      "nouveaux longs »",
      "« Honnête » ne dit pas d'où vient l'achat."],
     ["un ΔOI en USD",
      "un ΔOI en coin",
      "L'OI en USD confond positions et prix : il monte quand le prix monte même si les "
      "positions baissent."],
     ["« squeeze » et « SOS » comme synonymes",
      "« tentative » quand l'expansion se fait à OI en baisse avec de gros shorts liquidés",
      "Un débouclage forcé n'est pas de la demande neuve."],
     ["un niveau cité nu",
      "le niveau <i>avec</i> ce qui en fait un niveau, entre parenthèses",
      "Règle générale du projet, valable aussi pour les niveaux d'OI."]],
    caption="Correspondances à appliquer dans le texte, les notes JSON, les mémos et le code.",
    classes=["", "", ""])

sec("formulations", "10 · Formulations", "Les formulations fautives et leur correction", f"{_TFORM}")

# ── 11 · protocole ───────────────────────────────────────────────────────────
sec("protocole", "11 · Protocole", "Protocole de lecture en six questions", """
<p>À dérouler dans cet ordre, sans sauter d'étape. Les trois premières décident si l'OI est
même lisible ; les trois suivantes encadrent ce qu'on peut en dire.</p>
<ol>
<li><b>La TF permet-elle de lire l'OI ?</b> Une barre doit valoir un événement cohérent.
De 15 m à H4 : oui. 5 m : avec lissage. Daily : seulement sur une journée franchement
directionnelle. ≥ 3 jours : non, le net mélange trop de flux opposés.</li>
<li><b>Quel est le cadre, et où sommes-nous dedans ?</b> Tendance HTF et position dans la plage,
posées <i>avant</i> toute étiquette. Le même ΔOI veut dire deux choses opposées à une résistance
de <i>downtrend</i> et sur un spring.</li>
<li><b>Que dit le volume ?</b> L'effort d'abord, toujours. Et c'est aussi le garde-fou contre
l'unique mode d'erreur de l'OI plat.</li>
<li><b>Énoncer le ΔOI bilatéralement.</b> Les deux côtés, en coin, puis nommer explicitement
<b>ce qui reste à trancher</b>.</li>
<li><b>Trancher avec les tierces, dans l'ordre et à froid.</b> Delta spot <i>et</i> perp
(jamais l'un sans l'autre), puis liquidations (une borne basse des fermetures forcées, jamais
leur total), funding (coût et encombrement), ratio long/short (des comptes, pas des montants).
Si une tierce contredit la thèse, c'est un signal : le relater comme risque, pas le gommer.</li>
<li><b>Si rien ne tranche, écrire « indécidable ».</b> Puis s'appuyer sur le prix seul, qui
reste l'arbitre. Et, pour le risque, lire le <b>niveau</b> d'OI plutôt que sa variation.</li>
</ol>
<div class="callout key">
<p><b>Le critère de réussite n'est pas la richesse de la lecture, c'est sa justesse.</b> Une
vision juste mais limitée se corrige quand le prix parle ; une vision riche et fausse engage
des décisions dans la mauvaise direction et résiste à la correction, parce qu'elle a l'air
d'être étayée.</p>
</div>
""")

# ── 12 · cas réels ───────────────────────────────────────────────────────────
_cas_html = ""
for c in CAS:
    _cas_html += f"""
<h3>{c['ts']} — {_esc(c['titre'])}</h3>
{table(["Prix", "Volume", "ΔOI (coin)", "Delta", "Liquidations", "Funding"],
       [[c['px'], c['vol'], c['oi'], c['delta'], c['liq'], c['fund']]],
       classes=["num", "num", "num", "num", "num", "num"])}
<p>{c['lire']}</p>
<div class="callout"><p><b>Ce qu'on peut en conclure.</b> {c['ok']}</p>
<p><b>Ce qu'on ne peut pas en conclure.</b> {c['non']}</p></div>
"""

sec("cas", "12 · Cas réels", "Quatre cas réels, vérifiés sur les données", f"""
<p>Tous les chiffres ci-dessous sont lus sur les mêmes séries que l'étude (heures de Paris).
Chaque cas est accompagné de ce qu'il autorise <i>et</i> de ce qu'il interdit de conclure.</p>
{_cas_html}
""")

# ── 13 · méthode et limites ──────────────────────────────────────────────────
sec("methode", "13 · Méthode et limites", "Méthode, et ce que cette étude ne peut pas dire", f"""
<h3>Données</h3>
<ul>
<li><b>Échantillon</b> : {ECHANTILLON}.</li>
<li><b>Prix</b> : Binance spot via le miroir <code>data-api.binance.vision</code>.</li>
<li><b>OI en coin, delta perp, liquidations, funding, ratio long/short</b> : Binance perp via
Coinalyze — la série qui colle à <code>BTCUSDT.P</code> sur TradingView.</li>
<li><b>Delta spot</b> : klines Binance, colonne <code>taker_buy_base_volume</code>.</li>
<li><b>Décomposition fine</b> : série d'OI 5 minutes, {M['dec_n']} barres H1 complètes
seulement (la profondeur de la série 5 min est limitée).</li>
<li>Rien n'est simulé. Script rejouable : <code>research/oi_study.py</code> ; résultats bruts et
limites : <code>research/oi_limits.md</code>.</li>
</ul>

<h3>Statistique</h3>
<ul>
<li><b>Écarts exprimés par rapport à la dérive de la période</b>, sans quoi toute moyenne de
rendement futur paraît baissière sur un échantillon en tendance (−0,54 % par 24 h ici).</li>
<li><b>IC 95 % par bootstrap par blocs</b> (blocs de 2× l'horizon, 72 h pour les comparaisons de
quintiles). Indispensable : les fenêtres futures se chevauchent et les barres sont
autocorrélées — un bootstrap i.i.d. produirait des intervalles faussement étroits et donc de
faux effets.</li>
<li><b>Tests multiples assumés</b> : 27 tests directionnels, donc ~1,4 faux positif attendu au
seuil de 5 %. Les quatre cellules « hors de zéro » sont lues dans ce cadre, pas isolément.</li>
</ul>

<h3>Limites, énoncées franchement</h3>
<ul>
<li><b>Un seul régime.</b> 84 jours de dérive baissière, OI de 90 000 à 124 000 BTC. Tout ce qui
dépend du régime (en particulier l'effet directionnel apparent d'un OI élevé) ne se généralise
pas.</li>
<li><b>Un seul actif, une seule TF</b> pour les tests directionnels (BTC, H1).</li>
<li><b>Un seul lieu.</b> OI Binance, pas l'OI agrégé toutes venues : un déplacement d'OI entre
plateformes apparaît ici comme une variation.</li>
<li><b>Le ratio long/short compte des comptes, pas des montants</b> ; le delta spot ne couvre
que ~20 % du volume BTC.</li>
<li><b>« Non significatif » n'est pas « prouvé nul ».</b> C'est une absence de preuve d'effet.
Pour l'usage qui nous intéresse la conséquence pratique est la même — ne pas s'appuyer dessus —
mais la nuance compte si l'échantillon s'allonge.</li>
<li><b>Les effectifs des tests sur borne sont faibles</b> (13 à 38 barres) : §8 ne conclut rien
de prédictif, à dessein.</li>
</ul>
<div class="callout key">
<p><b>Ce qui ne dépend d'aucune de ces limites : §1, §2, et les lignes « CERTAIN » et « FAUX »
du tableau de §4.</b> Ce sont des conséquences de la définition de l'OI. Elles resteront vraies
sur un autre actif, une autre période, un autre régime. C'est pour cela qu'elles constituent le
socle de ce dossier, et que tout le reste y est explicitement subordonné.</p>
</div>
""")


# ─────────────────────────────────────────────────────────────── assemblage

TITRE = "Dossier rappel — l'Open Interest"
SOUS_TITRE = ("Ce que l'OI dit, ce qu'il ne dit pas, et comment l'écrire sans "
              "sur-interpréter")

JS = """
(function () {
  var tip = document.getElementById('tip');
  function show(e, t) {
    tip.textContent = t;
    tip.style.opacity = '1';
    var r = tip.getBoundingClientRect();
    var x = Math.min(e.clientX + 14, window.innerWidth - r.width - 10);
    var y = Math.max(e.clientY - r.height - 12, 8);
    tip.style.left = x + 'px';
    tip.style.top = y + 'px';
  }
  document.querySelectorAll('.bar[data-tip]').forEach(function (g) {
    var t = g.getAttribute('data-tip');
    g.addEventListener('mousemove', function (e) { show(e, t); });
    g.addEventListener('mouseleave', function () { tip.style.opacity = '0'; });
  });
})();
"""


def build() -> str:
    nav = "".join(f'<li><a href="#{a}">{_esc(n)}</a></li>' for a, n, _, _ in SECTIONS)
    body = ""
    for i, (a, _, titre, html_body) in enumerate(SECTIONS):
        num = "" if i == 0 else f'<span class="num">{i}</span>'
        body += (f'<section id="{a}"><h2>{num}{_esc(titre)}</h2>{html_body}</section>')
    return f"""<!DOCTYPE html>
<html lang="fr"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(TITRE)}</title>
<style>{CSS}</style>
</head><body>
<div id="tip" role="status" aria-live="polite"></div>
<div class="wrap">
<header>
  <h1>{_esc(TITRE)}</h1>
  <p class="sub">{_esc(SOUS_TITRE)}</p>
  <p class="meta">
    <b>Deux étages, jamais mélangés.</b> L'<b>identité comptable</b> (§1, §2) est vraie par
    construction : elle ne dépend d'aucun échantillon. La <b>mesure</b> (§4 à §9) est vérifiée
    sur {_esc(ECHANTILLON)}.<br>
    Sources : prix Binance spot ; OI en coin, deltas perp, liquidations, funding et ratio
    long/short Binance perp via Coinalyze. Script rejouable : <code>research/oi_study.py</code>.
  </p>
</header>
<nav aria-label="Sommaire"><ol>{nav}</ol></nav>
<main>{body}</main>
<footer>
  <p>Mémo complémentaire du mémo théorie (<code>memos/memo_theorie.html</code>), qui donne le
  comportement d'OI <i>attendu</i> événement par événement. Celui-ci donne les limites de ce
  que l'OI peut valider. Généré par <code>memos/build_memo_oi.py</code> ;
  mesures par <code>research/oi_study.py</code>.</p>
</footer>
</div>
<script>{JS}</script>
</body></html>
"""


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memo_oi.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(build())
    print(f"écrit : {out} ({os.path.getsize(out)/1024:.0f} Ko, {len(SECTIONS)} sections)")
