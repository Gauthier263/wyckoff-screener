"""Alertes TradingView d'une analyse : code d'une ligne pour le script Pine fixe.

Le script `tradingview/wyckoff_alertes.pine` est installé une seule fois dans TradingView. À
chaque analyse, la page fournit un **code d'alertes** (bouton « Copier ») que Gauthier colle
dans le paramètre de l'indicateur, puis il recrée une seule alerte (« Tout appel de fonction
alert() »). Aucun niveau à saisir.

Format : ``WY1;TF=240;AR=48767;S1 short=50642-51100;Invalidation=51100>`` (cf. le script).
Contenu, depuis les notes :
- ``alerts.levels`` (IDs de niveaux ; défaut : ``entries.levels``) → niveaux franchis en clôture ;
- ``alerts.zones`` ``[{"id", "lo", "hi"}]`` (défaut : ``zone`` de chaque entrée, toutes au même
  format, « S1 short », « L1b long si MSS 1h », depuis le 20/12 ; le verdict est dans l'info-bulle) →
  zones d'entrée ; une entrée qui porte un `trigger` (26/12) est écrite en entier (ordre, stop, cible, MSS,
  conditions, annulation, garde-fou ; cf. `entry_token`) et suivie par le script jusqu'à « entrée possible » ;
- ``alerts.rules`` ``[{"name", "price", "dir": "above"|"below"}]`` → 2 clôtures au-delà ;
- ``alerts.signals`` (16/12) ``[{"name", "price", "dir"} | {"name", "lo", "hi"}, "checks": {…}]`` →
  **signaux à surveiller** : à la clôture qui franchit le prix (ou qui touche la zone), l'alerte
  écrit ce qu'il faut valider et la valeur mesurée sur la bougie (volume ×, spread en ATR, CLV,
  ΔOI coin), avec le compte « 3/4 » ; ``checks`` : ``vol_min``, ``vol_max`` (volume sec),
  ``spread_min``, ``clv_max``, ``clv_min``, ``oi`` (« up » / « down ») ;
- ``alerts.boxes`` (16/12) ``[{"text", "lo", "hi", "color"}]`` → rectangles annotés sur le graphe
  (compression, plancher…), sans alerte.
"""
from __future__ import annotations

import re
from pathlib import Path

PINE_PATH = Path(__file__).resolve().parent.parent / "tradingview" / "wyckoff_alertes.pine"

_TF = {"m": "", "h": 60, "d": "D", "w": "W"}


def tv_period(timeframe: str) -> str:
    """Unité ccxt (« 4h », « 15m », « 1d ») → période TradingView (« 240 », « 15 », « D »)."""
    m = re.fullmatch(r"(\d+)([mhdw])", timeframe.strip().lower())
    if not m:
        return ""
    n, u = int(m.group(1)), m.group(2)
    if u == "m":
        return str(n)
    if u == "h":
        return str(n * 60)
    return ("" if n == 1 else str(n)) + _TF[u]


def _name(s: str) -> str:
    """Nom sûr pour le code : sans « ; » ni « = » (séparateurs)."""
    return re.sub(r"[;=]", " ", str(s)).strip()


def _px(v: float) -> str:
    v = float(v)
    return str(int(v)) if v.is_integer() else f"{v:g}"


_CHECK = (("vol_min", "v"), ("vol_max", "d"), ("spread_min", "s"), ("clv_max", "c"), ("clv_min", "C"))


def _when(win, ctx) -> str:
    """« @t0-t1 » (secondes UTC) : fenêtre de temps d'un cadre, depuis des décalages en bougies."""
    if not win or not ctx or "t_last" not in ctx:
        return ""
    t, st = int(ctx["t_last"]), int(ctx.get("step", 3600))
    return f"@{t + int(win[0]) * st}-{t + (int(win[1]) + 1) * st}"


def signal_token(sg: dict, ctx: dict | None = None) -> str:
    """Signal → « !Nom=43924<|v1.3|s1.3|c0.3|oi+ » (prix franchi en clôture, > au-dessus, < sous)
    ou « !Nom=45649-46185|d0.85|c0.3 » (zone touchée par une bougie close)."""
    head = (f'{_px(sg["lo"])}-{_px(sg["hi"])}{_when(sg.get("window"), ctx)}' if "lo" in sg
            else f'{_px(sg["price"])}{">" if sg.get("dir") == "above" else "<"}')
    ck = sg.get("checks") or {}
    parts = [f"{c}{ck[k]:g}" for k, c in _CHECK if ck.get(k) is not None]
    if ck.get("oi") in ("up", "down"):
        parts.append("oi+" if ck["oi"] == "up" else "oi-")
    return f'!{_name(sg["name"]).replace("|", " ")}=' + "|".join([head] + parts)


