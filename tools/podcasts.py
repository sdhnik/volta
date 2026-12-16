"""Списки епізодів подкастів-джерел: sources/<id>.json.

Аудіо не копіюється в репо, лише посилання. RSS знаходимо через iTunes lookup
(хмарна сесія Claude до Apple не дістає, тому скрипт запускає Action
sources.yml). Для кожного подкасту перевіряємо CORS на одному епізоді:
плеєр вмикає crossOrigin для Web Audio, і без CORS звук не завантажиться.

Запуск: python tools/podcasts.py
"""

import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (volta podcast list)"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"

PODCASTS = [
    {
        "id": "wondergreek4u",
        "apple_id": 1882107770,
        "title": "Греческий язык для русскоговорящих (WonderGreek4U)",
        "explain_lang": "ru",
        "level": "A1–B2",
        "note": "Граматика й лексика з поясненнями російською. Частина епізодів озвучена ШІ.",
    },
    {
        "id": "super-easy-greek",
        "apple_id": 1771677576,
        "title": "Super Easy Greek for Beginners (Easy Greek)",
        "explain_lang": "el",
        "level": "A1–A2",
        "note": "Короткі повільні монологи грецькою на побутові теми.",
    },
]


def get(url, headers=None, method="GET"):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, **(headers or {})})
    return urllib.request.urlopen(req, timeout=30)


def feed_url(apple_id):
    data = json.load(get(f"https://itunes.apple.com/lookup?id={apple_id}&entity=podcast"))
    return data["results"][0]["feedUrl"]


def seconds(text):
    if not text:
        return None
    text = text.strip()
    if re.fullmatch(r"\d+", text):
        return int(text)
    parts = [int(p) for p in text.split(":")]
    total = 0
    for p in parts:
        total = total * 60 + p
    return total


def check_cors(url):
    """True, якщо сервер (після переадресацій) віддає Access-Control-Allow-Origin."""
    try:
        r = get(url, headers={"Origin": "https://sdhnik.github.io", "Range": "bytes=0-1"})
        acao = r.headers.get("Access-Control-Allow-Origin")
        r.close()
        return acao in ("*", "https://sdhnik.github.io"), r.geturl()
    except Exception as e:  # noqa: BLE001
        print(f"  CORS check failed: {e}", file=sys.stderr)
        return None, None


def build(p):
    url = feed_url(p["apple_id"])
    print(f"{p['id']}: {url}")
    root = ET.fromstring(get(url).read())
    channel = root.find("channel")
    episodes = []
    for item in channel.findall("item"):
        enc = item.find("enclosure")
        if enc is None:
            continue
        pub = item.findtext("pubDate")
        length = enc.get("length")
        episodes.append({
            "title": (item.findtext("title") or "").strip(),
            "date": parsedate_to_datetime(pub).date().isoformat() if pub else None,
            "duration": seconds(item.findtext(f"{ITUNES}duration")),
            "size_mb": round(int(length) / 1e6, 2) if length and length.isdigit() and int(length) > 0 else None,
            "url": enc.get("url"),
            "guid": (item.findtext("guid") or enc.get("url")).strip(),
            "topic": None,
        })
    episodes.sort(key=lambda e: (e["date"] or "", e["title"]))
    for n, e in enumerate(episodes, 1):
        e["n"] = n
    cors, final = check_cors(episodes[-1]["url"]) if episodes else (None, None)
    print(f"  {len(episodes)} episodes, CORS: {cors}, audio host: {final}")
    total = sum(e["duration"] or 0 for e in episodes)
    return {
        "id": p["id"],
        "title": p["title"],
        "explain_lang": p["explain_lang"],
        "level": p["level"],
        "note": p["note"],
        "fetched": date.today().isoformat(),
        "apple_id": p["apple_id"],
        "feed": url,
        "cors": cors,
        "audio_host": final.split("/")[2] if final else None,
        "how_to_play": "Аудіо не копіюється в репо. Плеєр бере episodes[].url напряму. "
                       "Якщо cors = false, грати без crossOrigin і без підсилення гучності.",
        "total_hours": round(total / 3600, 2),
        "fields": {
            "n": "порядковий номер від найстарішого",
            "duration": "секунди",
            "size_mb": "з RSS, може бути null",
            "topic": "що в епізоді, заповнює Claude (етап 5)",
        },
        "episodes": [{k: e[k] for k in ("n", "title", "date", "duration", "size_mb", "url", "guid", "topic")} for e in episodes],
    }


def main():
    failed = False
    for p in PODCASTS:
        out = ROOT / "sources" / f"{p['id']}.json"
        try:
            data = build(p)
        except Exception as e:  # noqa: BLE001
            print(f"{p['id']}: FAILED {e}", file=sys.stderr)
            failed = True
            continue
        # topic, заповнені Claude, не губимо при оновленні
        if out.exists():
            old = {e["guid"]: e.get("topic") for e in json.loads(out.read_text())["episodes"]}
            for e in data["episodes"]:
                e["topic"] = old.get(e["guid"]) or e["topic"]
        eps = data.pop("episodes")
        head = json.dumps(data, ensure_ascii=False, indent=1)[:-2]
        lines = ",\n".join("  " + json.dumps(e, ensure_ascii=False) for e in eps)
        out.write_text(f'{head},\n "episodes": [\n{lines}\n ]\n}}\n')
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
