"""Тимчасово: показує структуру індексу Language Transfer, щоб написати tools/lt.py."""
import json
import urllib.request

URL = "https://downloads.languagetransfer.org/all-courses.json"


def get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read().decode("utf-8")


raw = get(URL)
print(raw[:3000])
data = json.loads(raw)
text = json.dumps(data)
i = text.lower().find("greek")
print("\n--- навколо greek:\n", text[max(0, i - 800): i + 1500])
