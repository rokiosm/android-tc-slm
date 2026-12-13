"""Set up the pinned local MLX model and bound its resource use."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .evidence import write_json
from .isolation import install
from .layout import BASE_REPO, BASE_REVISION, CODE

GIB = 1024**3
QUANTIZED_LINEARS = 186
EVAL_IMAGE_SIZE = (720, 1280)


def require_base(path):
    base = path.expanduser().resolve()
    if not (base / "config.json").is_file() or not any(base.glob("*.safetensors")):
        raise ValueError(f"Qwen3.5-2B must be available in {base}. See prepare_model.py.")
    return base


def enable_local_runtime():
    sys.path.insert(0, str(CODE / "vendor"))
    install()


class MemoryGuard:
    def __init__(self):
        import psutil

        self.psutil = psutil
        self.initial_swap = psutil.swap_memory().used
        self.minimum_free = psutil.virtual_memory().available
        self.max_swap = 0
        if self.minimum_free < 6 * GIB:
            raise RuntimeError("Insufficient memory to load the local model")

    def check(self):
        self.minimum_free = min(self.minimum_free, self.psutil.virtual_memory().available)
        self.max_swap = max(self.max_swap, self.psutil.swap_memory().used - self.initial_swap)
        if self.minimum_free < 3 * GIB or self.max_swap > GIB:
            raise RuntimeError(
                f"Memory guard stopped the run: {self.minimum_free / GIB:.2f} GiB available at minimum, "
                f"{self.max_swap / GIB:.2f} GiB peak swap increase"
            )


def open_engine(base, checkpoint, max_input_tokens):
    import mlx.core as mx
    from vision_decision.backend import MLXDirect

    mx.set_memory_limit(12 * GIB)
    mx.set_cache_limit(512 * 1024**2)
    with TemporaryDirectory() as folder:
        bundle = Path(folder) / "model.json"
        write_json(bundle, {"repo": BASE_REPO, "revision": BASE_REVISION, "path": str(require_base(base))})
        return MLXDirect(bundle=bundle, adapter=checkpoint, readout_codes=255,
                         prompt_layout="standard", max_input_tokens=max_input_tokens)


def quantize_language(model):
    import mlx.core as mx
    import mlx.nn as nn

    module_names = {
        key for key, layer in model.named_modules()
        if key.startswith("language_model.model.layers.") and isinstance(layer, nn.Linear)
        and layer.weight.shape[1] % 64 == 0
    }
    if len(module_names) != QUANTIZED_LINEARS:
        raise ValueError(f"Expected {QUANTIZED_LINEARS} quantized linear layers, found {len(module_names)}")
    nn.quantize(model, group_size=64, bits=4, mode="affine", class_predicate=lambda key, _: key in module_names)
    mx.eval(model.parameters())
    return len(module_names)


def read_image(path, size=EVAL_IMAGE_SIZE):
    from PIL import Image

    with Image.open(path) as source:
        picture = source.convert("RGB")
    picture.thumbnail(size)
    return picture