def signal_text(sg: dict) -> str:
    """Lecture humaine d'un signal (page) : « clôture 4h sous 43 924 · à valider : volume ≥ ×1,3… »."""
    sp = lambda v: f"{float(v):,.0f}".replace(",", " ")
    fr = lambda v: f"{v:g}".replace(".", ",")
    trig = (f'bougie qui touche {sp(sg["lo"])}–{sp(sg["hi"])}' if "lo" in sg else
            f'clôture {"au-dessus de" if sg.get("dir") == "above" else "sous"} {sp(sg["price"])}')
    ck, v = sg.get("checks") or {}, []
    if ck.get("vol_min") is not None: v.append(f"volume ≥ ×{fr(ck['vol_min'])}")
    if ck.get("vol_max") is not None: v.append(f"volume ≤ ×{fr(ck['vol_max'])} (sec)")
    if ck.get("spread_min") is not None: v.append(f"spread ≥ {fr(ck['spread_min'])} ATR")
    if ck.get("clv_max") is not None: v.append(f"clôture basse (CLV ≤ {fr(ck['clv_max'])})")
    if ck.get("clv_min") is not None: v.append(f"clôture haute (CLV ≥ {fr(ck['clv_min'])})")
    if ck.get("oi") == "up": v.append("OI coin en hausse")
    if ck.get("oi") == "down": v.append("OI coin en baisse")
    return trig + (" · à valider : " + ", ".join(v) if v else "") + (f' · {sg["note"]}' if sg.get("note") else "")


CODE_MAX = 4000      # une chaîne Pine ne dépasse pas 4 096 caractères : le code d'alertes reste dessous


def _info(s: str) -> str:
    """Texte d'info-bulle sûr pour le code : sans séparateur (« ; », « ^ », « ~ », « | »), lignes
    jointes par « ¦ » (le script les remet à la ligne)."""
    return re.sub(r"[;^~|]", " ", str(s)).replace("=", ":").strip()


def _sp(v: float) -> str:
    return f"{float(v):,.0f}".replace(",", " ")


def entry_info(st: dict, notes: dict) -> str:
    """Info-bulle d'une entrée (17/12) : prix, R, verdict, probabilités, scénarios, coupe."""
    from .interactive import entry_stats, scenario_probs
    if not all(k in st for k in ("entry", "stop", "target")):
        return ""
    e, s_, t = float(st["entry"]), float(st["stop"]), float(st["target"])
    r = abs(t - e) / abs(s_ - e)
    lines = [f"Entrée {_sp(e)} · stop {_sp(s_)} · cible {_sp(t)} · " + f"{r:.2f} R".replace(".", ",")]
    v = " ".join(x for x in (str(st.get("verdict", "")), str(st.get("score", ""))) if x)
    if v:
        lines.append(v)
    stt = entry_stats(st, scenario_probs(notes.get("forecast")))
    if stt:
        lines.append(f"Déclenchement {stt['trig']:.0f} % · réussite {stt['win'] * 100:.0f} % · espérance "
                     + f"{stt['ev']:+.1f} R".replace(".", ",").replace("-", "−"))
    m = st.get("scenarios")
    if isinstance(m, dict):
        def has(v, want):
            if isinstance(v, dict):
                return want in v
            if isinstance(v, (list, tuple)):
                return v[0] == want
            return v == want
        ok = [k for k, v in m.items() if k != "autres" and has(v, "ok")]
        ko = [k for k, v in m.items() if k != "autres" and has(v, "stop")]
        if ok or ko:
            lines.append("Réussit : " + (" ".join(ok) or "aucun") + " · stop : " + (" ".join(ko) or "aucun"))
    if st.get("cut"):
        lines.append(f"Couper : {st['cut']}")
    return "¦".join(_info(x) for x in lines)


