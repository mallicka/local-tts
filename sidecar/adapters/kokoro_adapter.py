from .base import MLX, Adapter


class KokoroWarmup:
    native_speed = True

    def warm_up(self, voice):
        # Pay first-use language initialization during loading instead of on the first hotkey.
        for _ in self.generate("Hello.", voice, None, 1.0):
            pass


class KokoroMLX(KokoroWarmup, MLX):
    def options(self, voice, reference):
        return {"voice": voice, "lang_code": voice[0]}


class Kokoro(KokoroWarmup, Adapter):
    requirements = (
        "kokoro==0.9.4",
        "misaki[en,zh]",
        "pyopenjtalk-plus",
        "fugashi",
        "unidic",
        "jaconv",
        "mojimoji",
        "espeakng-loader",
        "pip",
        "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl#sha256=1932429db727d4bff3deed6b34cfc05df17794f4a52eeb26cf8928f7c1a0fb85",
        "transformers<5",
    )

    def load(self):
        from kokoro import KModel

        self.model = (
            KModel(
                config=str(self.path / "config.json"),
                model=str(self.path / "kokoro-v1_0.pth"),
            )
            .to(self.device)
            .eval()
        )
        self.pipeline = None

    def generate(self, text, voice, reference, speed):
        from kokoro import KPipeline

        if not self.pipeline or self.pipeline.lang_code != voice[0]:
            self.pipeline = KPipeline(lang_code=voice[0], model=self.model)
        for result in self.pipeline(
            text, speed=speed, voice=str(self.path / "voices" / (voice + ".pt"))
        ):
            yield result.audio.detach().cpu().numpy(), 24000

    def unload(self):
        self.pipeline = None
        super().unload()
