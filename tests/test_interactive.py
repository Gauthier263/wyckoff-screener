"""
Tests synthétiques du graphe interactif (interactive.py) — hors-ligne.

Séquence d'accumulation fabriquée (SC → AR → ST → SOS) + notes d'analyse : on vérifie
les bornes auto (BB/BH), la fusion des notes (niveaux, zones, événements), les pastilles
cliquables du texte, le décalage horaire CEST et l'écriture d'une page autonome.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from screener.features import add_features
from screener.interactive import _TEMPLATE, build_interactive_html, build_model, render_text
from screener.window import detect_window_structure


def _drift(n, base, vol=1000.0, seed=0):
    """Barres calmes (même générateur que test_window)."""
    rng = np.random.default_rng(seed)
    rows, c = [], base
    for _ in range(n):
        c = c + rng.normal(0, 0.4)
        o = c + rng.normal(0, 0.3)
        rows.append([o, max(o, c) + abs(rng.normal(0, 0.3)), min(o, c) - abs(rng.normal(0, 0.3)),
                     c, vol * rng.uniform(0.8, 1.1)])
    return rows


def _df():
    rows = _drift(80, 100.0, seed=1)                       # base pour vol_ma/ATR
    rows += [[100.0, 100.5, 95.0, 99.5, 3200.0]]           # SC
    rows += [[99.5, 103.0, 99.4, 102.6, 800.0]]            # AR
    rows += _drift(4, 102.0, vol=600.0, seed=2)
    rows += [[96.6, 97.0, 95.6, 96.4, 500.0]]              # ST
    rows += _drift(3, 97.5, vol=600.0, seed=3)
    rows += [[98.0, 104.5, 97.8, 104.2, 2600.0]]           # SOS
    rows += _drift(2, 104.0, vol=700.0, seed=4)
    idx = pd.date_range("2026-11-01", periods=len(rows), freq="h", tz="UTC")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=idx)
    return add_features(df, vol_ma=20, atr_period=14)


NOTES = {
    "title": "Démo",
    "levels": [{"id": "N1", "price": 97.8, "label": "creek", "reason": "low du SOS", "kind": "demand"}],
    "zones": [{"id": "M1", "from": "04/11 11:00", "to": "04/11 13:00", "label": "test", "kind": "range"}],
    "events": [{"id": "X1", "name": "Test", "time": "04/11 12:00", "kind": "pivot", "where": "low"}],
    "text": "### Cadre\nPlancher {BB}, plafond {BH}, {SC} puis {SOS} ; zone {M1}, niveau {N1}, inconnu {ZZ}.",
}


def test_model_auto_levels_and_events():
    df = _df()
    struct = detect_window_structure(df, lookback=20)
    assert struct.bias == "accumulation"
    m = build_model("TEST/USDT", "1h", df, struct)
    ids = {lv["id"] for lv in m["levels"]}
    assert {"BB", "BH"} <= ids
    bb = next(lv for lv in m["levels"] if lv["id"] == "BB")
    assert bb["price"] == 95.0                              # plancher = low du SC
    sc = next(e for e in m["events"] if e["id"] == "SC")
    assert sc["where"] == "low" and sc["price"] == 95.0
    assert len(m["candles"]) == len(df) and m["first"] <= len(df) - 80   # ≥ 80 bougies visibles
    assert 'data-ref="SC"' in m["text_html"]                # texte auto avec pastilles


def test_notes_merge_zones_and_cest_shift():
    df = _df()
    m = build_model("TEST/USDT", "1h", df, detect_window_structure(df, lookback=20), notes=NOTES)
    # heure CEST des notes → barre UTC −2h ; l'axe reçoit l'heure CEST « étiquetée UTC »
    x1 = next(e for e in m["events"] if e["id"] == "X1")
    assert x1["label"] == "04/11 12:00"
    assert x1["time"] == int(pd.Timestamp("2026-11-04 12:00", tz="UTC").timestamp())
    z = m["zones"][0]
    assert z["i1"] - z["i0"] == 2 and z["lo"] <= z["hi"]
    n1 = next(lv for lv in m["levels"] if lv["id"] == "N1")
    assert n1["color"] == "#22a861"                          # demand = vert (palette CLAUDE.md)
    h = m["text_html"]
    for rid in ("BB", "BH", "SC", "SOS", "M1", "N1"):
        assert f'data-ref="{rid}"' in h
    assert "{ZZ}" in h                                       # référence inconnue laissée telle quelle
    assert "<h3>Cadre</h3>" in h


def test_render_text_escapes_and_neutral_refs():
    refs = {"N1": dict(type="level", color="#000", chip="N1 1"),
            "SC": dict(type="event", color="#000", chip="SC")}
    h = render_text("<b>x</b> **gras** {N1} {SC}\n- item {SC}", refs)
    assert "&lt;b&gt;" in h and "<strong>gras</strong>" in h
    assert h.count('class="ref tx"') == 3 and "<li>" in h
    assert "<i></i>" not in h and "--c:" not in h          # aucune pastille de couleur
    # niveau : prix à la 1re mention de la section, nom seul ensuite ; rappelé après un titre (13/12)
    refs2 = {"N1": dict(type="level", color="#000", chip="AR 48 767", tag="AR")}
    h2 = render_text("{N1} puis {N1}\n### 2. Suite\n{N1}", refs2)
    assert h2.count(">AR 48 767<") == 2 and h2.count(">AR<") == 1


def test_html_is_self_contained(tmp_path):
    df = _df()
    out = tmp_path / "chart.html"
    build_interactive_html("TEST/USDT", "1h", df, str(out),
                           struct=detect_window_structure(df, lookback=20), notes=NOTES)
    page = out.read_text(encoding="utf-8")
    assert "Lightweight Charts" in page                      # librairie inlinée (hors-ligne)
    assert "<script src=" not in page
    data = page.split("const D = ", 1)[1].split(";\nconst LW", 1)[0]
    assert json.loads(data)["title"] == "Démo"


def test_thumbnail_under_first_mention_only():
    refs = {"M1": dict(type="zone", color="#000", chip="M1 rebond")}
    h = render_text("### Titre {M1}\n- rebond {M1}\n- encore {M1}\n\nParagraphe {M1}", refs, thumbs_on=True)
    assert h.count('class="thumb"') == 1                    # une seule vignette par zone
    assert '<li>rebond <button' in h and 'data-zone="M1"></div></li>' in h


def test_canonical_format_slots_verdict_theory_view():
    """Format canonique : tables placées dans le texte, verdict/sens, ΔOI calculé, théorie
    auto depuis les Thresholds, vue initiale bornée par `view`."""
    df = _df()
    oi = pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0,
                       "close": np.linspace(100, 110, len(df))}, index=df.index)
    notes = {
        "bias": "accumulation", "page_title": "Démo 1h",
        "view": {"from": "04/11 00:00", "to": "04/11 20:00"},
        "events": [{"id": "S1", "name": "SOS ?", "theory_of": "SOS", "time": "04/11 12:00",
                    "where": "high", "verdict": "tentative", "sense": "OI en baisse"}],
        "text": "### 2. Lecture\n[[events]]\n### 5. Niveaux\n[[levels]]",
    }
    m = build_model("TEST/USDT", "1h", df, notes=notes, oi_ohlc=oi, min_bars=10)
    assert '<div class="slot" data-slot="events"></div>' in m["text_html"]
    assert '<div class="slot" data-slot="levels"></div>' in m["text_html"]
    e = m["events"][0]
    assert e["verdict"] == "tentative" and e["sense"] == "OI en baisse"
    assert e["oi_chg"] is not None and e["oi_chg"] > 0          # calculé depuis oi_ohlc
    assert "×1.3" in e["theory"] or "1.3" in e["theory"]       # seuil SOS issu des Thresholds
    assert m["last_i"] < len(df) - 1 and m["first"] <= m["last_i"]
    assert m["page_title"] == "Démo 1h"


def test_level_line_starts_at_its_origin_bar():
    """Le pointillé d'un niveau part du sommet/creux qui le définit (auto ou `from`)."""
    df = _df()
    hi_ts = df["high"].idxmax()
    notes = {"levels": [
        {"id": "N1", "price": float(df["high"].max()), "label": "sommet"},      # auto
        {"id": "N2", "price": 1.0, "label": "lointain"},                        # aucun match
        {"id": "N3", "price": 100.0, "label": "forcé", "from": "04/11 05:00"}]}
    m = build_model("TEST/USDT", "1h", df, notes=notes, min_bars=10)
    lv = {l["id"]: l for l in m["levels"]}
    assert lv["N1"]["t0"] == int(hi_ts.timestamp()) + 3600          # novembre : CET = UTC+1
    assert lv["N2"]["t0"] is None
    assert lv["N3"]["t0"] == int(pd.Timestamp("2026-11-04 04:00", tz="UTC").timestamp()) + 3600