def scenario_tokens(fc: dict | None, ctx: dict | None) -> list[str]:
    """Trajets des scénarios (17/12) : « ~D1 27 %=t0/pas|0:45246,1:44800,2:44300:LPSY… » (sans libellé
    d'info-bulle depuis le 20/12).
    t0 = ouverture de la dernière bougie (s UTC), pas = durée d'une bougie, puis décalage:prix[:repère].
    Triés du plus probable au moins probable (on retire par la fin si le code est trop long)."""
    if not fc or not ctx or "t_last" not in ctx:
        return []
    from .interactive import scenario_probs
    probs = scenario_probs(fc)
    out = []
    for sc in fc.get("scenarios", []):
        pts = [f"0:{_px(round(float(ctx.get('last', 0))))}"]
        for p in sc.get("points", []):
            lbl = re.sub(r"[;^~|,:=]", " ", str(p[2])).strip() if len(p) > 2 and p[2] else ""
            pts.append(f"{int(p[0])}:{_px(round(float(p[1])))}" + (f":{lbl}" if lbl else ""))
        sid = str(sc.get("id", ""))
        name = _name(f"{sid} {sc.get('prob', '')}").replace("|", " ")
        out.append((probs.get(sid, 0.0), f"~{name}={int(ctx['t_last'])}/{int(ctx.get('step', 3600))}|"
                    + ",".join(pts)))                 # plus d'info-bulle (20/12)
    return out


def _pick_scenarios(toks: list, room: int) -> list[str]:
    """Trajets gardés : du plus probable au moins probable tant qu'il reste de la place, rendus
    dans l'ordre des notes (le premier, D1, reste le trajet affiché par défaut)."""
    keep, used = set(), 0
    for i, (_, t) in sorted(enumerate(toks), key=lambda x: -x[1][0]):
        if used + 1 + len(t) <= room:
            keep.add(i)
            used += 1 + len(t)
    return [t for i, (_, t) in enumerate(toks) if i in keep]


def merge_zones(zones: list[dict]) -> list[dict]:
    """Réunit les entrées qui ont exactement la même zone et la même couleur (17/12 : S2 short et
    L2 long au prix s'écrivaient l'un sur l'autre) : un seul cadre « S2 short / L2 long rouge »,
    sur l'union de leurs fenêtres de temps."""
    out: list[dict] = []
    for z in zones:
        red = " rouge" in f" {z['id']}"
        twin = next((o for o in out if (o["lo"], o["hi"]) == (z["lo"], z["hi"]) and o["_red"] == red), None)
        if twin is None:
            out.append(dict(z, _red=red))
            continue
        strip = (lambda n: n.replace(" rouge", "")) if red else (lambda n: n)
        twin["id"] = f"{strip(twin['id'])} / {strip(z['id'])}" + (" rouge" if red else "")
        if z.get("info"):
            twin["info"] = "¦¦".join(x for x in (twin.get("info"), z["info"]) if x)
        w1, w2 = twin.get("window"), z.get("window")
        twin["window"] = (min(w1[0], w2[0]), max(w1[1], w2[1])) if w1 and w2 else (w1 or w2)
    return [{k: v for k, v in z.items() if k != "_red"} for z in out]


def entry_flags(st: dict) -> str:
    """Alertes possibles d'une entrée complète : z zone, q MSS 15m, h MSS 1h, c annulation ; sans MSS,
    s « entrée possible » au contact de la zone."""
    return "zqhc" if (st.get("trigger") or {}).get("mss") else "sc"


def _close_cond(c: dict) -> str:
    """{"price", "dir", "closes", "vol_min"} → « 48201<1,1.3 »."""
    return (f'{_px(c["price"])}{">" if c.get("dir") == "above" else "<"}{int(c.get("closes", 1))}'
            + (f',{c["vol_min"]:g}' if c.get("vol_min") is not None else ""))


def entry_token(st: dict, window, ctx: dict | None) -> str:
    """Entrée complète (26/12, champ `trigger` des notes) : « S2 short si volume sec + MSS=49935-50013@t0-t1|
    e49974|x51080|t48767|m|d0.85|k50299>1|gROUGE 7/9|Azqhc ». Le script suit alors ses conditions et
    alerte « entrée possible » quand elles sont réunies. `trigger` : `mss` (cassure de structure 15m ou 1h après
    le contact de la zone), `vol_max` (volume sec), `before` (condition préalable en clôture), `back`
    (réintégration en clôture), `cut` (annulation en clôture)."""
    tr = st["trigger"]
    name = " ".join(x for x in (st.get("id", ""), st.get("side", ""), st.get("cond", "")) if x)
    out = [f'{_name(name).replace("|", " ")}={_px(min(st["zone"]))}-{_px(max(st["zone"]))}{_when(window, ctx)}',
           f'e{_px(st["entry"])}', f'x{_px(st["stop"])}', f't{_px(st["target"])}']
    if tr.get("mss"):
        out.append("m")
    if tr.get("vol_max") is not None:
        out.append(f'd{tr["vol_max"]:g}')
    out += [k + _close_cond(tr[f]) for k, f in (("p", "before"), ("b", "back"), ("k", "cut")) if tr.get(f)]
    v = " ".join(x for x in (str(st.get("verdict", "")), str(st.get("score", ""))) if x)
    if v:
        out.append("g" + _name(v).replace("|", " "))
    return "|".join(out + ["A" + entry_flags(st)])


