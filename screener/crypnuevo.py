"""crypnuevo.py — posts publics récents de CrypNuevo, pour les analyses Wyckoff 4h.

Lecture seule, sans compte ni clé. Trois sources publiques, fusionnées :
- `profile/statuses` puis `profile/media` de FxTwitter (tweets, réponses comprises). Le premier est
  souvent HS ; le second ne garde que les tweets avec image, vidéo ou GIF ;
- le canal Telegram que CrypNuevo désigne comme officiel (tweet du 20/01/2026) : il relaie ses fils X
  et porte des notes qui n'existent pas sur X ;
- `thread/<id>` de FxTwitter, pour lire en entier chaque fil trouvé.

Ces sources tombent par moments (404 / 500 / 429) : deux essais, puis l'archive `research/crypnuevo_posts.json`
complète avec ce qui a déjà été vu (à commiter avec l'analyse).

Limites : un tweet isolé sans image, non relayé sur Telegram, peut manquer quand `statuses` est HS
(l'en-tête de la sortie le dit) ; les vidéos YouTube ne sont pas transcrites (titre et description).
Le poids à donner à ces lectures est fixé dans CLAUDE.md (« CrypNuevo ») : une tierce, plafonnée.

**Seulement les nouveaux posts** (Gauthier, 23/12) : sans `--days`, la recherche part de la date du dernier post
répertorié dans la dernière analyse archivée (`last_listed`) ; les posts déjà dans ses notes sont écartés.

    python -m screener.crypnuevo [--images dossier]          # depuis le dernier post répertorié
    python -m screener.crypnuevo --days 7 [--images dossier]  # relecture complète, sur demande
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import clock

USER = "CrypNuevo"
CHANNEL = "CrypNuevoTA"
FX = "https://api.fxtwitter.com/2"
ARCHIVE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "research", "crypnuevo_posts.json")
NOTES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "analyses", "btc_4h")
FALLBACK_DAYS = 7                                    # aucune analyse archivée avec des posts de ce compte
_STATUS = re.compile(r"https?://(?:x|twitter)\.com/" + USER + r"/status/(\d+)", re.I)


def _get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_tweet(t: dict) -> dict:
    """Un tweet FxTwitter → {source, id, at, text, images, url, reply} (pur)."""
    media = (t.get("media") or {}).get("all") or []
    return {"source": "x", "id": str(t["id"]),
            "at": datetime.strptime(t["created_at"], "%a %b %d %H:%M:%S %z %Y"),
            "text": (t.get("text") or "").strip(),
            "images": [m["url"] for m in media if m.get("type") == "photo" and m.get("url")],
            "url": f"https://x.com/{USER}/status/{t['id']}",
            "reply": (t.get("text") or "").startswith("@")}


def parse_telegram(page: str, channel: str = CHANNEL) -> list[dict]:
    """Page publique `t.me/s/<canal>` → posts (pur)."""
    out = []
    for p in re.split(r'(?=<div class="tgme_widget_message_wrap)', page)[1:]:
        i = re.search(r'data-post="[^/"]+/(\d+)"', p)
        d = re.findall(r'<time[^>]*datetime="([^"]+)"', p)
        if not i or not d:
            continue
        m = re.search(r'<div class="tgme_widget_message_text js-message_text"[^>]*>(.*?)</div>', p, re.S)
        txt = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", m.group(1)))) if m else ""
        out.append({"source": "telegram", "id": i.group(1), "at": datetime.fromisoformat(d[-1]),
                    "text": txt.strip(),
                    "images": re.findall(r"message_photo_wrap[^>]*background-image:url\('([^']+)'", p),
                    "url": f"https://t.me/{channel}/{i.group(1)}", "reply": False,
                    "tweets": sorted(set(_STATUS.findall(p)))})
    return out


def merge(posts: list[dict], since: datetime) -> list[dict]:
    """Dédoublonne (source, id), garde les posts depuis `since`, du plus ancien au plus récent (pur).
    Les réponses à d'autres comptes et les posts vides sont écartés."""
    seen = {}
    for p in posts:
        if p["at"] >= since and not p["reply"] and (p["text"] or p["images"]):
            seen.setdefault((p["source"], p["id"]), p)
    return sorted(seen.values(), key=lambda p: (p["at"], p["source"], int(p["id"])))


def load_archive(path: str = ARCHIVE) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [{**p, "at": datetime.fromisoformat(p["at"])} for p in json.load(f)]


def last_listed(key: str, folder: str = NOTES) -> tuple[datetime | None, set[str]]:
    """Date (UTC) du dernier post répertorié sous `key` (« tweets », « eliz », « rlinda ») dans l'analyse
    archivée la plus récente qui en porte, et adresses de tous les posts qui y sont. (None, vide) sinon.
    Les notes donnent « 23/12 18h51 CET » sans année : elle vient du nom du fichier (AAAA-MM-JJ_HHMM)."""
    names = sorted(f for f in (os.listdir(folder) if os.path.isdir(folder) else [])
                   if re.match(r"\d{4}-\d\d-\d\d_\d{4}\.json$", f))
    for f in reversed(names):
        with open(os.path.join(folder, f), encoding="utf-8") as h:
            posts = json.load(h).get(key) or []
        if not posts:
            continue
        ats = []
        for p in posts:
            m = re.match(r"(\d\d)/(\d\d) (\d{1,2})h(\d\d)", p.get("when", ""))
            if m:
                d, mo, hh, mi = map(int, m.groups())
                y = int(f[:4]) - ((mo, d) > (int(f[5:7]), int(f[8:10])))      # post de décembre lu en janvier
                ats.append(clock.parse(f"{d:02d}/{mo:02d} {hh:02d}:{mi:02d}", y).to_pydatetime())
        if ats:
            return max(ats), {p["url"] for p in posts if p.get("url")}
    return None, set()