def test_no_thumbnail_by_default():
    """Par défaut, aucune vignette sous les mouvements : le graphe principal suffit."""
    m = build_model("TEST/USDT", "1h", _df(), notes=NOTES)
    assert 'class="thumb"' not in m["text_html"]


def test_table_text_drops_reference_braces():
    from screener.interactive import _plain
    assert _plain("entre dans la plage {M2} puis **{SOW}**") == "entre dans la plage M2 puis SOW"


def test_macro_sketch_rendered_in_place():
    """`[[macro]]` → petit schéma SVG de la tendance macro (segments hausse/baisse, niveaux)."""
    notes = {"text": "### 1. Contexte macro\n[[macro]]\nTexte.",
             "macro": {"points": [{"date": "10/25", "price": 126000, "label": "ATH"},
                                  {"date": "07/26", "price": 57800, "label": "bas"},
                                  {"date": "09/26", "price": 87400, "label": "LH"},
                                  {"date": "11/26", "price": 73900, "label": "now"}],
                       "lines": [{"price": 74968, "label": "pivot"}], "caption": "Primaire baissière"}}
    m = build_model("TEST/USDT", "1h", _df(), notes=notes, min_bars=10)
    h = m["text_html"]
    assert '<svg class="macro"' in h and 'data-slot="macro"' not in h
    assert h.count('class="mdn"') == 2 and h.count('class="mup"') == 1
    assert "Primaire baissière" in h and "75k pivot" in h


def test_phase_sketch_and_acronyms():
    """`[[phase]]` → schéma de l'épisode Wyckoff (bandes de phases, plage) ; noms complets."""
    from screener.interactive import _full_name
    notes = {"text": "### 1. Contexte\n[[phase]]",
             "phase": {"tf": "Daily", "title": "Distribution",
                       "points": [{"label": "BC", "price": 87000}, {"label": "AR", "price": 82000},
                                  {"label": "ST", "price": 86800}, {"label": "ici", "price": 74000}],
                       "range": {"hi": 87000, "lo": 80000},
                       "phases": [{"from": 0, "to": 2, "label": "A"}, {"from": 2, "to": 3, "label": "E"}]}}
    h = build_model("TEST/USDT", "1h", _df(), notes=notes, min_bars=10)["text_html"]
    assert '<svg class="phase"' in h and h.count('class="pband') == 2 and "Daily · Distribution" in h
    assert _full_name({"theory_of": "SOW"}).startswith("Sign of Weakness")
    assert _full_name({"name": "ST-haut"}).startswith("Secondary Test")
    assert _full_name({"name": "Plancher"}) == ""


def test_custom_label_gets_full_and_naming_known_does_not():
    """Libellé maison (BB) : nom développé + « Pourquoi ce nom » ; acronyme Wyckoff (SOW) : rien."""
    notes = {"events": [
        {"id": "SOW", "name": "SOW", "theory_of": "SOW", "time": "04/11 12:00", "where": "low"},
        {"id": "BB", "name": "Borne basse", "time": "04/11 13:00", "where": "low",
         "full": "borne basse", "naming": "Pas « SC » : pas de climax."}]}
    ev = {e["id"]: e for e in build_model("TEST/USDT", "1h", _df(), notes=notes, min_bars=10)["events"]}
    assert ev["SOW"]["full"] == "" and ev["SOW"]["naming"] == ""
    assert ev["BB"]["full"] == "borne basse" and ev["BB"]["naming"].startswith("Pas")


def test_followup_view_min_bars_override():
    """Page de suivi : `view.min_bars` resserre la vue initiale sur la zone de position."""
    df = _df()
    to = (df.index[-1] + pd.Timedelta(hours=2)).strftime("%d/%m %H:%M")
    fr = (df.index[-6] + pd.Timedelta(hours=2)).strftime("%d/%m %H:%M")
    wide = build_model("TEST/USDT", "1h", df, notes={"view": {"from": fr, "to": to}}, min_bars=20)
    tight = build_model("TEST/USDT", "1h", df,
                        notes={"view": {"from": fr, "to": to, "min_bars": 6}}, min_bars=20)
    assert wide["last_i"] - wide["first"] + 1 >= 20
    assert tight["last_i"] - tight["first"] + 1 == 6


def test_entries_section_boxes_arrows_and_risk_marks():
    """`[[entries]]` : boîte risque / gain par entrée, point mort et partiel calculés,
    flèche d'hypothèse depuis le dernier cours ; rien sans `entries` dans les notes."""
    from screener.interactive import _risk_marks, entries_svg
    assert _risk_marks("short", 50900, 51700) == (800, 50100, 49300)
    assert _risk_marks("long", 41800, 40200) == (1600, 43400, 45000)
    df = _df()
    notes = {"text": "### 6. Entrées possibles\n[[entries]]",
             "levels": [{"id": "N3", "price": float(df["high"].max()), "reason": "r"}],
             "entries": {"figure": True, "bars": 20, "fut": 12, "levels": ["N3"],
                         "bands": [{"lo": 100.0, "hi": 101.0, "label": "Zone UT"}],
                         "setups": [{"id": "S1", "side": "short", "entry": 105.0, "stop": 106.0,
                                     "target": 102.0, "verdict": "VERT", "score": "9/9", "r": "3 R",
                                     "target_label": "N3", "path": [[4, 105.0], [10, 102.0]]}]}}
    m = build_model("X/USDT", "4h", df, notes=notes)
    h = m["text_html"]
    assert 'class="entries"' in h and 'data-slot="entries"' not in h
    assert h.count('class="erisk"') == 1 and h.count('class="erew"') == 1
    assert 'class="epath"' in h and "marker-end" in h
    assert "S1 SHORT 105" in h and "VERT 9/9 · 3 R" in h and "point mort 104" in h
    assert "Zone UT" in h and "N3 " in h
    assert entries_svg(None, df, {}) == "" and entries_svg({"setups": []}, df, {}) == ""
    # par défaut (13/12) : pas de figure, seulement le bouton vers le graphe principal
    del notes["entries"]["figure"]
    h2 = build_model("X/USDT", "4h", df, notes=notes)["text_html"]
    assert 'class="entries"' not in h2 and 'data-mode="entries"' in h2 and 'class="entriesfig"' in h2


def test_folds_and_forecast_section():
    """`[[fold: …]]` / `###+` : blocs et sections repliés ; `[[forecast]]` : trajets Wyckoff
    (un style par scénario, étiquettes d'événements, repères de timing)."""
    from screener.interactive import forecast_svg, render_text
    h = render_text("### 1. A\n[[fold: Détail]]\n- x\n[[/fold]]\n[[phase]]\n###+ Tierces\n- y\n### 4. S\n- z", {})
    assert '<details class="fold"><summary>Détail</summary>' in h
    assert '<details class="fold plain"><summary>Alertes</summary>' in render_text("[[fold.plain: Alertes]]\n- a\n[[/fold]]", {})
    assert '<div class="vspace"></div>' in render_text("a\n[[space]]\nb", {})
    assert '<details class="fold sec"><summary><h3>Tierces</h3>' in h
    assert h.index("Tierces") < h.index("</details>", h.index("Tierces")) < h.index("4. S")
    assert "<details" not in h[h.index("4. S"):]
    df = _df()
    fc = {"bars": 20, "fut": 30, "range": [90, 110], "marks": [{"at": 10, "label": "3×A"}],
          "scenarios": [{"id": "B", "style": "dash", "points": [[5, 98, "ST-B"], [20, 94, "SOW"]]},
                        {"id": "A", "style": "dot", "points": [[8, 96, ""], [25, 106, "SOS"]]}]}
    svg = forecast_svg(fc, df, {})
    assert svg.count('class="fpath') == 2 and "f-dash" in svg and "f-dot" in svg
    assert "ST-B" in svg and "SOW" in svg and "SOS" in svg and "3×A" in svg
    assert 'clip-path="url(#clip-forecast)"' in svg
    # seul le premier scénario est affiché par défaut ; légende pour afficher les autres (13/12)
    assert '<g class="fsc" data-id="B">' in svg and '<g class="fsc off" data-id="A">' in svg
    # légende = sélection unique (15/12) : le bouton affiché est « on », pas de bouton barré
    # scénarios sans famille = scénarios principaux : en gras, chacun sur sa ligne (17/12)
    assert '<button data-fsc="B" class="on ffam">' in svg and '<button data-fsc="A" class="ffam">' in svg
    assert svg.index('data-fsc="B"') < svg.index('<span class="lgbr"></span>') < svg.index('data-fsc="A"')
    fc2 = {**fc, "families": {"D": "D 70 %"},
           "scenarios": [{"id": "D1", "points": [[5, 98, ""]]}, {"id": "D2", "points": [[5, 104, ""]]},
                         {"id": "B", "points": [[5, 100, ""]]}]}
    svg2 = forecast_svg(fc2, df, {})
    # à l'ouverture, le premier scénario seul (D1, 15/12)
    assert '<g class="fsc" data-id="D1">' in svg2 and '<g class="fsc off" data-id="D2">' in svg2
    assert '<button data-fsc="D1" class="on">' in svg2
    # bouton de famille devant ses membres ; pas de bouton pour B (seul)
    assert '<button class="ffam" data-ffam="D" data-members="D1 D2">D 70 %</button>' in svg2
    assert svg2.index('data-ffam="D"') < svg2.index('data-fsc="D1"') and 'data-ffam="B"' not in svg2
    # retour à la ligne avant B (famille suivante), B en gras ; pas de saut entre D1 et D2
    assert '<button data-fsc="B" class="ffam">' in svg2
    assert svg2.count('class="lgbr"') == 1 and svg2.index('data-fsc="D2"') < svg2.index('lgbr') < svg2.index('data-fsc="B"')
    m = build_model("X/USDT", "1h", df, notes={"text": "", "forecast": fc2})
    assert m["proj"]["forecast"]["families"] == [{"id": "D", "name": "D 70 %", "members": ["D1", "D2"]}]
    m = build_model("X/USDT", "1h", df, notes={"text": "Voir {D2} et {Z9}.", "forecast": fc2})
    assert '<button class="ref tx" data-scref="D2">D2</button>' in m["text_html"] and "{Z9}" in m["text_html"]
    assert forecast_svg(None, df, {}) == ""


