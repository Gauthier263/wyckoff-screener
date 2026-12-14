from screener.tvalerts import PINE_PATH, alert_code, tv_period


def test_tv_period():
    assert tv_period("4h") == "240" and tv_period("15m") == "15" and tv_period("1d") == "D"
    assert tv_period("3d") == "3D" and tv_period("1h") == "60" and tv_period("x") == ""


def test_alert_code_from_notes():
    """Niveaux par leur tag, zones de toutes les entrées (rouges marquées), règles à 2 clôtures."""
    levels = {"N1": {"id": "N1", "tag": "UT", "price": 51100.0},
              "N3": {"id": "N3", "tag": "AR", "price": 48767.0},
              "N7": {"id": "N7", "tag": "ST", "price": 40833.0}}
    notes = {"entries": {"levels": ["N3", "N7"], "setups": [
                {"id": "S1", "side": "short", "zone": [51100, 50642], "verdict": "VERT"},
                {"id": "R2", "side": "short", "zone": [48600, 48767], "verdict": "ROUGE"}]},
             "alerts": {"rules": [{"name": "Invalidation", "price": 51100, "dir": "above"},
                                  {"name": "Confirmation", "price": 40833, "dir": "below"}]}}
    code = alert_code(notes, levels, "4h")
    assert code == ("WY1;TF=240;AR=48767;ST=40833;S1 short=50642-51100;R2 short rouge=48600-48767;"
                    "Invalidation=51100>;Confirmation=40833<")
    # niveaux imposés par alerts.levels ; séparateurs retirés des noms
    code2 = alert_code({"alerts": {"levels": ["N1"], "zones": [{"id": "a;b=c", "lo": 1, "hi": 2.5}]}}, levels, "1h")
    assert code2 == "WY1;TF=60;UT=51100;a b c=1-2.5"
    assert alert_code({}, levels, "4h") == ""


def test_pine_script_parses_the_same_format():
    """Le script fixe lit bien les quatre formes du code (TF, niveau, zone, règle)."""
    pine = PINE_PATH.read_text(encoding="utf-8")
    assert pine.startswith("//@version=5")
    for frag in ('input.text_area', 'str.split(code, ";")', 'k == "TF"', 'str.endswith(v, ">")',
                 'str.contains(v, "-")', "alert.freq_once_per_bar_close", "alert.freq_once_per_bar)",
                 "barstate.isrealtime and not armed", "Alertes actives"):
        assert frag in pine


def test_alert_code_conditional_entry_name():
    """Entrée stratégique conditionnelle : la condition apparaît dans le nom de la zone (14/12)."""
    notes = {"entries": {"setups": [{"id": "S1b", "side": "short", "verdict": "ORANGE", "cond": "si SOW",
                                     "zone": [45649, 46067]}]}}
    assert "S1b short si SOW=45649-46067" in alert_code(notes, {}, "4h")