LOCAL_FLAGS = "bulnc"      # b BC et plage formée, u UTAD, l LPSY après UTAD, n LPSY sans UTAD, c annulation


def local_specs(notes: dict) -> list[dict]:
    """`alerts.local` des notes : une zone, ou une liste de zones (28/12)."""
    lc = (notes.get("alerts") or {}).get("local")
    return [lc] if isinstance(lc, dict) else list(lc or [])


def local_token(lc: dict, t_from: float | None = None) -> str:
    """Distribution locale sous une résistance (27/12, `alerts.local` des notes) : « &DL Zone UT=50642-51100|
    s767|t48767|T46133|k51100>2|Abulnc ». s = points du stop au-dessus du sommet, t / T = cibles.
    `t_from` (« f… ») : lue depuis cette heure (`from` des notes), pour une plage née avant le plan. (28/12) `unit`: "15m" → « u15 » (plage mesurée en
    ATR 15m, sinon 1h) ; `stop_min` → « x… » (stop jamais plus bas que ce prix)."""
    out = [f'&{_name(lc["id"] + " " + lc.get("text", "")).replace("|", " ")}={_px(lc["lo"])}-{_px(lc["hi"])}',
           f's{_px(lc["stop_add"])}', f't{_px(lc["target"])}']
    if lc.get("target2") is not None:
        out.append(f'T{_px(lc["target2"])}')
    if t_from is not None:
        out.append(f"f{int(t_from)}")
    if lc.get("unit") == "15m":
        out.append("u15")
    if lc.get("stop_min") is not None:
        out.append(f'x{_px(lc["stop_min"])}')
    if lc.get("cut"):
        out.append("k" + _close_cond(lc["cut"]))
    return "|".join(out + ["A" + LOCAL_FLAGS])


def _complete(st: dict) -> bool:
    return bool(st.get("trigger") and st.get("zone") and all(k in st for k in ("entry", "stop", "target")))


def alert_code(notes: dict, levels: dict[str, dict], timeframe: str, ctx: dict | None = None) -> str:
    """Code d'alertes d'une ligne, toutes entrées comprises (cf. `alert_parts`)."""
    return ";".join(p["t"] for p in alert_parts(notes, levels, timeframe, ctx))


