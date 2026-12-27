from screener.tvalerts import PINE_PATH, alert_code, tv_period


def test_tv_period():
    assert tv_period("4h") == "240" and tv_period("15m") == "15" and tv_period("1d") == "D"
    assert tv_period("3d") == "3D" and tv_period("1h") == "60" and tv_period("x") == ""


def test_alert_code_from_notes():
    """Niveaux par leur tag, zones de toutes les entrées au même format (20/12), règles à 2 clôtures."""
    levels = {"N1": {"id": "N1", "tag": "UT", "price": 51100.0},
              "N3": {"id": "N3", "tag": "AR", "price": 48767.0},
              "N7": {"id": "N7", "tag": "ST", "price": 40833.0}}
    notes = {"entries": {"levels": ["N3", "N7"], "setups": [
                {"id": "S1", "side": "short", "zone": [51100, 50642], "verdict": "VERT"},
                {"id": "R2", "side": "short", "zone": [48600, 48767], "verdict": "ROUGE"}]},
             "alerts": {"rules": [{"name": "Invalidation", "price": 51100, "dir": "above"},
                                  {"name": "Confirmation", "price": 40833, "dir": "below"}]}}
    code = alert_code(notes, levels, "4h")
    assert code == ("WY1;TF=240;AR=48767;ST=40833;S1 short=50642-51100;R2 short=48600-48767;"
                    "Invalidation=51100>;Confirmation=40833<")
    # niveaux imposés par alerts.levels ; séparateurs retirés des noms
    code2 = alert_code({"alerts": {"levels": ["N1"], "zones": [{"id": "a;b=c", "lo": 1, "hi": 2.5}]}}, levels, "1h")
    assert code2 == "WY1;TF=60;UT=51100;a b c=1-2.5"
    assert alert_code({}, levels, "4h") == ""


def test_pine_script_parses_the_same_format():
    """Le script fixe lit bien les quatre formes du code (TF, niveau, zone, règle)."""
    pine = PINE_PATH.read_text(encoding="utf-8")
    # 1re ligne = version du script, pour la vérifier après le copier-coller (17/12) ;
    # elle doit être celle de scriptVer (notification « Alertes actives »)
    import re
    first = pine.splitlines()[0]
    ver = re.search(r'scriptVer = "([^"]+)"', pine).group(1)
    assert first.startswith("// Script Wyckoff") and f"version {ver} " in first
    assert pine.splitlines()[1] == "//@version=5"
    for frag in ('input.text_area', 'str.split(src, ";")', 'k == "TF"', 'str.endswith(v, ">")',
                 'str.contains(v, "-")', "alert.freq_once_per_bar_close", "alert.freq_once_per_bar)",
                 "barstate.isrealtime and not armed", "Alertes actives"):
        assert frag in pine


def test_alert_code_conditional_entry_name():
    """Entrée stratégique conditionnelle : la condition apparaît dans le nom de la zone (14/12)."""
    notes = {"entries": {"setups": [{"id": "S1b", "side": "short", "verdict": "ORANGE", "cond": "si SOW",
                                     "zone": [45649, 46067]}]}}
    assert "S1b short si SOW=45649-46067" in alert_code(notes, {}, "4h")


def test_alert_code_signals_and_boxes():
    """Signaux à surveiller (16/12) : prix franchi en clôture ou zone touchée, avec les contrôles
    (volume, spread, CLV, OI) ; rectangles annotés sans alerte ; le script Pine les lit."""
    from screener.tvalerts import signal_text
    sig = [{"name": "D2 cassure", "price": 43924, "dir": "below",
            "checks": {"vol_min": 1.3, "spread_min": 1.3, "clv_max": 0.3, "oi": "up"}},
           {"name": "D1 LPSY sec", "lo": 45649, "hi": 46185, "checks": {"vol_max": 0.85, "clv_max": 0.3}}]
    notes = {"alerts": {"signals": sig, "boxes": [{"text": "Compression", "lo": 43924, "hi": 45240, "color": "blue"}]}}
    code = alert_code(notes, {}, "4h")
    assert "!D2 cassure=43924<|v1.3|s1.3|c0.3|oi+" in code
    assert "!D1 LPSY sec=45649-46185|d0.85|c0.3" in code and "#Compression=43924-45240|blue" in code
    assert signal_text(sig[0]) == ("clôture sous 43 924 · à valider : volume ≥ ×1,3, spread ≥ 1,3 ATR, "
                                   "clôture basse (CLV ≤ 0,3), OI coin en hausse")
    pine = PINE_PATH.read_text(encoding="utf-8")
    assert 'str.startswith(k, "!")' in pine and 'str.startswith(k, "#")' in pine and '"_OI"' in pine