def test_projections_on_main_chart_and_zones_hidden_by_default():
    """Trajets des sections 5 et 6 convertis en séries du graphe principal (temps futurs,
    une valeur par bougie, étiquettes, probabilité au bout) ; zones M masquées par défaut."""
    from screener.interactive import _densify
    d = _densify([(0, 100.0), (4, 104.0), (8, 100.0)])
    assert [k for k, _ in d] == list(range(9)) and d[0][1] == 100.0 and d[4][1] == 104.0
    df = _df()
    notes = {"text": "x",
             "forecast": {"bars": 20, "fut": 30, "marks": [{"at": 10, "label": "3×A"}],
                          "scenarios": [{"id": "B", "prob": "45 %", "style": "dash",
                                         "points": [[5, 98, "ST-B"], [20, 94, "SOW"]]}]},
             "entries": {"fut": 12, "setups": [{"id": "S1", "side": "short", "entry": 105.0,
                                                 "stop": 106.0, "target": 102.0,
                                                 "path": [[4, 105.0], [10, 102.0]]}]}}
    m = build_model("X/USDT", "1h", df, notes=notes)
    P, last_t = m["proj"], m["candles"][-1]["time"]
    assert P["fut_n"] == 30 and P["future"][0] == last_t + 3600 and len(P["future"]) == 30
    path = P["forecast"]["paths"][0]
    assert path["style"] == 2 and len(path["data"]) == 21 and path["data"][0]["time"] == last_t
    assert [l["text"] for l in path["labels"]] == ["ST-B", "SOW", "B 45 %"]
    assert P["forecast"]["marks"][0]["time"] == last_t + 10 * 3600
    box = P["entries"]["boxes"][0]
    assert (box["be"], box["part"]) == (104.0, 103.0) and box["t1"] == last_t + 12 * 3600
    assert build_model("X/USDT", "1h", df, notes={"text": "x"})["proj"] is None
    page = (Path(__file__).resolve().parents[1] / "screener" / "interactive.py").read_text()
    assert "let showZones = false;" in page


def test_level_tags_oi_pane_off_and_extended_levels():
    """Niveau nommé par l'événement qui le cause (`tag`) ; panneau OI retiré par défaut ;
    niveaux décisifs prolongés et noms des trajets pour la légende masquer / afficher."""
    df = _df()
    notes = {"text": "Plafond {N3}.",
             "levels": [{"id": "N3", "tag": "AR", "price": 103.0, "reason": "r"}],
             "forecast": {"levels": ["N3"], "bands": [{"lo": 100, "hi": 101, "label": "Zone UT"}],
                          "scenarios": [{"id": "B", "prob": "45 %", "label": "Redistribution",
                                         "points": [[5, 98, ""]]}]}}
    m = build_model("X/USDT", "1h", df, notes=notes)
    lv = next(l for l in m["levels"] if l["id"] == "N3")
    assert lv["tag"] == "AR" and ">AR 103" in m["text_html"]
    assert m["show_oi"] is False
    assert build_model("X/USDT", "1h", df, notes={**notes, "oi_pane": True})["show_oi"] is True
    f = m["proj"]["forecast"]
    assert f["levels"] == ["N3"] and f["bands"][0]["label"] == "Zone UT"
    assert f["paths"][0]["name"] == "B 45 % · Redistribution"


def test_entry_boxes_key_level_rule_and_red_on_main_chart_only():
    """Boîtes du graphe principal : niveau clé du stop + règle en ATR, note et R seuls ;
    entrées rouges (`main_only`) sur le graphe principal mais pas sur la figure ; cible nommée
    par le `tag` du niveau."""
    df = _df()
    notes = {"text": "[[entries]]",
             "levels": [{"id": "N1", "tag": "UT", "price": 105.5, "reason": "r"},
                        {"id": "N3", "tag": "AR", "price": 102.0, "reason": "r"}],
             "entries": {"figure": True, "atr": 1.0, "fut": 12, "setups": [
                 {"id": "S1", "side": "short", "entry": 105.0, "stop": 106.0, "target": 102.0,
                  "verdict": "VERT", "score": "9/9", "r": "3 R", "target_label": "N3", "stop_level": "N1", "name": "Short sur retest"},
                 {"id": "R2", "side": "short", "entry": 103.0, "stop": 106.0, "target": 101.0,
                  "verdict": "ROUGE", "r": "0,7 R", "stop_level": "N1", "main_only": True, "box": [1, 5]}]}}
    m = build_model("X/USDT", "1h", df, notes=notes)
    b1, b2 = m["proj"]["entries"]["boxes"]
    assert b1["key"] == 105.5 and b1["key_tag"] == "UT" and b1["rule"] == "UT + 0,5 ATR" and b1["tgt"] == "AR"
    assert b1["verd"] == "VERT 9/9 · 3,00 R" and b1["name"] == "Short sur retest" and "head" not in b1 and b2["red"] is True
    assert b2["t0"] == m["candles"][-1]["time"] + 3600
    notes["entries"]["setups"][1]["stop_rule"] = "au-dessus du haut 106"
    assert build_model("X/USDT", "1h", df, notes=notes)["proj"]["entries"]["boxes"][1]["rule"] == "au-dessus du haut 106"
    h = m["text_html"]
    assert "cible AR" in h and "N3" not in h and "R2" not in h


def test_text_anchor_for_legend_scroll():
    """{#ID} dans le texte → ancre ciblée par la légende des scénarios / entrées."""
    from screener.interactive import render_text
    h = render_text("- {#S1}**S1, short** : texte", {}).replace("\n", "")
    assert '<div class="cell"><div class="ch"><span class="anc" id="anc-S1"></span>S1, short</div>' in h
    # cellule (13/12) : onglets dedans, sous-scénario en sous-cellule, fin à la puce ordinaire ;
    # puces indentées ordinaires = vraie sous-liste
    h2 = render_text("- {#D}**D** : a\n  - {#D2}**D2** : b\n[[fold.plain: Pourquoi]]\n- x\n[[/fold]]\n"
                     "- **Ce qui départagera** :\n  - un\n  - deux\n[[fold.cell: Alertes]]\n[[/fold]]", {}).replace("\n", "")
    assert h2.index('<div class="cell sub">') < h2.index('<details class="fold plain">') < h2.index("Ce qui")
    assert h2.count('<div class="cell') == 2 and '<ul class="sub"><li>un</li><li>deux</li></ul>' in h2
    assert '<details class="fold plain fcell">' in h2


