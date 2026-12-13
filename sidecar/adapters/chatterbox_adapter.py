from .base import MLX, Adapter


class ChatterboxMLX(MLX):
    def options(self, voice, reference):
        return {
            "lang_code": voice,
            "ref_audio": reference,
            "verbose": False,
            "stream": True,
        }


class Chatterbox(Adapter):
    requirements = ("chatterbox-tts==0.1.7",)

    def load(self):
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS

        self.model = ChatterboxMultilingualTTS.from_local(self.path, self.device)
        self.original = self.model.conds

    def generate(self, text, voice, reference, speed):
        self.model.conds = self.original
        audio = self.model.generate(
            text, language_id=voice, audio_prompt_path=reference
        )
        yield audio.detach().cpu().numpy(), self.model.sr

    def unload(self):
        self.original = None
        super().unload()