def test_alert_code_time_windows_from_scenarios():
    """Cadres posés sur leur fenêtre de temps (16/12) : entrée sur sa fenêtre de déclenchement
    probable (scénarios qui la déclenchent), signaux et rectangles sur leur `window` ; sans
    bordure dans le script ; shorts en rouge (20/12)."""
    fc = {"scenarios": [{"id": "A1", "prob": "12 %", "points": [[4, 42000.0], [8, 40500.0], [10, 42400.0]]}]}
    notes = {"forecast": fc, "entries": {"setups": [
        {"id": "L1", "side": "long", "entry": 41800, "stop": 40200, "target": 45649, "verdict": "VERT",
         "zone": [40833, 42000], "scenarios": {"A1": "ok"}, "scen_at": {"A1": 9}}]},
        "alerts": {"boxes": [{"text": "Plancher", "lo": 40833, "hi": 42000, "window": [-30, 40]}]}}
    ctx = {"t_last": 1_000_000, "step": 14400, "last": 44240.0}
    code = alert_code(notes, {}, "4h", ctx)
    assert f"L1 long=40833-42000@{1_000_000 + 8 * 14400}-{1_000_000 + 13 * 14400}" in code
    assert f"#Plancher=40833-42000@{1_000_000 - 30 * 14400}-{1_000_000 + 41 * 14400}" in code
    assert "L1 long=40833-42000;" in alert_code(notes, {}, "4h") + ";"        # sans contexte : pas de fenêtre
    pine = PINE_PATH.read_text(encoding="utf-8")
    assert "xloc = xloc.bar_time" in pine and "border_color = color(na)" in pine
    # 20/12-f : shorts en rouge, longs en vert ; plus d'infos-bulles ; code collé deux fois lu une fois
    assert 'str.contains(nmZ, " short")' in pine and "color.red : lg and not sh ? color.green" in pine
    assert 'str.split(code, "WY1;")' in pine and "array.includes(seen, kk)" in pine
    # 20/12-g : alerte au contact d'une bande clé, en cours de bougie, au premier contact
    i = pine.find("nbA = array.size(bdLo)")
    assert i > 0 and "touchée" in pine[i:i + 900] and "alert.freq_once_per_bar)" in pine[i:i + 900]
    # 20/12-h : sous-scénarios tous tracés, ou un seul par famille ; sous-scénario 1 en noir, les autres en gris
    assert 'subA    = input.string("tous"' in pine and 'sub == subD' in pine
    # 20/12-i : trait selon le sous-scénario (1 plein, 2 pointillés, 3 tirets), plus selon la famille
    assert 'stl = sub == "2" or sub == "4" ? line.style_dotted : sub == "3" ? line.style_dashed : line.style_solid' in pine
    # 21/12-a : bande secondaire « |m », plus pâle
    assert 'array.push(bdMin, str.contains(v, "|m"))' in pine and "mn ? 94 : 88" in pine
    assert "tooltip" not in pine and "ⓘ" not in pine


def test_alert_code_merges_identical_zones():
    """Deux entrées de même zone et même couleur = un seul cadre (S2 / L2 au prix, 17/12)."""
    notes = {"entries": {"setups": [
        {"id": "S2", "side": "short", "zone": [43600, 43960], "verdict": "ROUGE"},
        {"id": "L2", "side": "long", "zone": [43960, 43600], "verdict": "ROUGE"},
        {"id": "S1c", "side": "short", "zone": [44000, 44436], "verdict": "ORANGE"}]}}
    code = alert_code(notes, {}, "4h")
    assert "S2 short / L2 long=43600-43960" in code
    assert code.count("43600-43960") == 1 and "S1c short=44000-44436" in code


def test_alert_code_infos_and_scenario_paths():
    """Trajets des scénarios (« ~ »), sous la limite Pine (17/12) ; plus d'infos-bulles (« ^ », 20/12)."""
    from screener.tvalerts import CODE_MAX
    fc = {"scenarios": [
        {"id": "D1", "prob": "60 %", "label": "Rejet tient", "points": [[1, 98, ""], [3, 94, "SC"]]},
        {"id": "B", "prob": "40 %", "label": "Phase B", "points": [[2, 104, ""]]}]}
    notes = {"forecast": fc, "entries": {"setups": [
        {"id": "S1", "side": "short", "zone": [101, 103], "verdict": "VERT", "score": "9/9",
         "entry": 102, "stop": 105, "target": 94, "cut": "clôture au-dessus de 103",
         "scenarios": {"D1": "ok", "B": "stop"}}]}}
    ctx = {"t_last": 1000, "step": 100, "last": 100.0}
    code = alert_code(notes, {}, "4h", ctx)
    assert "S1 short=101-103@" in code and "^" not in code
    assert "~D1 60 %=1000/100|0:100,1:98,3:94:SC;" in code + ";"
    assert code.index("~D1") < code.index("~B 40 %")          # ordre des notes : D1 tracé par défaut
    assert len(code) <= CODE_MAX


