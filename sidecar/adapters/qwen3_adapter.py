from .base import Adapter


class Qwen3(Adapter):
    requirements = ("qwen-tts==0.1.1", "torch", "torchaudio", "accelerate")

    def load(self):
        import torch
        from qwen_tts import Qwen3TTSModel

        self.model = Qwen3TTSModel.from_pretrained(
            str(self.path),
            device_map=self.device,
            dtype=torch.float32 if self.device == "cpu" else torch.float16,
        )

    def generate(self, text, voice, reference, speed):
        waves, sr = self.model.generate_custom_voice(
            text=text, speaker=voice, language="Auto"
        )
        for wave in waves:
            yield wave, sr
