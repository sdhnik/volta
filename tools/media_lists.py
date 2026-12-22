"""Публічні списки треків із приватного репо volta-media: sources/media-<id>.json.

Аудіо лишається у volta-media; тут лише метадані (номер, назва, тривалість, шлях).
Запускає Claude у своїй сесії (потрібен доступ gh до volta-media):
    python tools/media_lists.py
Телефон бере трек так: GET https://api.github.com/repos/sdhnik/volta-media/contents/<path>
з Accept: application/vnd.github.raw і своїм токеном (Contents: Read на volta-media),
кешує на час уроку й видаляє після.
"""
import json, re, subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "sdhnik/volta-media"
TARGET_LUFS = -19  # гучність наших фраз (edge-tts) ≈ −20…−18 LUFS
GAIN_MIN, GAIN_MAX = 0.5, 4.5  # понад ×1 підсилює Web Audio, піки ловить лімітер плеєра

def raw(path, ref=None):
    url = f"repos/{REPO}/contents/{path}" + (f"?ref={ref}" if ref else "")
    out = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", url],
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)

def loudness():
    """loudness.json з volta-media (Action «Гучність треків»): шлях → {lufs, peak}."""
    try:
        return raw("loudness.json")
    except subprocess.CalledProcessError:
        print("loudness.json не знайдено: треки без gain")
        return {}

def gain_for(m):
    if not m or m.get("lufs") is None or m["lufs"] < -60:
        return None
    g = 10 ** ((TARGET_LUFS - m["lufs"]) / 20)
    g = round(min(GAIN_MAX, max(GAIN_MIN, g)), 2)
    return None if abs(g - 1) < 0.06 else g

FIFTY_TITLES = ["Особи", "Сім’я", "Знайомство", "В школі", "Країни і мови", "Читати і писати", "Числа", "Години доби", "Дні тижня", "Вчора – сьогодні – завтра", "Місяці", "Напої", "Види діяльності", "Кольори", "Плоди та продукти харчування", "Пори року і погода", "У будинку", "Прибирання в домі", "На кухні", "Коротка розмова 1", "Коротка розмова 2", "Коротка розмова 3", "Вивчення іноземних мов", "Домовленість про зустріч", "У місті", "На природі", "В готелі – прибуття", "В готелі – скарги", "В ресторані 1", "В ресторані 2", "В ресторані 3", "В ресторані 4", "На вокзалі", "У поїзді", "В аеропорту", "Приміське сполучення", "В дорозі", "У таксі", "Автопригоди", "Запитання шляху", "Орієнтування", "Екскурсія до міста", "В зоопарку", "Вечірні розваги", "В кіно", "На дискотеці", "Підготовка до подорожі", "Що ми робимо у відпустці", "Спорт", "В басейні", "Робити покупки", "В магазині", "Магазини", "Покупки", "Робота", "Почуття", "У лікаря", "Частини тіла", "На пошті", "В банку", "Порядкові числа", "Ставити запитання 1", "Ставити запитання 2", "Заперечення 1", "Заперечення 2", "Присвійні займенники 1", "Присвійні займенники 2", "Великий – малий", "потребувати – хотіти", "Хотіти що-небудь", "Щось хотіти", "Щось мусити", "Щось могти (мати дозвіл)", "Щось просити", "Щось обґрунтовувати 1", "Щось обґрунтовувати 2", "Щось обґрунтовувати 3", "Прикметники 1", "Прикметники 2", "Прикметники 3", "Минулий час 1", "Минулий час 2", "Минулий час 3", "Минулий час 4", "Питання – минулий час 1", "Питання – минулий час 2", "Модальні дієслова у минулому 1", "Модальні дієслова у минулому 2", "Наказовий спосіб 1", "Наказовий спосіб 2", "Складнопідрядні речення із що 1", "Складнопідрядні речення із що 2", "Складнопідрядні речення з чи", "Сполучники 1", "Сполучники 2", "Сполучники 3", "Сполучники 4", "Подвійні сполучники", "Родовий відмінок", "Прислівники"]  # з https://50languages.com/uk/learn/phrasebook/el

# Межі кроків NeoHel A2 за розшифровкою треків (кожен трек починається з номера вправи, «Βήμα N» на першому треку кроку).
# (перший трек, крок або None, блок «Πολιτισμός» або None)
NEOHEL_RANGES = [(1, 1, None), (19, 2, None), (43, 3, None), (68, 4, None), (86, 5, None), (101, None, 1),
                 (102, 6, None), (131, 7, None), (156, 8, None), (167, 9, None), (193, 10, None), (225, None, 2),
                 (232, 11, None), (268, 12, None), (296, 13, None), (325, None, 3)]