def test_alert_code_light():
    """20/12 : code allégé. Un niveau tracé par un signal n'est pas repris ; un signal de zone qui
    recouvre une entrée prend ses bornes (un seul cadre) ; `alerts.paths` choisit les trajets."""
    levels = {"N1": {"id": "N1", "tag": "LPS", "price": 46148.0}, "N3": {"id": "N3", "tag": "AR", "price": 48767.0}}
    fc = {"scenarios": [{"id": "A1", "prob": "32 %", "points": [[1, 46500, ""]]},
                        {"id": "A2", "prob": "13 %", "points": [[1, 46400, ""]]},
                        {"id": "D1", "prob": "16 %", "points": [[1, 46450, ""]]}]}
    notes = {"forecast": fc, "entries": {"setups": [{"id": "L1b", "side": "long", "zone": [45759, 45787]}]},
             "alerts": {"levels": ["N1", "N3"], "paths": ["A1", "D1"],
                        "signals": [{"name": "D1 sous le LPS", "price": 46148, "dir": "below"},
                                    {"name": "A2 LPS profond", "lo": 45649, "hi": 45875}]}}
    code = alert_code(notes, levels, "4h", {"t_last": 1000, "step": 100, "last": 46500.0})
    assert ";LPS=46148" not in code and ";AR=48767" in code and "!D1 sous le LPS=46148<" in code
    assert "!A2 LPS profond=45759-45787" in code
    assert "~A1 32 %" in code and "~D1 16 %" in code and "~A2" not in code


def test_alert_code_bands():
    """20/12 : bandes clés de structure haute « %Nom=bas-haut », tracées en bleu clair par le script."""
    code = alert_code({"alerts": {"bands": [{"text": "AR + Fib 0,786", "lo": 48396, "hi": 48903}]}}, {}, "4h")
    assert code == "WY1;TF=240;%AR + Fib 0,786=48396-48903"
    # 21/12 : bande secondaire (rank minor) → « |m »
    code2 = alert_code({"alerts": {"bands": [{"text": "SC loc.", "lo": 43675, "hi": 43913, "rank": "minor"}]}}, {}, "4h")
    assert code2 == "WY1;TF=240;%SC loc.=43675-43913|m"
    pine = PINE_PATH.read_text(encoding="utf-8")
    assert 'str.startswith(k, "%")' in pine and "extend = extend.both" in pine and "showBd" in pine


def _setups():
    c = lambda p, d, n=1, **k: dict(price=p, dir=d, closes=n, **k)
    return [
        {"id": "S1", "side": "short", "cond": "si réintégration + MSS", "zone": [51359, 51867], "entry": 51613, "stop": 52650,
         "target": 48767, "verdict": "VERT", "score": "9/9", "trigger": {"mss": True, "back": c(51100, "below"), "cut": c(51867, "above", 2)}},
        {"id": "S1b", "side": "short", "cond": "si clôture < 48 201", "zone": [48623, 48767], "entry": 48655, "stop": 49860,
         "target": 46133, "verdict": "ORANGE", "score": "8/9", "trigger": {"before": c(48201, "below", vol_min=1.3), "cut": c(48767, "above")}},
        {"id": "S2", "side": "short", "cond": "si volume sec + MSS", "zone": [49935, 50013], "entry": 49974, "stop": 51080,
         "target": 48767, "verdict": "ROUGE", "score": "7/9", "trigger": {"mss": True, "vol_max": .85, "cut": c(50299, "above")}},
        {"id": "L9", "side": "long", "zone": [1, 2]}]


