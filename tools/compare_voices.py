"""Volta: зразки для порівняння голосів (етап 2).

Озвучує однаковий набір слів і фразу трьома голосами:
Athina і Nestoras (edge-tts) офлайн-голос Piper el_GR-rapunzelina-low
і жіночий голос Google Translate (gTTS).
Результат: audio/compare/<голос>_<темп>.mp3

Запуск: python tools/compare_voices.py <шлях до piper .onnx>
"""
import asyncio
import pathlib
import subprocess
import sys

import edge_tts

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "audio" / "compare"
TEXT = "η στάση. το εισιτήριο. ο σταθμός. το λεωφορείο. Ένα εισιτήριο, παρακαλώ. Συγγνώμη, πού είναι η στάση;"
EDGE = {"athina": "el-GR-AthinaNeural", "nestoras": "el-GR-NestorasNeural"}
RATES = {"slow": ("-25%", 1.33), "normal": ("+0%", 1.0)}


async def edge(name: str, speed: str) -> bool:
    path = OUT / f"{name}_{speed}.mp3"
    for attempt in range(1, 9):
        try:
            await edge_tts.Communicate(TEXT, EDGE[name], rate=RATES[speed][0]).save(str(path))
            print(f"{name} {speed}: ok")
            return True
        except Exception as exc:
            print(f"  {name} {speed} спроба {attempt}: {type(exc).__name__}")
            path.unlink(missing_ok=True)
            await asyncio.sleep(5 * attempt)
    print(f"{name} {speed}: FAIL")
    return False


def piper(model: str, speed: str) -> bool:
    wav = OUT / f"piper_{speed}.wav"
    subprocess.run(
        ["piper", "--model", model, "--output_file", str(wav), "--length_scale", str(RATES[speed][1])],
        input=TEXT.encode("utf-8"), check=True,
    )
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "64k",
                    str(OUT / f"piper_{speed}.mp3")], check=True)
    wav.unlink()
    print(f"piper {speed}: ok")
    return True


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ok = True
    for name in EDGE:
        for speed in RATES:
            ok &= await edge(name, speed)
    for speed in RATES:
        ok &= piper(sys.argv[1], speed)
    from gtts import gTTS  # Google Translate, жіночий голос, без ключа
    for speed in RATES:
        gTTS(TEXT, lang="el", slow=(speed == "slow")).save(str(OUT / f"google_{speed}.mp3"))
        print(f"google {speed}: ok")
    sys.exit(0 if ok else 1)


asyncio.run(main())
