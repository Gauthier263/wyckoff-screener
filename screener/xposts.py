"""xposts.py — derniers tweets avec image d'un compte X public (Eliz, demande de Gauthier, 23/12).

    python -m screener.xposts --user eliz883 --images <dossier>
    python -m screener.xposts --user RLindaTrade --telegram RLindaTrade --match BTC

Sans `--days`, seulement les posts parus **depuis le dernier répertorié** dans la dernière analyse archivée
(`crypnuevo.last_listed`, Gauthier, 23/12) ; `--days 8` force une relecture complète.

Lecture seule via FxTwitter (`profile/statuses` puis `profile/media`, avec pagination), comme
`crypnuevo.py`. `--match` ne garde que les tweets dont le texte contient le mot ; un graphe BTC peut
être publié sans le mot (« 10% up ✅ ») : sans `--match`, ouvrir les images et trier à l'œil.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from . import clock
from .crypnuevo import FX, _get, parse_telegram, parse_tweet, window

KEYS = {"eliz883": "eliz", "rlindatrade": "rlinda"}     # compte → clé des posts dans les notes


def own_photos(results: list[dict], user: str) -> list[dict]:
    """Tweets du compte lui-même qui portent au moins une photo (pur) ; réponses à d'autres écartées."""
    out = []
    for t in results:
        if (t.get("author") or {}).get("screen_name", "").lower() != user.lower():
            continue
        p = parse_tweet(t)
        if p["images"] and not p["reply"]:
            out.append({**p, "url": f"https://x.com/{user}/status/{p['id']}"})
    return out


def fetch(user: str, days: float = 4, pages: int = 6) -> tuple[list[dict], dict]:
    """Tweets avec photo des `days` derniers jours, du plus récent au plus ancien, et état des sources."""
    since, seen, state = datetime.now(timezone.utc) - timedelta(days=days), {}, {}
    for name in ("statuses", "media"):
        cur, n = "", 0
        for _ in range(pages):
            d, err = None, ""
            for k in range(6):                      # la source répond 404 ou 500 par moments : on insiste
                try:
                    d = json.loads(_get(f"{FX}/profile/{user}/{name}" + (f"?cursor={quote(cur)}" if cur else "")))
                    break
                except Exception as e:
                    err = str(e)
                    time.sleep(4)
            if d is None:
                state[name] = f"HS : {err}"
                break
            res = d.get("results") or []
            n += len(res)
            state[name] = f"ok ({n})" if n else "HS : réponse vide"
            for p in own_photos(res, user):
                seen[p["id"]] = p
            nxt = (d.get("cursor") or {}).get("bottom")
            if not res or not nxt or nxt == cur or min(parse_tweet(t)["at"] for t in res) < since:
                break
            cur = nxt
    return sorted((p for p in seen.values() if p["at"] >= since), key=lambda p: -int(p["id"])), state


def fetch_telegram(channel: str, days: float = 4, pages: int = 5) -> tuple[list[dict], dict]:
    """Posts avec photo d'un canal Telegram public (RLinda y met plus de graphes BTC que sur X, 23/12)."""
    since, seen, before = datetime.now(timezone.utc) - timedelta(days=days), {}, ""
    try:
        for _ in range(pages):
            ps = parse_telegram(_get(f"https://t.me/s/{channel}{before}").decode("utf-8", "replace"), channel)
            seen.update({p["id"]: p for p in ps})
            if not ps or min(p["at"] for p in ps) < since:
                break
            before = f"?before={min(int(p['id']) for p in ps)}"
        state = f"ok ({len(seen)})" if seen else "HS : page vide"
    except Exception as e:
        state = f"HS : {e}"
    return [p for p in seen.values() if p["images"] and p["at"] >= since], {"telegram": state}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--user", default="eliz883")
    ap.add_argument("--days", type=float, help="par défaut : depuis le dernier post répertorié")
    ap.add_argument("--match", default="")
    ap.add_argument("--images")
    ap.add_argument("--telegram", default="", help="canal Telegram public du même auteur, en plus de X")
    a = ap.parse_args(argv)
    days, known, label = window(KEYS.get(a.user.lower(), a.user), a.days)
    posts, state = fetch(a.user, days)
    if a.telegram:
        tg, st = fetch_telegram(a.telegram, days)
        posts, state = sorted(posts + tg, key=lambda p: p["at"], reverse=True), {**state, **st}
    posts = [p for p in posts if a.match.lower() in p["text"].lower() and p["url"] not in known]
    print(f"{a.user}, {label} : {len(posts)} posts")
    print("Sources : " + ", ".join(f"{k} {v}" for k, v in state.items()))
    for p in posts:
        print(f"\n## {clock.fmt(p['at'], '%d/%m %Hh%M')} — {p['url']}\n{p['text']}")
        for k, u in enumerate(p["images"]):
            print(f"[image] {u}")
            if a.images:
                os.makedirs(a.images, exist_ok=True)
                try:
                    with open(os.path.join(a.images, f"{p['id']}_{k}.img"), "wb") as f:
                        f.write(_get(u))
                except Exception as e:
                    print(f"image non lue ({e})")
    return 0 if posts or any(v.startswith("ok") for v in state.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