def test_alerts_block_with_copy_buttons():
    """[[alerts]] : code d'alertes + bouton Copier + script Pine replié (installation unique)."""
    df = _df()
    notes = {"text": "[[alerts]]",
             "levels": [{"id": "N3", "tag": "AR", "price": 103.0, "reason": "r"}],
             "alerts": {"levels": ["N3"], "rules": [{"name": "Invalidation", "price": 105, "dir": "above"}]}}
    h = build_model("X/USDT", "4h", df, notes=notes)["text_html"]
    assert 'data-copy="tv-code"' in h and "WY1;TF=240;AR=103;Invalidation=105&gt;" in h
    assert 'id="tv-pine"' in h and "//@version=5" in h
    assert build_model("X/USDT", "4h", df, notes={"text": "[[alerts]]"})["text_html"] == ""


def test_entries_legend_short_names_and_shorts_first():
    """Légende des entrées : identifiant seul ; shorts d'abord, puis longs (14/12)."""
    df = _df()
    notes = {"entries": {"setups": [
        {"id": "L1", "side": "long", "entry": 95.0, "stop": 94.0, "target": 98.0, "path": [[2, 96.0]]},
        {"id": "S1", "side": "short", "entry": 105.0, "stop": 106.0, "target": 102.0, "path": [[2, 104.0]]},
        {"id": "S2", "side": "short", "entry": 103.0, "stop": 106.0, "target": 101.0, "verdict": "ROUGE",
         "path": [[2, 102.0]]}]}}
    p = build_model("X/USDT", "1h", df, notes=notes)["proj"]["entries"]
    assert p["paths"] == []                     # plus de trajet pointillé propre à l'entrée (16/12)
    assert [b["id"] for b in p["boxes"]] == ["S1", "S2", "L1"]


def test_entry_box_positioned_on_scenario_path():
    """Entrée posée sur le trajet d'un scénario (16/12) : déclenchement au passage du prix
    d'entrée, issue (cible / stop) ensuite ; jamais atteint → au plus près ; `scen_at` impose."""
    from screener.interactive import entry_on_path, _densify
    st = {"side": "short", "entry": 105.0, "stop": 107.0, "target": 100.0}
    up_then_down = _densify([(0, 100.0), (4, 105.0), (8, 99.0)])
    r = entry_on_path(st, up_then_down)
    assert r["k0"] == 4 and r["status"] == "ok" and r["hit"] > 4 and r["k1"] > r["hit"]
    squeeze = _densify([(0, 100.0), (4, 105.0), (8, 109.0)])
    assert entry_on_path(st, squeeze)["status"] == "stop"
    never = _densify([(0, 100.0), (3, 103.0), (8, 95.0)])
    r = entry_on_path(st, never)
    assert r["status"] == "none" and r["k0"] == 3
    assert entry_on_path(st, never, at=6)["k0"] == 6
    df = _df()
    notes = {"forecast": {"scenarios": [{"id": "D1", "prob": "60 %", "points": [[4, 105.0], [8, 99.0]]}]},
             "entries": {"setups": [dict(st, id="S1", path=[[2, 104.0]])]}}
    b = build_model("X/USDT", "1h", df, notes={**notes, "text": ""})["proj"]["entries"]["boxes"][0]
    assert b["scen"]["D1"]["st"] in ("ok", "stop", "open", "none") and b["scen"]["D1"]["msg"].startswith("D1 : ")


def test_entry_cards_probabilities_from_scenario_matrix_and_5pct_rule():
    """Fiche d'entrée (15/12) : probabilités calculées depuis la matrice des scénarios ; une entrée
    sous 5 % de déclenchement est retirée de la page, du graphe et du code d'alertes, et nommée."""
    from screener.interactive import entry_stats, scenario_probs, split_setups
    fc = {"scenarios": [{"id": "D1", "prob": "25 %", "points": [[5, 98, ""]]},
                        {"id": "D3", "prob": "15 %", "points": [[5, 104, ""]]},
                        {"id": "B", "prob": "10 %", "points": [[5, 100, ""]]}]}
    probs = scenario_probs(fc)
    assert probs == {"D1": 25.0, "D3": 15.0, "B": 10.0}
    s1b = {"id": "S1b", "side": "short", "entry": 45900, "stop": 47150, "target": 42000,
           "scenarios": {"D3": "ok", "B": ["stop", 0.5]}}
    x = entry_stats(s1b, probs)
    assert x["trig"] == 20 and abs(x["win"] - 0.75) < 1e-9 and abs(x["r"] - 3.12) < 1e-9
    assert abs(x["ev"] - (0.75 * 3.12 - 0.25)) < 1e-9
    l1 = {"id": "L1", "side": "long", "entry": 100, "stop": 99, "target": 103,
          "scenarios": {"B": {"ok": 0.2, "stop": 0.1}, "autres": ["stop", 1]}}
    y = entry_stats(l1, probs)
    assert abs(y["trig"] - 4) < 1e-9 and abs(y["win"] - 0.5) < 1e-9
    assert entry_stats({"entry": 1, "stop": 2, "target": 0}, probs) is None      # ancien format
    notes = {"forecast": fc, "text": "[[entries]]\n[[alerts]]",
             "entries": {"setups": [dict(s1b, verdict="ORANGE", score="8/9", name="Short sur un second LPSY",
                                         zone=[45649, 46185], entry_why="sous le {Z}", body="[[fold.plain: Conditions]]\n- a\n[[/fold]]"),
                                    dict(l1, verdict="VERT", name="Long au plancher", zone=[99, 100])]}}
    kept, removed = split_setups(notes)
    assert [k["id"] for k in kept] == ["S1b"] and [r[0]["id"] for r in removed] == ["L1"]
    m = build_model("X/USDT", "1h", _df(), notes=notes)
    h = m["text_html"]
    assert 'class="ecmp"' in h and "<b>20 %</b>" in h and "<b>75 %</b>" in h and "+2,1 R" in h
    assert 'id="anc-S1b"' in h and 'data-scref="D3"' in h and "chip c-ok" in h and "chip c-no" in h
    assert "Retirées (déclenchement sous 5 %) : L1, long au plancher (4 %)" in h
    assert '<details class="fold plain"><summary>Conditions</summary>' in h
    assert [b["id"] for b in m["proj"]["entries"]["boxes"]] == ["S1b"]
    assert "L1" not in m["text_html"].split("Retirées")[0].split('class="ecmp"')[1]


def test_scenario_button_shows_probability_given_family():
    """Boutons des sous-scénarios : probabilité sachant la famille (16/12) ; scénario seul inchangé."""
    from screener.interactive import scenario_button_label, forecast_svg
    fc = {"scenarios": [{"id": "D1", "prob": "30 %", "legend": "D1 30 % LPSY tient", "points": [[5, 98, ""]]},
                        {"id": "D2", "prob": "22 %", "legend": "D2 22 % 3e test sec", "points": [[5, 99, ""]]},
                        {"id": "D3", "prob": "13 %", "legend": "D3 13 % balayage", "points": [[5, 97, ""]]},
                        {"id": "B", "prob": "15 %", "legend": "B 15 % Phase B prolong.", "points": [[5, 100, ""]]}]}
    labs = [scenario_button_label(s, fc) for s in fc["scenarios"]]
    assert labs == ["D1 46 % LPSY tient", "D2 34 % 3e test sec", "D3 20 % balayage", "B 15 % Phase B prolong."]
    svg = forecast_svg({**fc, "bars": 20, "fut": 30, "range": [90, 110]}, _df(), {})
    assert ">D1 46 % LPSY tient</button>" in svg
    m = build_model("X/USDT", "1h", _df(), notes={"text": "", "forecast": fc})
    assert [p["name"] for p in m["proj"]["forecast"]["paths"]][:2] == ["D1 46 % LPSY tient", "D2 34 % 3e test sec"]


def test_prob_track_recap_follows_tracks_across_renames(tmp_path):
    """Suivi des probabilités (16/12) : familles, trajets suivis malgré les renumérotations,
    parts en fraction converties, trajets abandonnés listés."""
    import json
    from screener.prob_track import recap, snapshot
    a = {"forecast": {"scenarios": [
        {"id": "D1", "prob": "3/4 de D", "label": "Redistribution par le bas"},
        {"id": "D2", "prob": "1/4 de D", "label": "Redistribution par le haut (UTAD)"},
        {"id": "B", "prob": "20 %", "label": "Phase B prolongée"},
        {"id": "A", "prob": "20 %", "label": "Accumulation"}]}}
    snap = snapshot(a)
    assert snap["families"] == {"B": 20.0, "A": 20.0, "D": 60.0} and snap["tracks"]["redistrib-bas"][1] == 45
    b = {"forecast": {"scenarios": [
        {"id": "D1", "prob": "30 %", "label": "Le LPSY de 19h tient"},
        {"id": "D2", "prob": "22 %", "label": "Troisième test sec de la zone"},
        {"id": "B", "prob": "48 %", "label": "Phase B prolongée"}]}}
    c = {"forecast": {"scenarios": [
        {"id": "D1", "prob": "25 %", "label": "Troisième test sec de la zone"},
        {"id": "D2", "prob": "22 %", "label": "Cassure directe du creux 44 127", "track": "cassure-directe"},
        {"id": "B", "prob": "53 %", "label": "Phase B prolongée"}]}}
    for name, n in (("2026-12-14_1050", a), ("2026-12-15_2320", b), ("2026-12-16_0635", c)):
        (tmp_path / f"{name}.json").write_text(json.dumps(n), encoding="utf-8")
    t = recap(tmp_path)
    assert "14/12 10h50 → 15/12 23h20 → 16/12 6h35" in t
    assert "- **D** 60 → 52 → 47" in t
    assert "- D1 (troisième test sec de la zone) — → 42 → 53" in t        # sachant D : 22/52, 25/47
    assert "- D2 (cassure directe du creux 44 127) — → 58 → 47" in t
    assert "abandonné (redistribution par le bas)" in t and "accumulation)" not in t and "Δ" not in t


