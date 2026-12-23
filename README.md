# Volta

Особистий застосунок для підготовки до екзамену з грецької А2 на прогулянках до офісу й назад.

Щодня Claude складає два плейлисти (ранок і вечір) на основі програми та прогресу, GitHub Action озвучує нові фрази через edge-tts, а PWA на телефоні грає їх із заблокованим екраном.

## Структура

| Папка / файл | Що там |
| --- | --- |
| `program.json` | програма підготовки на ~20 тижнів |
| `lessons/<дата>/am.json`, `pm.json` | плейлисти на день (пише Claude) |
| `progress/` | відмітки після прогулянок (пише телефон) |
| `state/cards.json` | картки й рівні повторення (пише Claude) |
| `audio/cards/` | mp3 фраз |
| `audio/index.json` | каталог озвучки: id фрази → файл, голос, чи це запасний голос |
| `sources/lt-greek.json` | 120 уроків Language Transfer: тривалість, розмір; лише посилання, без аудіо |
| `sources/wondergreek4u.json`, `sources/super-easy-greek.json` | епізоди подкастів (пояснення російською; повільна грецька): посилання з RSS, CORS; оновлює Action `sources.yml` щопонеділка (`tools/podcasts.py`) |
| `sources/media-*.json` | треки з приватного репо `volta-media` (NeoHel A2, SpeakASAP, 50LANGUAGES uk-el, Deltos, Linguatree, «Греческий на слух» А2, уривки з добірки YouTube, «Греческий во сне» А2): лише метадані й шлях `src`; оновлює `tools/media_lists.py` |
| `audio/samples/` | зразки голосів для вибору |
| `tools/tts.py` | озвучка |
| `tools/plan_day.py` | довідка на день для щоденного запуску; `duties` — календар редакції 2 (`program.json` → `calendar`) |
| `tools/report.py` | звіт за фактичними результатами: `--load` (навантаження карток, 8 січня), `--review` (перегляд програми 29–31 січня) |
| `docs/story.md`, `tools/story.py` | серіал: як сцени з приватного `volta-media` стають у урок, черга після пропусків (сюжету тут немає) |
| `tools/practice.py` | важкі слова, рівні цілих запитань (`sources/constructions.json`, `sources/hard-words.json`), справжні факти навчання для реплік |
| `sources/diagnostics.json` | дві діагностики однакової будови (30 грудня, 29 січня) |
| `docs/talk.md`, `talk-page/`, `tools/talk.py` | голосові розмови за форматом іспиту: сторінка на claude.ai, картка дня, підсумок |
| `sources/talk-rules.txt` | правила розмови з Claude (ті самі, що в інструкціях проєкту «Volta · розмова») |
| `tools/compare_voices.py` | зразки для порівняння голосів (`audio/compare/`) |
| `audio/ui/` | службові звуки плеєра: тік, дзвіночок, тиша для пауз (`tools/ui_sounds.py`) |
| `site/` | PWA на Preact: `npm run build` збирає `site/dist` разом з даними, Action `pages.yml` публікує на Pages |

Сайт: https://sdhnik.github.io/volta/ (пробний урок: `?date=sample`, інший день: `?date=2026-12-21`).

Архітектура й рішення: документ «Volta — архітектура» в Claude.
