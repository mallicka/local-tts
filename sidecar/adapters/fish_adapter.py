from .base import MLX, Adapter


class FishMLX(MLX):
    def options(self, voice, reference):
        return {"stream": True}


class Fish(Adapter):
    # S1 uses the published wheel. S2 needs the upstream source tree and Hydra configs.
    requirements = (
        "click",
        "tqdm",
        "torch==2.8.0",
        "torchaudio==2.8.0",
        "transformers==4.57.3",
        "hydra-core",
        "lightning",
        "einops",
        "librosa",
        "loguru",
        "pyrootutils",
        "loralib",
        "einx==0.2.2",
        "pydub",
        "ormsgpack",
        "tiktoken",
        "cachetools",
        "descript-audio-codec",
        "pydantic",
        "natsort",
        "rich",
        "zstandard",
        "setuptools<81",
    )
    wheel = "fish-speech==0.1.0"

    def load(self):
        import torch
        from fish_speech.inference_engine import TTSInferenceEngine
        from fish_speech.models.dac.inference import load_model
        from fish_speech.models.text2semantic.inference import launch_thread_safe_queue

        precision = torch.float16 if self.device != "cpu" else torch.float32
        decoder = load_model(
            config_name="modded_dac_vq",
            checkpoint_path=str(self.path / "codec.pth"),
            device=self.device,
        )
        queue = launch_thread_safe_queue(
            checkpoint_path=self.path,
            device=self.device,
            precision=precision,
            compile=False,
        )
        self.model = TTSInferenceEngine(
            llama_queue=queue, decoder_model=decoder, precision=precision, compile=False
        )

    def generate(self, text, voice, reference, speed):
        from fish_speech.utils.schema import ServeTTSRequest

        for part in self.model.inference(
            ServeTTSRequest(text=text, format="wav", streaming=True)
        ):
            if part.code == "error":
                raise part.error
            if part.code == "segment":
                yield part.audio[1], part.audio[0]


class Fish2(Fish):
    wheel = None
    source = "3dd1f85c402ee6f0a17c2971d3b0dd8d881ca139"