def test_resolve_auto_reads_outcome_on_path():
    """Matrice « auto » (16/12) : cible touchée avant le stop = réussite, même si le prix revient
    ensuite sous le stop (position soldée) ; statuts écrits à la main prioritaires."""
    from screener.interactive import resolve_auto, entry_stats, scenario_probs
    fc = {"scenarios": [{"id": "D1", "prob": "50 %", "points": [[3, 104.0], [8, 90.0]]},     # monte à la cible puis chute
                        {"id": "D2", "prob": "30 %", "points": [[3, 95.0], [6, 92.0]]},      # chute au stop
                        {"id": "B", "prob": "20 %", "points": [[3, 101.0], [6, 102.0]]}]}    # ni l'un ni l'autre
    st = {"id": "L2", "side": "long", "entry": 100.0, "stop": 97.0, "target": 103.0,
          "scenarios": {"D1": "auto", "D2": "auto", "B": "na"}}
    n = resolve_auto({"forecast": fc, "entries": {"setups": [st]}}, 100.0, lambda k: f"k{k}")
    m = n["entries"]["setups"][0]["scenarios"]
    assert m == {"D1": "ok", "D2": "stop", "B": "na"}
    assert "cible atteinte" in n["entries"]["setups"][0]["scen_notes"]["D1"]
    x = entry_stats(n["entries"]["setups"][0], scenario_probs(fc))
    assert x["trig"] == 80 and abs(x["win"] - 50 / 80) < 1e-9
    n2 = resolve_auto({"forecast": fc, "entries": {"setups": [dict(st, scenarios="auto")]}}, 100.0)
    assert n2["entries"]["setups"][0]["scenarios"]["B"] == "stop"        # ouverte à l'horizon : prudence
    # (21/12) entrée ouverte à l'horizon avec `when` : le message se construit sans bougie de sortie
    n3 = resolve_auto({"forecast": fc, "entries": {"setups": [dict(st, scenarios="auto")]}}, 100.0, lambda k: f"k{int(k)}")
    assert "ni cible ni stop" in n3["entries"]["setups"][0]["scen_notes"]["B"]


def test_suivi_plan_fige():
    """Suivi d'un plan figé (17/12) : trajets ancrés sur la bougie du plan, état de chaque trajet,
    probabilités depuis le plan, code d'alertes du plan."""
    from screener.interactive import plan_frame, scenario_track_state, suivi_html
    df = _df()
    at = df.index[-4]
    from screener import clock
    plan = {"at": clock.fmt(at) if hasattr(clock, "fmt") else "", "price": 100.0}
    # état d'un trajet : conforme, en avance, dévié
    pts = [[1, 101, ""], [2, 102, ""], [4, 104, ""]]
    assert scenario_track_state(pts, 100.0, 1, 101.2, 1.0)[0] == "conforme"
    assert scenario_track_state(pts, 100.0, 1, 103.9, 1.0)[0].startswith("en avance de")
    assert scenario_track_state(pts, 100.0, 4, 102.9, 1.0)[0] == "en retard de 1 bougie"
    assert scenario_track_state([[1, 100, ""], [4, 100, ""]], 100.0, 2, 101.0, 1.0)[0] == "dévié"
    assert scenario_track_state(pts, 100.0, 4, 99.0, 1.0)[0] == "hors trajet"
    assert plan_frame(df, None) is df
    pf = plan_frame(df, {"at": clock.fmt(df.index[-4]), "price": 100.0})
    assert len(pf) == len(df) - 3 and pf["close"].iloc[-1] == 100.0
    fc = {"scenarios": [{"id": "D1", "prob": "60 %", "label": "Rejet", "points": [[1, 99, ""], [5, 95, ""]]},
                        {"id": "B", "prob": "40 %", "label": "Phase B", "points": [[1, 101, ""], [5, 105, ""]]}]}
    notes = {"plan": {"at": clock.fmt(df.index[-4]), "price": 100.0, "made": "plan test",
                      "history": [{"at": "plan", "probs": {"D1": 50, "B": 50}}]},
             "forecast": fc, "entries": {"atr": 2.0},
             "text": "### Suivi du plan\n[[suivi]]\n### 4. Prospective\n[[forecast]]"}
    m = build_model("X/USDT", "1h", df, notes=notes)
    h = m["text_html"]
    assert '<table class="suivi">' in h and "50 → 60 %" in h and "50 → 40 %" in h and "Plan figé du plan test" in h
    # trajets ancrés sur la bougie du plan, pas sur la dernière bougie
    first_t = m["proj"]["forecast"]["paths"][0]["data"][0]["time"]
    assert first_t < m["candles"][-1]["time"]
    # probabilités du plan en nombres → « 50 % » dans le code d'alertes (bug du 20/12 : « ~D1 50= »)
    from screener.interactive import plan_notes
    pn = plan_notes({**notes, "plan": {**notes["plan"], "probs": {"D1": 50, "B": 50}}})
    assert [sc["prob"] for sc in pn["forecast"]["scenarios"]] == ["50 %", "50 %"]


def test_suivi_garde_le_code_du_plan_quand_une_entree_disparait():
    """Suivi (25/12) : une entrée dépassée sort de la page, mais reste dans le code d'alertes du plan
    grâce à `plan.matrices`."""
    import re
    from screener import clock
    df = _df()
    def notes(mat, probs, plan):
        fc = {"scenarios": [{"id": "D1", "prob": f"{probs[0]} %", "label": "Rejet", "points": [[1, 99, ""], [5, 95, ""]]},
                            {"id": "B", "prob": f"{probs[1]} %", "label": "Phase B", "points": [[1, 101, ""], [5, 105, ""]]}]}
        setups = [{"id": i, "side": "short", "entry": e, "stop": e + 2, "target": e - 5, "zone": [e, e + 1],
                   "name": i, "scenarios": m} for i, e, m in (("S1", 110, {"B": "ok"}), ("S2", 120, mat))]
        return {"plan": plan, "forecast": fc, "entries": {"atr": 2.0, "setups": setups}, "alerts": {"levels": []},
                "text": "### 6. Entrées\n[[entries]]\n[[alerts]]"}
    base = {"at": clock.fmt(df.index[-4]), "price": 100.0, "made": "p", "probs": {"D1": 50, "B": 50}}
    code = lambda n: re.search(r"WY1;[^<]*", build_model("X/USDT", "1h", df, notes=n)["text_html"]).group(0)
    ref = code(notes({"D1": "ok"}, (50, 50), base))
    n = notes({"D1": "na"}, (0, 100), {**base, "matrices": {"S2": {"D1": "ok"}}})
    assert "S2 short" in ref and code(n) == ref
    kept = [s["id"] for s in build_model("X/USDT", "1h", df, notes=n)["proj"]["entries"]["boxes"]]
    assert kept == ["S1"]


def test_level_rank_defaults_to_minor():
    """Hiérarchie des niveaux (18/12) : rang lu dans les notes, « minor » par défaut ou si inconnu."""
    df = _df()
    notes = {"levels": [
        {"id": "N1", "price": 100.0, "label": "borne", "rank": "major"},
        {"id": "N2", "price": 101.0, "label": "caduc", "rank": "hidden"},
        {"id": "N3", "price": 102.0, "label": "sans rang"},
        {"id": "N4", "price": 103.0, "label": "faux rang", "rank": "énorme"}]}
    m = build_model("TEST/USDT", "1h", df, notes=notes, min_bars=10)
    rk = {l["id"]: l["rank"] for l in m["levels"]}
    assert rk == {"N1": "major", "N2": "hidden", "N3": "minor", "N4": "minor"}