def alert_parts(notes: dict, levels: dict[str, dict], timeframe: str, ctx: dict | None = None) -> list[dict]:
    """Morceaux du code d'alertes, dans l'ordre : [{"t": texte, "e": ID d'entrée ou absent}]. La page
    garde les morceaux des entrées cochées et recompose le code (26/12). Vide si rien à surveiller.
    `levels` = niveaux du modèle par ID (avec `tag` et `price`). `ctx` (16/12) = {"t_last" :
    ouverture de la dernière bougie en secondes UTC, "step" : durée d'une bougie, "last" : dernier
    cours} : les cadres reçoivent alors leur fenêtre de temps (« @t0-t1 ») — entrées sur leur
    fenêtre de déclenchement probable, signaux et rectangles sur leur `window` en bougies."""
    spec = notes.get("alerts") or {}
    entries = notes.get("entries") or {}
    parts = ["WY1"]
    own: dict[int, str] = {}               # rang du morceau → entrée
    tf = tv_period(timeframe)
    full = [st for st in entries.get("setups", []) if _complete(st)] if spec.get("zones") is None else []
    if tf:
        # heure du plan (`alerts.from`, sinon la dernière bougie) : ce qui s'est passé avant ne compte pas pour les entrées suivies (26/12)
        parts.append(f"TF={tf}" + (f"@{int(ctx.get('t_plan') or ctx['t_last'])}" if (full or spec.get("local")) and ctx and "t_last" in ctx else ""))
    # (20/12) code allégé : un niveau déjà tracé par un signal (même prix) n'est pas repris
    sig_px = {round(float(sg["price"])) for sg in spec.get("signals", []) if "price" in sg}
    for i in spec.get("levels") or entries.get("levels", []):
        lv = levels.get(i)
        if lv and round(float(lv["price"])) not in sig_px:
            parts.append(f"{_name(lv.get('tag') or lv['id'])}={_px(lv['price'])}")
    zones = spec.get("zones")
    if zones is None:                      # toutes les entrées qui ont une zone, même format (20/12 :
        # plus de marque « rouge », primaires et secondaires comme S1 / L1 ; le verdict reste dans
        # l'info-bulle) ; « cond » (entrée conditionnelle) s'ajoute au nom : « S1b short si SOW »
        from .interactive import entry_window
        win = lambda st: (entry_window(st, notes.get("forecast"), float(ctx["last"]))
                          if ctx and "last" in ctx and all(k in st for k in ("entry", "stop", "target")) else None)
        for st in full:
            own[len(parts)] = str(st["id"])
            parts.append(entry_token(st, win(st), ctx))
        zones = [dict(id=" ".join(x for x in (st.get("id", ""), st.get("side", ""),
                                               st.get("cond", "")) if x),
                      lo=min(st["zone"]), hi=max(st["zone"]),
                      window=win(st),
                      info="")                       # plus d'infos-bulles (20/12 : illisibles sur téléphone)
                 for st in entries.get("setups", []) if st.get("zone") and not _complete(st)]
    for z in merge_zones(zones):
        parts.append(f"{_name(z['id'])}={_px(z['lo'])}-{_px(z['hi'])}{_when(z.get('window'), ctx)}"
                     + (f"^{z['info']}" if z.get("info") else ""))
    for lc in local_specs(notes):
        own[len(parts)] = str(lc["id"])
        parts.append(local_token(lc, ((ctx or {}).get("t_local") or {}).get(lc["id"])))
    for r in spec.get("rules", []):
        parts.append(f"{_name(r['name'])}={_px(r['price'])}{'>' if r.get('dir') == 'above' else '<'}")
    # (20/12) un signal de zone qui recouvre une zone d'entrée prend ses bornes : il s'écrit dans
    # le cadre de l'entrée au lieu d'en ouvrir un second
    ez = [(min(st["zone"]), max(st["zone"])) for st in entries.get("setups", []) if st.get("zone")]
    for sg in spec.get("signals", []):
        if "lo" in sg:
            lo, hi = float(sg["lo"]), float(sg["hi"])
            for a, b in ez:
                ov = min(hi, b) - max(lo, a)
                if ov > 0 and ov >= 0.5 * min(hi - lo, b - a):
                    sg = dict(sg, lo=a, hi=b)
                    break
        parts.append(signal_token(sg, ctx))
    for b in spec.get("bands", []):        # (20/12) bandes clés de structure haute : « %Nom=bas-haut »
        # (21/12) bande secondaire (`rank: "minor"`, éléments surtout 4h locaux) : « |m », plus pâle
        parts.append(f'%{_name(b["text"]).replace("|", " ")}={_px(b["lo"])}-{_px(b["hi"])}'
                     + ("|m" if b.get("rank") == "minor" else ""))
    for b in spec.get("boxes", []):
        parts.append(f'#{_name(b["text"]).replace("|", " ")}={_px(b["lo"])}-{_px(b["hi"])}{_when(b.get("window"), ctx)}'
                     + (f'|{b["color"]}' if b.get("color") else "") + (f'^{_info(b["info"])}' if b.get("info") else ""))
    if len(parts) <= (2 if tf else 1):
        return []
    # trajets des scénarios, du plus probable au moins probable, tant que le code reste sous la
    # limite d'une chaîne Pine ; au-delà, on retire d'abord les infos-bulles des entrées
    if len(";".join(parts)) > CODE_MAX:
        parts = [re.sub(r"\^[^;]*$", "", p) if not p.startswith("~") else p for p in parts]
    toks = scenario_tokens(notes.get("forecast"), ctx)
    if spec.get("paths") is not None:      # (20/12) trajets retenus pour le code (un par famille, p. ex.)
        want = [str(x) for x in spec["paths"]]
        toks = [t for t in toks if t[1][1:].split(" ", 1)[0] in want]
    parts += _pick_scenarios(toks, CODE_MAX - len(";".join(parts)))
    return [dict(t=p, **({"e": own[i]} if i in own else {})) for i, p in enumerate(parts)]