def window(key: str, days: float | None, folder: str = NOTES,
           now: datetime | None = None) -> tuple[float, set[str], str]:
    """(jours à couvrir, adresses à écarter, libellé) : `days` si donné, sinon depuis le dernier post répertorié."""
    if days is not None:
        return days, set(), f"{days:g} derniers jours"
    at, known = last_listed(key, folder)
    if at is None:
        return FALLBACK_DAYS, set(), f"{FALLBACK_DAYS} derniers jours (aucun post répertorié)"
    d = ((now or datetime.now(timezone.utc)) - at).total_seconds() / 86400
    return max(d, 0), known, f"depuis le dernier post répertorié ({clock.fmt(at, '%d/%m %Hh%M')})"


def save_archive(posts: list[dict], path: str = ARCHIVE) -> None:
    """Ajoute `posts` à l'archive, sans rien en retirer."""
    allp = merge(load_archive(path) + posts, datetime.min.replace(tzinfo=timezone.utc))
    with open(path, "w") as f:
        json.dump([{**p, "at": p["at"].isoformat()} for p in allp], f, ensure_ascii=False, indent=1)
        f.write("\n")


def _profile(name: str) -> list[dict]:
    """Une page de profil, deux essais (source intermittente)."""
    for k in range(2):
        try:
            res = json.loads(_get(f"{FX}/profile/{USER}/{name}")).get("results") or []
            tw = [parse_tweet(t) for t in res
                  if (t.get("author") or {}).get("screen_name", "").lower() == USER.lower()]
            if tw:
                return tw
            err = "réponse vide"
        except Exception as e:
            err = str(e)
        if k == 0:
            time.sleep(2)
    raise RuntimeError(err)


def fetch(days: float = 7, now: datetime | None = None, archive: list[dict] | None = None) -> tuple[list[dict], dict]:
    """Posts des `days` derniers jours et état des sources {nom: "ok (n)" | "HS : raison"}."""
    since = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    posts, state = [], {}
    old = merge(archive or [], since)
    for name in ("statuses", "media"):
        try:
            tw = _profile(name)
            state[name] = f"ok ({len(tw)})"
            posts += tw
        except Exception as e:
            state[name] = f"HS : {e}"
    try:
        before, n = "", 0
        for _ in range(20):
            tg = parse_telegram(_get(f"https://t.me/s/{CHANNEL}{before}").decode("utf-8", "replace"))
            posts += tg
            n += len(tg)
            if not tg or min(p["at"] for p in tg) < since:
                break
            before = f"?before={min(int(p['id']) for p in tg)}"
        state["telegram"] = f"ok ({n})" if n else "HS : page vide"
    except Exception as e:
        state["telegram"] = f"HS : {e}"

    kept = merge(posts, since)
    ids = {i for p in kept for i in p.get("tweets", [])} | {p["id"] for p in kept if p["source"] == "x"}

    def thread(i):
        try:
            d = json.loads(_get(f"{FX}/thread/{i}"))
            return [parse_tweet(t) for t in d.get("thread") or []
                    if (t.get("author") or {}).get("screen_name", USER).lower() == USER.lower()]
        except Exception:
            return None

    with ThreadPoolExecutor(3) as ex:
        got = list(ex.map(thread, sorted(ids)))
    bad = sum(g is None for g in got)
    state["fils"] = f"ok ({len(got)})" if not bad else f"HS : {bad} fil(s) sur {len(got)} non lus"
    live = merge(posts + [t for g in got if g for t in g], since)
    out = merge(live + old, since)
    state["archive"] = f"{len(out) - len(live)} post(s) repris"
    return out, state


def render(posts: list[dict], state: dict, label: str) -> str:
    """Texte lisible, heure de Paris (pur)."""
    out = [f"CrypNuevo, {label} : {len(posts)} posts",
           "Sources : " + ", ".join(f"{k} {v}" for k, v in state.items())]
    if not state.get("statuses", "").startswith("ok"):
        out.append("Attention : un tweet isolé sans image, non relayé sur Telegram, peut manquer.")
    for p in posts:
        out += ["", f"## {clock.fmt(p['at'], '%d/%m %Hh%M')} — {p['source']} — {p['url']}", p["text"]]
        out += [f"[image] {u}" for u in p["images"]]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=float, help="par défaut : depuis le dernier post répertorié")
    ap.add_argument("--images", help="télécharge les graphes dans ce dossier")
    a = ap.parse_args(argv)
    days, known, label = window("tweets", a.days)
    posts, state = fetch(days, archive=load_archive())
    if posts:
        save_archive(posts)
    posts = [p for p in posts if p["url"] not in known]
    print(render(posts, state, label))
    if a.images:
        os.makedirs(a.images, exist_ok=True)
        for p in posts:
            for k, u in enumerate(p["images"]):
                path = os.path.join(a.images, f"{p['source']}_{p['id']}_{k}.img")
                try:
                    with open(path, "wb") as f:
                        f.write(_get(u))
                except Exception as e:
                    print(f"image non lue : {u} ({e})")
    return 0 if posts or any(v.startswith("ok") for v in state.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
