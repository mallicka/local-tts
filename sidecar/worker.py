"""One model per process. Keep third-party print/log output off the framing pipe."""

import json
import os
import re
import struct
import sys
import traceback
from queue import Queue
from threading import Event, Thread

from library import CATALOG, adapter_class, backend, directory


def phrases(text):
    for sentence in re.split(r"(?<=[.!?。！？])\s*|\n+", text.strip()):
        while len(sentence) > 280:
            split = sentence.rfind(" ", 0, 280)
            split = split if split > 60 else 280
            yield sentence[:split]
            sentence = sentence[split:].strip()
        if sentence:
            yield sentence


def main():
    pipe = os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=65536)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())

    def frame(data=b"", rate=0):
        pipe.write(struct.pack("<II", len(data), rate) + data)
        pipe.flush()

    model = CATALOG[sys.argv[1]]
    try:
        import numpy as np

        if backend(model) == "torch":
            import torch

            device = (
                "cuda"
                if torch.cuda.is_available()
                else "mps"
                if torch.backends.mps.is_available()
                else "cpu"
            )
        else:
            device = "mps"
        engine = adapter_class(model)(directory(model), device)
        engine.load()
        engine.warm_up(model["voices"][0])
        frame(device.encode())
    except Exception as exc:
        traceback.print_exc()
        frame(str(exc).encode()[:500] or b"Failed to load model", 1)
        return
    requests = Queue()
    stop = Event()

    def reader():
        for line in sys.stdin:
            if line.strip() == "stop":
                stop.set()
            else:
                stop.clear()
                requests.put(json.loads(line))
        stop.set()
        requests.put(None)

    Thread(target=reader, daemon=True).start()
    try:
        while (req := requests.get()) is not None:
            try:
                for phrase in phrases(req["input"]):
                    if stop.is_set():
                        break
                    for audio, rate in engine.generate(
                        phrase, req["voice"], req.get("reference"), req["speed"]
                    ):
                        if stop.is_set():
                            break
                        a = np.asarray(audio, dtype=np.float32).reshape(-1)
                        if len(a) == 0:
                            continue
                        if req["speed"] != 1 and not engine.native_speed:
                            a = np.interp(
                                np.arange(0, len(a), req["speed"]), np.arange(len(a)), a
                            )
                        frame((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes(), rate)
                frame()
            except Exception as exc:
                traceback.print_exc()
                frame(str(exc).encode()[:500] or b"Speech generation failed", 1)

    finally:
        engine.unload()


if __name__ == "__main__":
    main()