def neohel_step(n):
    cur = (None, None)
    for first, step, culture in NEOHEL_RANGES:
        if n >= first:
            cur = (step, culture)
    return cur

# Πες το Ελληνικά (Deltos): урок підручника за першим треком і про що зв'язні треки (діалоги й тексти), за розшифровкою
# в приватному volta-media (deltos/pes-to-ellinika/transcripts/). Треків без теми (вимова, вправи) у прогулянки не беремо.
DELTOS_LESSONS = [(2, 0), (11, 1), (18, 2), (30, 3), (40, 4), (48, 5), (55, 6), (57, 7), (61, 8), (66, 9), (71, 10), (77, 11),
                  (80, 12), (82, 13), (85, 14), (90, 15), (93, 16), (97, 17), (99, 18), (100, 19), (103, 20), (107, 21),
                  (110, 22), (114, 23), (118, 24)]
DELTOS_TOPICS = {
    17: "Знайомство: як звати, звідки", 20: "Знайомлять двох друзів", 21: "Знайомлять на «ви»", 29: "Вітання колег, знайомство",
    30: "Ренате працює у Греції", 35: "Сільвіо вчить грецьку", 39: "Пілар вчить грецьку",
    40: "Запис на курси: дані, адреса, робота", 43: "Ева, медсестра", 47: "Маргарита з Аргентини",
    48: "Знайомство: ти говориш грецькою?", 49: "Подруга з Сербії гарно співає", 50: "День на курсах грецької",
    54: "Знайомство: звідки, робота, де живеш", 56: "Троє з групи знайомляться", 57: "У кіоску: квиток і вода",
    58: "У кафе: замовлення", 60: "У кіоску: квиток, морозиво, журнал", 61: "На вечірці: хто це?",
    63: "Який фільм подивитися ввечері", 65: "У кафе: кава й сендвіч", 66: "Хто кого любить у лікарні",
    67: "Купують телевізор", 68: "Лист з Нью-Йорка", 70: "Купують пральну машину", 71: "Запрошення в кіно, дорога на метро",
    72: "Побачення в центрі: як доїхати", 73: "Запрошення на вечерю", 74: "Прогноз погоди", 75: "День учительки",
    77: "На ринку: фрукти", 78: "Список покупок", 79: "Замовлення продуктів телефоном", 80: "Плани на день: тест і покупки",
    82: "У взуттєвому магазині", 83: "Нова робота в магазині одягу", 84: "Купують джинси", 85: "Шукають квартиру",
    87: "Де тут банк і аптека", 88: "Як пройти до ресторану", 89: "Огляд квартири", 90: "Плани: готуємо вдома",
    91: "У ресторані: що візьмемо", 92: "У таверні: замовлення", 93: "Друзі приїдуть з Австрії", 94: "Бронювання номера в готелі",
    95: "Зустріч з давнім знайомим", 96: "Відпустка на Корфу", 97: "Квитки в театр", 98: "Студентки в таксі",
    99: "Оголошення про культурні події", 100: "Лист мамі з Криту", 101: "Як минула подорож на Крит", 102: "Весілля в селі",
    103: "Тариф для мобільного", 104: "У банку", 105: "На пошті", 106: "Банк і пошта: короткі діалоги", 107: "Вдома хворий",
    108: "У лікаря: контроль", 109: "У лікаря: грип та інше", 110: "Вітання з днем народження", 111: "Плани на Різдво",
    112: "Великдень у Греції", 113: "Поїздка на карнавал у Патри", 114: "Після іспитів", 115: "Освіта в Греції",
    116: "Після співбесіди", 117: "Співбесіди", 118: "Інтервʼю про художника Царухіса",
}

def deltos_lesson(n):
    return max((l for first, l in DELTOS_LESSONS if n >= first), default=None)

def num(s):
    m = re.search(r"(\d+)", s)
    return int(m.group(1)) if m else None