def test_cores_chapter_and_confluence_links():
    """Cœurs (18/12) : titre « Cœur …k, score n », référence {C1} vers le chapitre, une confluence
    = un lien qui la trace (temps convertis en heure d'affichage)."""
    df = _df()
    u = int(df.index[5].timestamp())
    notes = {"cores": [{"id": "C1", "lo": 100, "hi": 101, "score": 3, "note": "lecture", "items": [
        {"family": "ob", "label": "bearish order block 4h", "lo": 99, "hi": 102, "draw": {"kind": "box", "t": u}},
        {"family": "fib", "label": "Fib 0,618", "lo": 100.5, "hi": 100.5,
         "draw": {"kind": "fib", "leg": [u, 110, u, 90], "ratio": 0.618}},
        {"family": "ema", "label": "EMA 50 4h", "lo": 100.2, "hi": 100.2, "draw": {"kind": "curve", "pts": [[u, 100.2]]}}]}],
        "text": "### 5. Cœurs\nVoir {C1}.\n[[cores]]"}
    m = build_model("TEST/USDT", "1h", df, notes=notes, min_bars=10)
    c = m["cores"][0]
    assert c["title"] == "Cœur 0,1k, score 3" and c["items"][0]["label"] == "bearish order block 4h"
    t5 = next(x["time"] for x in m["candles"] if x["time"] == c["items"][0]["draw"]["t"])
    assert c["items"][1]["draw"]["leg"][0] == t5 and c["items"][2]["draw"]["pts"][0][0] == t5
    h = m["text_html"]
    assert 'data-coreref="C1"' in h and 'data-conf="C1:0"' in h and 'id="anc-C1"' in h
    assert "Les familles de confluence" in h and "Order block" in h


def test_double_reading_alt_labels():
    """Relecture à rebours (19/12) : `alt` par famille, tableau [[double]], famille d'étiquettes par défaut."""
    df = _df()
    notes = {"label_family": "A", "events": [
        {"id": "SOW2", "name": "SOW", "time": "04/11 05:00", "where": "low", "kind": "supply",
         "alt": {"D": "SOW", "A": "SC"}, "alt_why": "volume climatique puis AR à OI en baisse"}],
        "forecast": {"families": {"D": "D 30 % redistrib.", "A": "A 42 % accu."}, "scenarios": []},
        "text": "### Double lecture\n[[double]]"}
    m = build_model("TEST/USDT", "1h", df, notes=notes, min_bars=10)
    e = m["events"][0]
    assert e["alt"] == {"D": "SOW", "A": "SC"} and m["label_family"] == "A"
    h = m["text_html"]
    assert 'class="suivi double"' in h and "<b>SC</b>" in h and "A 42 % accu." in h and "AR à OI en baisse" in h


def test_verdict_per_reading_and_chains():
    """19/12 : verdict dans chaque lecture (`alt_verdict`), critères de l'étiquette alternative
    (`alt_theory`) et bilan des maillons par scénario (`[[maillons]]`)."""
    df = _df()
    notes = {"events": [
        {"id": "SOW3", "name": "SOW", "time": "04/11 05:00", "where": "low", "kind": "supply",
         "verdict": "ambigu", "alt": {"D": "SOW", "A": "spring"},
         "alt_verdict": {"D": "ambigu", "A": "validé"},
         "alt_theory": {"A": "cassure du SC reprise en une bougie à volume"}}],
        "chains": {"A": [{"step": "spring", "ref": "SOW3"},
                         {"step": "test du spring", "verdict": "ambigu", "note": "pas sec"},
                         {"step": "LPS", "note": "attendu"}]},
        "forecast": {"families": {"A": "A 42 % accu."}, "scenarios": []},
        "text": "### Synthèse\n[[maillons]]\n[[double]]"}
    m = build_model("TEST/USDT", "1h", df, notes=notes, min_bars=10)
    e = m["events"][0]
    assert e["alt_verdict"] == {"D": "ambigu", "A": "validé"} and "cassure du SC" in e["alt_theory"]["A"]
    h = m["text_html"]
    assert 'class="suivi chains"' in h and "1 validé, 1 ambigu, 1 en attente" in h
    assert '<td class="v-ok">validé</td>' in h and '<div class="v-ok">validé</div>' in h


def test_local_scan_slot():
    """19/12 : `[[local]]` = balayage du détecteur sur plusieurs fenêtres, statut confronté au cadre."""
    df = _df()
    notes = {"bias": "distribution", "local_scan": {"lookbacks": [15, 20]},
             "text": "### Synthèse\n[[local]]"}
    m = build_model("TEST/USDT", "1h", df, notes=notes, min_bars=10)
    h = m["text_html"]
    assert 'class="suivi local"' in h and "15 bougies" in h and "20 bougies" in h
    assert "cadre (distribution)" in h


def test_bands_chapter_and_ids():
    """Chapitre « Bandes » (21/12) : par bande, plage, échelle, composants et rôle, avec une ancre
    anc-K… ; le modèle donne à chaque bande l'id de son passage (clic sur son nom → texte)."""
    df = _df()
    notes = {"alerts": {"bands": [
        {"id": "K1", "text": "Zone UT", "lo": 100.0, "hi": 101.0, "scale": "8h",
         "parts": ["UT 101 (sommet du 09/12)", "T2 100 (test)"], "why": "plafond de la grande plage"},
        {"text": "SC – ST", "lo": 95.0, "hi": 96.0}]},
        "text": "###+ 7. Bandes\n[[bands]]"}
    m = build_model("X/USDT", "1h", df, notes=notes)
    assert [b["id"] for b in m["key_bands"]] == ["K1", "K2"]
    h = m["text_html"]
    assert 'id="anc-K1"' in h and 'id="anc-K2"' in h
    assert "Composants" in h and "UT 101 (sommet du 09/12)" in h and "plafond de la grande plage" in h


def test_hyblock_layer_buttons_and_cards():
    """Carte Hyblock (22/12) : amas (rangées normalisées) et murs d'OI dans le modèle, fiches ancrées,
    un bouton par couche ; sans données, rien n'est ajouté."""
    df = _df()
    hb = {"asof": "carte du 20/12",
          "liq": [{"id": "H1", "text": "Liquidations haut", "lo": 120, "hi": 110,
                   "rows": [[110, 115, 30], [115, 120, 60]], "why": "amas <b>"}],
          "oi": [{"id": "W1", "text": "Mur", "price": 95, "usd": 119.5, "role": "support"},
                 {"price": 97, "usd": 40}]}
    m = build_model("X/USDT", "4h", df, None, {"hyblock": hb, "text": "### 0. X\n[[hyblock]]"})
    assert (m["hyblock"]["liq"][0]["lo"], m["hyblock"]["liq"][0]["hi"]) == (110, 120)
    assert [r[2] for r in m["hyblock"]["liq"][0]["rows"]] == [0.5, 1.0]
    assert len(m["hyblock"]["oi"]) == 2
    h = m["text_html"]
    assert 'id="anc-H1"' in h and 'id="anc-W1"' in h and "amas &lt;b&gt;" in h and "carte du 20/12" in h
    assert 'id="liqbtn"' in _TEMPLATE and 'id="wallbtn"' in _TEMPLATE
    m0 = build_model("X/USDT", "4h", df, None, {"text": "x"})
    assert m0["hyblock"] == {"liq": [], "oi": []}


def test_tweets_chapter_embeds_images(tmp_path):
    """Posts externes (22/12) : texte échappé, image locale embarquée en data URI, image absente
    signalée sans bloquer, hôte non prévu refusé."""
    from PIL import Image
    from screener.interactive import _image_uri, tweets_html
    f = tmp_path / "i.png"
    Image.new("RGBA", (20, 10), (255, 0, 0, 255)).save(f)
    h = tweets_html([{"when": "21/12", "source": "X", "url": "https://x.com/a", "brief": "b",
                      "parts": [{"text": "l1\n<script>", "images": [{"src": str(f), "caption": "c"}]},
                                {"text": "l2", "images": [{"src": str(tmp_path / "absent.png"), "caption": "z"}]}]}])
    assert "data:image/jpeg;base64," in h and "&lt;script&gt;" in h and "<script>" not in h
    assert "Image non chargée : z" in h and 'href="https://x.com/a"' in h
    assert _image_uri("https://example.com/a.png") == ""
    assert tweets_html(None) == ""
    r = tweets_html([{"when": "a", "plan": True, "text": "x"}, {"when": "b", "text": "y"}])     # nouveau plan (23/12)
    assert r.count("★ Nouveau plan") == 1 and r.count('class="tw plan"') == 1


