# Adding local voices and inference engines

[Documentation home](README.md) · [Architecture](architecture.md)

Use the smallest extension that fits. The [catalog](../sidecar/catalog.json) is shared by React at build time, Rust through include_str!, and Python at runtime. The [registry](../sidecar/adapters/__init__.py) maps a family and engine to a class. Restart development and rebuild release resources after editing either.

## Existing voice or compatible checkpoint

For another voice in a model's existing inventory, add the exact ID to its voices array. Make sure the file filters include any new assets. For Chatterbox the language entries and voice codes are paired by index. Do not reorder one array independently.

For another checkpoint compatible with an existing adapter, copy the closest catalog item. The following illustrates the shape using deliberately fictional repositories. Do not add it unchanged.

```json
{
  "id": "example-customvoice",
  "adapter": "qwen3",
  "name": "Example CustomVoice",
  "author": "Example Publisher",
  "tag": "Custom voice",
  "languages": ["English", "French"],
  "voices": ["Vivian", "Ryan"],
  "torch": {"repo":"example-org/example-customvoice","size":"2 GB"},
  "mlx": {"repo":"example-org/example-customvoice-mlx","size":"1 GB"}
}
```

- Use a stable ID distinct from tray command names and all other models. Configured voices are saved by this ID. Use a distinct repo path per managed checkpoint on each platform, because deleting one entry removes that directory.
- Keep a torch variant for the fallback path. Supply mlx only if tested on Apple Silicon. Omit it to use Torch there. Rust and Python must choose the same repository. Do not label a base or voice-design checkpoint as CustomVoice.
- Each variant has a repo and estimated size. Optional files are glob patterns. Include every config, tokenizer, speaker, codec and weight shard the loader needs. Optional extras are supplemental repositories downloaded into the same directory. Avoid colliding filenames. Use engine for a registry specialization such as torch-s2.
- The first voice is the default. Use real checkpoint speaker IDs and test pronunciation for each advertised language. Set clone only if the loader accepts a reference and the UI maps its language selection correctly. The existing control uses clone to choose a language selector. Introduce separate capability fields if a future cloning model needs both voice and language.
- A gated flag only describes access in the UI. Hugging Face authorization still comes from the environment or the user's Hub login. Verify that unpublished, gated and unavailable artifacts produce a recoverable download error.
- Check licensing and origin, including quantizer, original weights and voice assets. Before shipping a reviewed version, pin approved revisions and hashes. Runtime downloads currently select the Hub's current revision.

## New engine

1. Create `sidecar/adapters/example_adapter.py`. Start with [Kokoro](../sidecar/adapters/kokoro_adapter.py) for separate MLX and Torch implementations or [Qwen](../sidecar/adapters/qwen3_adapter.py) for named speakers.
2. Implement the [base contract](../sidecar/adapters/base.py). This is illustrative pseudocode. Replace the example package, version and engine methods with the upstream API.

```python
from .base import Adapter

class Example(Adapter):
    requirements = ("example-engine==1.0.0",)
    native_speed = True

    def load(self):
        from example_engine import Synthesizer
        self.model = Synthesizer.from_directory(self.path, device=self.device)

    def generate(self, text, voice, reference, speed):
        for part in self.model.stream(text=text, speaker=voice, speed=speed):
            yield part.mono_float_samples, part.sample_rate
```

3. Import the class in the registry and add an entry such as `"example": {"torch": Example}`. Add a corresponding catalog row using adapter `example`. Supply a separate MLX implementation only when supported. If a new dependency set is needed, use a unique class name because isolated environment directories derive from class names.
4. Import heavy libraries inside load. Keep all model tensors and subprocess ownership inside the worker. Never instantiate a second model to test availability. With a nonempty requirements tuple, provision dependencies in that worker's environment. Empty requirements reuse the base runtime. The current non-MLX worker imports Torch before load, so declare Torch for a new Torch worker. To add a genuinely different backend, also update device detection and environment selection in worker.py.
5. Yield finite one-dimensional mono floats in the range -1 to 1 at a stable integer sample rate. Convert framework tensors to CPU arrays before yielding. The worker performs PCM16 conversion. Set native_speed only when the engine actually applies the requested speed. Release cached pipelines in unload and call super().unload(). Keep optional warm-up short and avoid using private user text.
6. A compatible adapter requires no new HTTP route or audio decoder. New source files matching the adapter Python glob are bundled. Additional data files and subdirectories must be included in [tauri.conf.json](../src-tauri/tauri.conf.json). Add artwork to [Brand.tsx](../src/components/Brand.tsx) only if you have rights to it.

## Acceptance test

Run the catalog and protocol tests from [Development](development.md). Check both CPU and accelerator selection where supported. Then download, interrupt, restart, resume and load the new checkpoint. Read short and long text at three speeds. Cancel midway and immediately start again. Swap to another family and verify the previous worker has exited. Deliberately fail a load in a disposable test environment. Confirm health reports no active model and the UI can load a known-good one. Verify the packaged build from a fresh account with no source checkout.
