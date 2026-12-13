from .base import MLX
from .chatterbox_adapter import Chatterbox, ChatterboxMLX
from .fish_adapter import Fish, Fish2, FishMLX
from .kokoro_adapter import Kokoro, KokoroMLX
from .qwen3_adapter import Qwen3

REGISTRY = {
    "kokoro": {"mlx": KokoroMLX, "torch": Kokoro},
    "chatterbox": {"mlx": ChatterboxMLX, "torch": Chatterbox},
    "qwen3": {"mlx": MLX, "torch": Qwen3},
    "fish": {"mlx": FishMLX, "torch": Fish, "torch-s2": Fish2},
}
