"""Run with the installed TTS Studio runtime after downloading Kokoro."""
import asyncio
import sys
import wave
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "sidecar"))
import server

lines = [
    "What if you could listen to the words on your screen?",
    "In T T S Studio, load a voice like Kokoro.",
    "Highlight a passage, then tap your shortcut.",
    "Just before sunrise, the ocean turns the color of sea glass.",
    "That's Kokoro, running right on your computer.",
    "Change the speed, or tap again to stop.",
    "Try T T S Studio for Mac and Windows.",
]


async def main():
    model = server.item("kokoro")
    await server.load(server.Load(model_id="kokoro", adapter="kokoro",
                                  local_path=str(server.directory(model))))
    try:
        for i, line in enumerate(lines):
            result = await server.speech(server.Speech(model="kokoro", input=line, speed=1.02))
            data = b"".join([chunk async for chunk in result.body_iterator])
            rate = int.from_bytes(data[24:28], "little")
            with wave.open(str(here / f"line{i}.wav"), "wb") as out:
                out.setparams((1, 2, rate, 0, "NONE", ""))
                out.writeframes(data[44:])
            print(i, len(data[44:]) / 2 / rate)
    finally:
        await server.unload()


asyncio.run(main())