def test_post_age_from_paris_time():
    """Ancienneté des posts (23/12) : heure de Paris de `when` → UTC, année la plus proche du graphe."""
    from screener.interactive import _post_ts, tweets_html
    ref = pd.Timestamp("2027-01-02 08:00", tz="UTC")
    assert _post_ts("23/12 9h24 CET", ref) == int(pd.Timestamp("2026-12-23 08:24", tz="UTC").timestamp())
    assert _post_ts("02/01 14h38 CET", ref) == int(pd.Timestamp("2027-01-02 13:38", tz="UTC").timestamp())
    assert _post_ts("hier", ref) is None and _post_ts("23/12 9h24", None) is None
    h = tweets_html([{"when": "23/12 9h24 CET", "text": "x"}], "RL", ref)
    assert 'class="twage" data-ts="' in h and 'id="anc-RL"' in h


def test_layers_off_at_opening_except_bands():
    """À l'ouverture, seules les bandes sont affichées (26/12), les autres couches éteintes, et aucun choix n'est relu (23/12)."""
    assert "getItem('wy-theme')" in _TEMPLATE and _TEMPLATE.count("localStorage.getItem") == 1
    assert "let showLiq = false, showWall = false" in _TEMPLATE and "let showAllLv = false, showEv = false" in _TEMPLATE
    assert "showBands = true" in _TEMPLATE and "showCores = false" in _TEMPLATE and ">Bandes</button>" in _TEMPLATE and "lineVisible: showEv || showAllLv" in _TEMPLATE
    assert "showExt[p.id] = false" in _TEMPLATE
    assert ">CrypNuevo</button>" in _TEMPLATE and ">Eliz</button>" in _TEMPLATE and ">Événements</button>" in _TEMPLATE


def test_ext_paths_offsets_and_absence():
    """Tracés de CrypNuevo et d'Eliz (23/12) : décalages en bougies depuis la dernière, passés et futurs ;
    « 01/01 » relevé en décembre = année suivante ; sans probabilité ; un bouton chacun ; absents → rien."""
    from screener.interactive import ext_path_model
    idx = pd.date_range("2026-12-21 00:00", "2026-12-22 16:00", freq="4h", tz="UTC")
    m = ext_path_model({"crypnuevo_path": {"text": "CN 21/12", "points": [
        ["22/12 09:00", 44625], ["25/12 17:00", 50800]]}}, idx)      # 9h CET = 8h UTC
    assert m["pts"] == [[-2.0, 44625.0], [18.0, 50800.0]] and m["id"] == "CN"
    assert "prob" not in m
    e = ext_path_model({"eliz_path": {"points": [["22/12 17:00", 45000], ["01/01 17:00", 42000]]}}, idx, "eliz_path")
    assert e["id"] == "EL" and e["pts"][-1][0] == 60.0               # 10 jours, pas −355
    assert ext_path_model({}, idx) is None and ext_path_model({}, idx, "eliz_path") is None
    assert 'id="cnbtn"' in _TEMPLATE and 'id="elbtn"' in _TEMPLATE and 'id="rlbtn"' in _TEMPLATE and "EXT.forEach(E => drawExtPath(E, plotW));" in _TEMPLATE
    assert m["ctx"] == []
    # contexte de l'image (bande, ligne, moyenne) : mêmes décalages ; moyenne arrêtée à la date du post
    c = ext_path_model({"crypnuevo_path": {"points": [["22/12 09:00", 1], ["22/12 17:00", 2]], "context": [
        {"lo": 10, "hi": 12, "from": "22/12 09:00", "to": "23/12 17:00"},
        {"points": [["22/12 09:00", 5], ["22/12 17:00", 5]], "text": "x", "arrow": True},
        {"ema": 3, "from": "21/12 01:00", "to": "22/12 13:00"}]}}, idx, close=pd.Series(7.0, index=idx))["ctx"]
    assert (c[0]["k0"], c[0]["k1"], c[0]["lo"], c[0]["hi"]) == (-2.0, 6.0, 10.0, 12.0)
    assert c[1]["pts"] == [[-2.0, 5.0], [0.0, 5.0]] and c[1]["arrow"] and c[1]["text"] == "x"
    assert "color" not in c[0] and "fill" not in c[1]
    q = ext_path_model({"rlinda_path": {"color": "ink", "points": [["22/12 09:00", 1], ["22/12 17:00", 2]], "context": [
        {"lo": 1, "hi": 2, "from": "22/12 09:00", "to": "22/12 17:00", "fill": ["a", "b"], "color": "none"}]}}, idx, "rlinda_path")
    assert q["color"] == "ink" and q["ctx"][0]["fill"] == ["a", "b"] and q["ctx"][0]["color"] == "none"
    assert c[2]["pts"][-1] == [-1, 7.0] and c[2]["pts"][0] == [-10, 7.0]


def test_liquidation_bands_stop_where_price_passed():
    """Bandes jaunes (23/12) : interrompues à la bougie qui les traverse, coupées à la hauteur atteinte,
    prolongées si jamais touchées ; départ au dernier passage avant la carte (page seulement depuis le 27/12)."""
    from screener.interactive import hyblock_model, liq_pieces
    assert liq_pieces(100, 200, [(1, 90, 80), (2, 150, 90), (3, 180, 140)]) == [
        (100, 150, 2), (150, 180, 3), (180, 200, None)]
    assert liq_pieces(100, 200, [(1, 198, 50)]) == [(100, 200, 1)]          # reste < 5 % = consommé
    assert liq_pieces(100, 200, [(1, 160, 140)]) == [(100, 140, None), (140, 160, 1), (160, 200, None)]
    idx = pd.date_range("2026-12-20 00:00", periods=6, freq="4h", tz="UTC")
    df = pd.DataFrame({"high": [125, 105, 105, 105, 125, 105], "low": [100, 100, 100, 100, 100, 100.]}, index=idx)
    hb = {"at": "20/12 14:00", "liq": [{"text": "haut", "lo": 110, "hi": 120}, {"text": "bas", "lo": 80, "hi": 90}]}
    q = hyblock_model({"hyblock": hb}, df)["liq"]
    assert q[0]["i0"] == 0 and q[0]["rows"] == [[110, 120, 1.0, 4]]
    assert q[1]["i0"] is None and q[1]["rows"] == [[80, 90, 1.0, None]]


def test_xposts_keeps_own_photo_tweets():
    from screener.xposts import own_photos
    t = lambda i, who, media, txt="$BTC": {"id": i, "author": {"screen_name": who}, "text": txt,
        "created_at": "Tue Dec 22 22:28:13 +0000 2026", "media": {"all": media}}
    ph = [{"type": "photo", "url": "https://pbs.twimg.com/a.jpg"}]
    r = own_photos([t(1, "Eliz883", ph), t(2, "eliz883", []), t(3, "autre", ph), t(4, "eliz883", ph, "@x oui")], "eliz883")
    assert [p["id"] for p in r] == ["1"] and r[0]["url"] == "https://x.com/eliz883/status/1"


def test_ema_curves_4h_and_daily():
    """Bouton « EMA 50 » (23/12) : une valeur 1D par jour, posée sur sa dernière bougie 4h ; la bougie en cours
    prend le dernier cours du graphe ; rien de postérieur ; historique trop court ou unité plus fine → absente."""
    from screener.interactive import ema_curves
    h4 = pd.date_range("2026-06-01", periods=1200, freq="4h", tz="UTC")
    c4 = pd.Series(np.linspace(100, 200, 1200), index=h4)
    d1 = c4.resample("1D").last()
    df = pd.DataFrame({"close": c4.iloc[600:1003]})                       # s'arrête en cours de journée
    T = lambda ts: int(ts.timestamp())
    e4, ed = ema_curves(df, {"4h": c4, "1d": d1}, T)
    assert e4["text"] == "EMA 50 4h" and ed["text"] == "EMA 50 1D"
    assert e4["pts"][-1][1] == round(c4.iloc[:1003].ewm(span=50, adjust=False).mean().iloc[-1], 2)
    assert all(pd.Timestamp(t, unit="s").hour == 20 for t, _ in ed["pts"][:-1])
    assert ed["pts"][-1][0] == T(df.index[-1])
    live = d1[d1.index <= df.index[-1]].copy(); live.iloc[-1] = df["close"].iloc[-1]
    assert ed["pts"][-1][1] == round(live.ewm(span=50, adjust=False).mean().iloc[-1], 2)
    assert ema_curves(df, {"1d": d1.iloc[:60]}, T) == [] and ema_curves(df, None, T) == []
    daily = pd.DataFrame({"close": d1})
    assert [m["text"] for m in ema_curves(daily, {"4h": c4, "1d": d1}, T)] == ["EMA 50 1D"]