SETS = [
    # id, index у volta-media, ключ набору, мова пояснень, рівень, примітка
    ("neohel-a2", "neohel-a2/index.json", "cd", "el", "A2",
     "Аудіо до підручника Greek for You A2 (NeoHel): діалоги, тексти, аудіювання 13 кроків. step — крок 1–13; culture — блок «Πολιτισμός» 1–3 (тоді step = null). Межі визначено за розшифровкою треків."),
    ("neohel-a2-songs", "neohel-a2/index.json", "songs", "el", "A2", "Пісні до Greek for You A2."),
    ("speakasap", "speakasap/index.json", None, "ru", "A1",
     "Греческий за 7 уроков (Елена Шипилова): граматика з поясненнями російською. kind: lesson або answerN (відповіді до вправ)."),
    ("50languages-uk-el", "50languages/uk-el/index.json", None, "uk", "A1–A2",
     "50LANGUAGES: 100 уроків-розмовника, українська фраза, потім грецька, без пауз. Ліцензія: особисте некомерційне використання."),
    ("linguatree", "slow-greek-lessons/index.json", "linguatree", "el", "A2–B1",
     "Linguatree: повільна грецька, лексика й вирази на побутові теми (з YouTube, завантажив користувач)."),
    ("greek-na-sluh-a2", "slow-greek-lessons/index.json", "sluh", "el", "A2",
     "«Греческий на слух»: короткі розповіді рівня А2 (з YouTube, завантажив користувач)."),
    # learn-greek-with-katerina-dialogues навмисно не тут: користувач відмовився 22.12.2026 (погана якість запису).
    ("deltos-pes-to-ellinika", "deltos/pes-to-ellinika/index.json", None, "el", "A1–A2",
     "Аудіо до підручника Πες το Ελληνικά A1–A2 (Deltos): студійні діалоги й тексти. lesson — урок підручника; topic — про що трек (без topic: вимова й вправи, у прогулянки не брати)."),
    ("youtube-a2", "youtube-a2/index.json", None, "el", "A1–A2",
     "Уривки з добірки YouTube (користувач, 22.12.2026) за темами: step — крок програми; channel — канал; video, start, end — звідки вирізано. about — про що уривок (лише там, де зміст звірено за розшифровкою). walk: false — у прогулянки не ставити: пояснення англійською або зміст не перевірено."),
]

def main():
    cache = {}
    loud = loudness()
    for sid, path, key, lang, level, note in SETS:
        idx = cache.setdefault(path, raw(path))
        if key in ("linguatree", "sluh"):
            tracks = [t for t in idx["tracks"] if Path(t["file"]).name.startswith("Греческий") == (key == "sluh")]
        else:
            tracks = idx["sets"][key] if key else idx["tracks"]
        lessons = idx.get("lessons", {})
        items = []
        for t in tracks:
            name = Path(t["file"]).stem
            title = t.get("title") or Path(t.get("original", name)).stem
            if key == "sluh":
                title = re.sub(r"^.*\(А2\)\W*", "", title).strip()
            title = re.sub(r"^\d+\.\s*", "", title) if key == "songs" else title
            item = {"n": t.get("lesson") if sid == "50languages-uk-el" else num(name), "title": title,
                    "duration": t["duration"], "src": t["file"]}
            if sid == "speakasap":
                item["lesson"], item["kind"] = t["lesson"], t["kind"]
                item["title"] = lessons.get(str(t["lesson"]), title) + ("" if t["kind"] == "lesson" else f" — {t['kind']}")
            if sid == "50languages-uk-el" and item["n"]:
                item["title"] = FIFTY_TITLES[item["n"] - 1]
            if sid == "neohel-a2":
                item["step"], culture = neohel_step(item["n"])
                if culture:
                    item["culture"] = culture
            if sid == "deltos-pes-to-ellinika":
                item["lesson"] = deltos_lesson(item["n"])
                if item["n"] in DELTOS_TOPICS:
                    item["title"] = item["topic"] = DELTOS_TOPICS[item["n"]]
            if sid == "youtube-a2":
                item.update({k: t[k] for k in ("n", "step", "channel", "video", "start", "end", "walk", "about") if k in t})
            g = gain_for(loud.get(t["file"]))
            if g:
                item["gain"] = g
            items.append(item)
        if key == "sluh":
            for i, it in enumerate(sorted(items, key=lambda x: x["title"]), 1):
                it["n"] = i
        items.sort(key=lambda i: (i.get("lesson") or 0, i["n"] or 0, i["src"]))
        data = {"id": sid, "title": idx["source"], "explain_lang": lang, "level": level, "note": note,
                "page": idx.get("page"), "fetched": date.today().isoformat(), "media_repo": REPO,
                "how_to_play": "src — шлях у приватному репо volta-media. Телефон бере файл через GitHub API своїм токеном, кешує на урок, видаляє після.",
                "total_hours": round(sum(i["duration"] for i in items) / 3600, 2)}
        head = json.dumps(data, ensure_ascii=False, indent=1)[:-2]
        lines = ",\n".join("  " + json.dumps(i, ensure_ascii=False) for i in items)
        (ROOT / "sources" / f"media-{sid}.json").write_text(f'{head},\n "tracks": [\n{lines}\n ]\n}}\n')
        print(sid, len(items), data["total_hours"], "h")

if __name__ == "__main__":
    main()