def _cond_text(c: dict, tf: str) -> str:
    n = int(c.get("closes", 1))
    v = f' à volume ≥ ×{c["vol_min"]:g}'.replace(".", ",") if c.get("vol_min") is not None else ""
    return (f'{n} clôtures {tf}' if n > 1 else f'clôture {tf}') + \
        f' {"au-dessus de" if c.get("dir") == "above" else "sous"} {_sp(c["price"])}{v}'


def alert_entries(notes: dict, timeframe: str) -> list[dict]:
    """Entrées à cocher sur la page (26/12) : une par entrée complète, avec ses alertes numérotées dans
    l'ordre où elles arrivent (`steps` : p condition préalable, z zone, m MSS, s entrée possible sans MSS,
    c annulation) et les prix du dessin."""
    if (notes.get("alerts") or {}).get("zones") is not None:
        return []
    out = []
    for st in (notes.get("entries") or {}).get("setups", []):
        if not _complete(st):
            continue
        tr, lo, hi = st["trigger"], min(st["zone"]), max(st["zone"])
        e, x, t = (float(st[k]) for k in ("entry", "stop", "target"))
        order = f'ordre {_sp(e)}, stop {_sp(x)}, cible {_sp(t)}'
        dry = f', volume ≤ ×{tr["vol_max"]:g}'.replace(".", ",") if tr.get("vol_max") is not None else ""
        back = f', puis {_cond_text(tr["back"], timeframe)}' if tr.get("back") else ""
        steps = []
        if tr.get("before"):
            steps.append(["p", _cond_text(tr["before"], timeframe)])
        if tr.get("mss"):
            steps += [["z", f"prix dans {_sp(lo)}–{_sp(hi)}"],
                      ["m", f'MSS {"baissier" if st.get("side") == "short" else "haussier"}{dry}{back} : {order}']]
        else:
            steps.append(["s", f"retour dans {_sp(lo)}–{_sp(hi)}{dry}{back} : {order}"])
        if tr.get("cut"):
            steps.append(["c", _cond_text(tr["cut"], timeframe) + f", ou stop {_sp(x)} dépassé"])
        out.append(dict(id=str(st["id"]), side=st.get("side", "short"), verdict=st.get("verdict", ""),
                        score=st.get("score", ""), name=st.get("name", ""), lo=lo, hi=hi, entry=e, stop=x, target=t,
                        r=round(abs(t - e) / abs(x - e), 1), mss=bool(tr.get("mss")), flags=entry_flags(st), steps=steps,
                        **{k: tr[k] for k in ("before", "back", "cut") if tr.get(k)}))
    for lc in local_specs(notes):
        tg = _sp(lc["target"]) + (f', puis {_sp(lc["target2"])}' if lc.get("target2") is not None else "")
        order = (f'stop {_sp(lc["stop_add"])} points au-dessus du sommet'
                 + (f', au moins {_sp(lc["stop_min"])}' if lc.get("stop_min") is not None else "") + f', cible {tg}')
        low = lc.get("unit") == "15m"
        steps = [["b", f'après un contact de {_sp(lc["lo"])}–{_sp(lc["hi"])} : BC possible, puis plage formée (BC et AR{", hauteur mesurée en 15m" if low else ""})'
                       + (f' ; {lc["state"]}' if lc.get("state") else "")],
                 ["u", f"UTAD local : excès au-dessus du BC, clôture 15m revenue dessous : {order}. Le message donne la taille de l'excès, son volume et l'OI"],
                 ["l", "LPSY local après l'UTAD : premier rebond plus bas, rejeté en clôture 15m, mêmes stop et cible"
                       + (" (sert à caler l'entrée du plan : pas d'avantage mesuré sur un support cassé)" if low else "")],
                 ["n", "sans UTAD : AR cassé, puis LPSY sur le premier rebond (prudence : pas mieux que le hasard dans la mesure)"]]
        if lc.get("cut"):
            steps.append(["c", _cond_text(lc["cut"], timeframe)])
        out.append(dict(id=str(lc["id"]), side="short", local=True, verdict="", score="", name=lc.get("name", ""),
                        lo=float(lc["lo"]), hi=float(lc["hi"]), target=float(lc["target"]), stop_add=float(lc["stop_add"]),
                        **({"stop_min": float(lc["stop_min"])} if lc.get("stop_min") is not None else {}),
                        flags=LOCAL_FLAGS, steps=steps, **({"cut": lc["cut"]} if lc.get("cut") else {})))
    return out


def pine_script() -> str:
    """Texte du script Pine fixe (installation unique)."""
    return PINE_PATH.read_text(encoding="utf-8")