def test_chart_buttons_and_key_axis():
    """Événements masquables (ronds et noms), niveaux prolongés jusqu'à l'échelle, échelle réduite aux majeurs (23/12)."""
    assert 'id="evbtn"' in _TEMPLATE and 'id="emabtn"' in _TEMPLATE and "levelTails(plotW)" in _TEMPLATE
    assert "lastValueVisible: major || !KEYAX" in _TEMPLATE and "tickmarksFormatter" in _TEMPLATE


def test_no_8h_ema_in_confluences():
    """L'EMA 50 8h n'entre jamais dans les confluences, même fournie (Gauthier, 23/12)."""
    from screener.confluence import ema_levels
    ix = pd.date_range("2026-01-01", periods=200, freq="8h", tz="UTC")
    f = pd.DataFrame({"close": np.linspace(1, 2, 200)}, index=ix)
    assert [lv.meta["tf"] for lv in ema_levels({"4h": f, "8h": f, "1d": f})] == ["4h", "1d"]


def test_scenario_core_chapter_and_windowed_bands():
    """Cœurs par scénario (21/12) : le chapitre dit la zone du schéma, sa fenêtre et l'ordre ; les
    bandes des vues Scénarios sont posées sur leur fenêtre de temps."""
    df = _df()
    u = int(df.index[5].timestamp())
    notes = {"cores": [{"id": "C1", "scenario": "D1", "lo": 100.2, "hi": 100.6, "score": 2, "order": 100.4,
                        "zone": {"lo": 100, "hi": 101, "kind": "borne cassée", "why": "LPSY léger", "t0": 2, "t1": 5},
                        "ignored": ["sommets égaux 1h"],
                        "items": [{"family": "ob", "label": "bearish order block 4h", "lo": 100.2, "hi": 100.8,
                                   "draw": {"kind": "box", "t": u}}]}],
             "forecast": {"scenarios": [{"id": "D1", "prob": "50 %", "points": [[3, 100.5]]}],
                          "bands": [{"lo": 100, "hi": 101, "zone": True, "scen": "D1", "t0": 2, "t1": 5},
                                    {"lo": 100.2, "hi": 100.6, "core": "C1", "scen": "D1", "t0": 2, "t1": 5}]},
             "text": "### 5. Cœurs\n[[cores]]"}
    m = build_model("TEST/USDT", "1h", df, notes=notes, min_bars=10)
    h = m["text_html"]
    assert "Zone du schéma" in h and "LPSY léger" in h and "fenêtre" in h and "Ignorées hors zone" in h
    assert "D1 · Cœur" in h
    bands = m["proj"]["forecast"]["bands"]
    assert bands[0]["t0"] > m["candles"][-1]["time"] and bands[0]["t1"] > bands[0]["t0"]


def test_new_third_party_path_turns_its_button_red(tmp_path):
    """25/12 : tracé tiré d'un post plus récent que celui de l'analyse précédente → bouton en rouge."""
    from screener.interactive import ext_path_model, mark_new_paths, previous_notes
    pts = [["22/12 09:00", 1], ["22/12 17:00", 2]]
    prev = {"title": "A", "view": {"to": "23/12 21:00"}, "crypnuevo_path": {"text": "CrypNuevo, 22/12 20h01", "points": pts},
            "eliz_path": {"text": "Eliz, 21/12 10h44", "points": pts}}
    cur = {"title": "B", "view": {"to": "25/12 05:00"}, "crypnuevo_path": {"text": "CrypNuevo, 25/12 09h00", "points": pts},
           "eliz_path": {"text": "Eliz, 21/12 10h44", "points": [["22/12 09:00", 3], ["22/12 17:00", 2]]},   # relevé corrigé
           "rlinda_path": {"text": "RLinda, 25/12 08h00", "points": pts}}                                    # premier tracé
    m = mark_new_paths(cur, prev)
    assert [m[k]["new"] for k in ("crypnuevo_path", "eliz_path", "rlinda_path")] == [True, False, True]
    assert "new" not in cur["crypnuevo_path"] and mark_new_paths(cur, None) == cur
    idx = pd.date_range("2026-12-21 00:00", "2026-12-22 16:00", freq="4h", tz="UTC")
    assert ext_path_model(m, idx)["new"] and not ext_path_model(m, idx, "eliz_path")["new"]
    # l'analyse elle-même, déjà archivée, ne se compare pas à elle-même
    for name, n in (("2026-12-23_2100.json", prev), ("2026-12-25_0700.json", cur)):
        (tmp_path / name).write_text(json.dumps(n), encoding="utf-8")
    assert previous_notes(cur, str(tmp_path))["title"] == "A"
    assert "classList.add('fresh')" in _TEMPLATE and "header button.fresh" in _TEMPLATE


def _keys_notes(keys):
    return {"forecast": {"scenarios": [{"id": "D1", "prob": "50 %", "keys": keys, "points": []}]},
            "text": "### 4. Scénarios\n- {#D1}**D1** : trajet.\n[[keys: D1]]"}


def test_scenario_keys_graph_and_table():
    """26/12 : repères de structure d'un trajet (MSS, zone, jambe) et tableau « points clés », tirés
    de la même liste ; la bougie de cassure est lue sur le trajet."""
    df = _df()
    last = float(df["close"].iloc[-1])
    notes = _keys_notes([
        {"zone": [last + 1, last + 2], "at": [1, 3], "text": "LPSY", "why": "retracement de 12 345 points"},
        {"break": last - 2, "from": -5, "text": "MSS baissier", "why": "dernier creux <b>"},
        {"leg": [[-6, last + 3], [-1, last - 1]]},
        {"point": 8, "why": "vide"}])
    notes["forecast"]["scenarios"][0]["points"] = [[2, last + 1.5, "LPSY"], [8, last - 6, "SOW"]]
    m = build_model("X/USDT", "1h", df, notes=notes)
    p = m["proj"]["forecast"]["paths"][0]
    assert [q["kind"] for q in p["keys"]] == ["leg", "zone", "break", "point"]
    brk = p["keys"][2]
    val = {d["time"]: d["value"] for d in p["data"]}
    step = p["data"][1]["time"] - p["data"][0]["time"]
    t = p["data"][0]["time"] + brk["k"] * step
    assert brk["k0"] == -5 and not brk["up"] and val[t] < last - 2 <= val[t - step]
    h = m["text_html"]
    # clic sur une étape → flèche sur le graphe : sommet nommé de la zone (au-dessus), creux (au-dessous)
    assert p["keys"][1]["tip"][0] == 2 and p["keys"][1]["tip"][2] is False
    assert p["keys"][3]["tip"] == [8, last - 6, True] and p["keys"][3]["when"]
    assert [f'data-key="D1:{i}"' in h for i in range(4)] == [False, True, True, True]
    assert "Prix, date" not in h and "SOW" in h and "&lt;b&gt;" in h and "data-slot=\"keys-" not in h
    assert "12\u00a0345" in h


def test_scenario_keys_refuse_level_not_crossed():
    """Un repère que le trajet ne franchit pas, ou un point absent, est une erreur de notes."""
    df = _df()
    last = float(df["close"].iloc[-1])
    for bad in ({"break": last - 50, "from": -5, "text": "MSS"}, {"point": 3, "why": "x"}):
        notes = _keys_notes([bad])
        notes["forecast"]["scenarios"][0]["points"] = [[8, last + 6, "SOS"]]
        with pytest.raises(ValueError):
            build_model("X/USDT", "1h", df, notes=notes)


def test_scenario_key_zone_points_inside_its_prices():
    """La flèche d'une zone désigne un repère du trajet situé dans ses prix ; à défaut, l'extrême du trajet."""
    df = _df()
    last = float(df["close"].iloc[-1])
    notes = _keys_notes([{"zone": [last + 4, last + 8], "at": [1, 10], "text": "offre", "why": "x"}])
    notes["forecast"]["scenarios"][0]["points"] = [[3, last - 4, "test"], [8, last + 5], [12, last]]
    tip = build_model("X/USDT", "1h", df, notes=notes)["proj"]["forecast"]["paths"][0]["keys"][0]["tip"]
    assert tip[0] == 8 and tip[1] == last + 5 and not tip[2]


def test_one_line_style_per_sub_scenario():
    """27/12 : « dotted » et « dashed » tombaient tous les deux en tirets."""
    from screener.interactive import _scenario_style as st
    assert [st({"id": "D1", "style": k}) for k in ("solid", "dotted", "dashed", "dot")] == ["solid", "dot", "dash", "dot"]
    assert [st({"id": k}) for k in ("D1", "D2", "D3", "D4", "B")] == ["solid", "dot", "dash", "long", "solid"]