def test_alert_code_complete_entry():
    """26/12 : une entrée qui porte un `trigger` est écrite en entier ; sans `trigger`, ancien format."""
    code = alert_code({"entries": {"setups": _setups()}}, {}, "4h", {"t_last": 1000, "t_plan": 1100, "step": 100})
    assert code.startswith("WY1;TF=240@1100;")
    assert ("S1 short si réintégration + MSS=51359-51867|e51613|x52650|t48767|m|b51100<1|k51867>2|gVERT 9/9|Azqhc") in code
    assert "S1b short si clôture < 48 201=48623-48767|e48655|x49860|t46133|p48201<1,1.3|k48767>1|gORANGE 8/9|Asc" in code
    assert "S2 short si volume sec + MSS=49935-50013|e49974|x51080|t48767|m|d0.85|k50299>1|gROUGE 7/9|Azqhc" in code
    assert ";L9 long=1-2" in code


def test_alert_parts_keep_ticked_entries_only():
    """Le code sans les morceaux d'une entrée garde tout le reste (niveaux, règles, bandes, trajets)."""
    from screener.tvalerts import CODE_MAX, alert_entries, alert_parts
    notes = {"entries": {"setups": _setups()}, "alerts": {"rules": [{"name": "Inv", "price": 51100, "dir": "above"}],
             "bands": [{"text": "UT", "lo": 50642, "hi": 51100}]}}
    parts = alert_parts(notes, {}, "4h")
    assert [p["e"] for p in parts if "e" in p] == ["S1", "S1b", "S2"]
    rest = ";".join(p["t"] for p in parts if "e" not in p)
    assert rest == "WY1;TF=240;L9 long=1-2;Inv=51100>;%UT=50642-51100" and len(alert_code(notes, {}, "4h")) <= CODE_MAX
    ent = {e["id"]: e for e in alert_entries(notes, "4h")}
    assert [k for k, _ in ent["S2"]["steps"]] == ["z", "m", "c"] and ent["S2"]["r"] == 1.1
    assert [k for k, _ in ent["S1b"]["steps"]] == ["p", "s", "c"] and ent["S1b"]["flags"] == "sc"
    assert "puis clôture 4h sous 51 100" in dict(ent["S1"]["steps"])["m"]
    # zones écrites à la main : pas de suivi d'entrée
    assert alert_entries({**notes, "alerts": {"zones": []}}, "4h") == []


def test_pine_follows_entries():
    """Le script lit chaque champ de l'entrée complète, a une case par entrée et suit le MSS en 15m / 1h."""
    pine = PINE_PATH.read_text(encoding="utf-8")
    for f in "extdmgA":
        assert f'if f == "{f}"' in pine
    assert 'f == "p" or f == "b" or f == "k"' in pine
    for i in ("S1", "S1b", "S1c", "S2", "S2b", "S2c", "L1", "L1b", "L1c", "L2", "L2b", "L2c", "Autres entrées"):
        assert f'input.bool(true, "{i}"' in pine
    assert pine.count("request.security_lower_tf(syminfo.tickerid,") == 2 and "ENTRÉE POSSIBLE" in pine
    # chaque bougie traitée une seule fois : état gardé entre deux variations du cours
    assert "varip float[] seenT" in pine and "varip bool[]   xMss" in pine
    # une règle ne doit pas avaler une entrée dont le texte finit par < ou >
    assert 'not str.contains(v, "|") and (str.endswith(v, ">")' in pine


def test_page_alert_panel():
    """Panneau de la page : une case par entrée, une par alerte, prix insécables."""
    from screener.interactive import tv_panel
    from screener.tvalerts import alert_entries
    h = tv_panel(alert_entries({"entries": {"setups": _setups()}}, "4h"))
    assert h.count("data-tve=") == 3 and h.count('data-tvf="S2:') == 4 and h.count('data-tvf="S1b:') == 2
    assert "49\u00a0974" in h and 'data-tve="S2" checked' not in h and tv_panel([]) == ""


def test_no_liquidations_in_code_and_script():
    """27/12 : amas de liquidations absents du code ; le script ignore ceux d'un ancien code."""
    notes = {"alerts": {"bands": [{"text": "Zone", "lo": 1, "hi": 2}]}}
    ctx = {"t_last": 0, "step": 14400, "liq": [{"text": "Liq", "lo": 3, "hi": 4, "t0": 1, "tmap": 2}]}
    code = alert_code(notes, {}, "4h", ctx)
    assert "%Zone=1-2" in code and "Liq" not in code and "|j" not in code
    pine = PINE_PATH.read_text(encoding="utf-8")
    assert 'if not na(hi) and not str.contains(v, "|j")' in pine and "lqBox" not in pine


def test_pine_band_name_is_right_aligned_box_text():
    pine = PINE_PATH.read_text(encoding="utf-8")
    assert "text = array.get(bdText, i)" in pine and "text_halign = text.align_right" in pine
