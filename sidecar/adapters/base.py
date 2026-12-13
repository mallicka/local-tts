"""Adapter contract. Heavy dependencies must only be imported in the worker."""

import gc
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# A chunk is mono floating point audio and its native sample rate.
Chunk = tuple[Any, int]


class Adapter(ABC):
    native_speed = False
    requirements: tuple[str, ...] = ()

    def __init__(self, path: Path, device: str):
        self.path = path
        self.device = device
        self.model = None

    @abstractmethod
    def load(self) -> None: ...

    @abstractmethod
    def generate(
        self, text: str, voice: str, reference: str | None, speed: float
    ) -> Iterator[Chunk]: ...

    def warm_up(self, voice: str):
        """Optionally prepare the tokenizer or compile inference kernels."""

    def unload(self):
        self.model = None
        gc.collect()
        if "torch" in sys.modules:
            torch = sys.modules["torch"]
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            if self.device == "mps" and torch.backends.mps.is_available():
                torch.mps.empty_cache()
        if "mlx.core" in sys.modules:
            mx = sys.modules["mlx.core"]
            if hasattr(mx, "clear_cache"):
                mx.clear_cache()
            else:
                mx.metal.clear_cache()


class MLX(Adapter):
    def load(self):
        from mlx_audio.tts.utils import load_model

        self.model = load_model(str(self.path))

    def options(self, voice, reference):
        return {"voice": voice, "stream": True}

    def generate(self, text, voice, reference, speed):
        options = self.options(voice, reference)
        if self.native_speed:
            options["speed"] = speed
        for result in self.model.generate(text=text, **options):
            yield result.audio, result.sample_rate
