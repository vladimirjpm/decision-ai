"""Local ONNX text embedder (fastembed + BGE-small) behind the Embedder port.

EXCEPTION (read first): this module installs a stub ``PIL`` module into
``sys.modules`` *before* importing fastembed. fastembed's package __init__
eagerly imports its image-embedding stack, which imports Pillow's compiled
``_imaging`` DLL. On this project's Windows host an Application Control policy
blocks that specific DLL, so a bare ``import fastembed`` raises ImportError even
though we only ever use text embeddings. onnxruntime and tokenizers (the pieces
text embedding actually needs) load fine. The stub satisfies the import-time
attribute access in fastembed.image and nothing else — no image code ever runs.
If you upgrade fastembed and see AttributeError from PIL.Image, extend the stub.

Zero cost, offline after the first model download (cached under a stable dir, not
the OS temp). Vectors are L2-normalized so cosine similarity == dot product.
This is the default Embedder; a hosted API is a later implementation of the port.
"""

from __future__ import annotations

import enum
import sys
import types
from pathlib import Path
from typing import Sequence

import numpy as np

_MODEL_NAME = "BAAI/bge-small-en-v1.5"
_DIM = 384


def _install_pil_stub() -> None:
    """Register a minimal fake PIL so fastembed's image import does not load the
    policy-blocked Pillow DLL. No-op if a real Pillow actually loads.

    Note the check is on PIL.Image, not PIL: the PIL *package* imports fine —
    it is PIL.Image's compiled _imaging extension that the policy blocks, and a
    failed submodule import leaves a partial 'PIL' entry in sys.modules. So we
    probe PIL.Image and overwrite any partial entries when it fails to load."""
    try:  # a working Pillow is fine — prefer it, only stub when it fails to load.
        import PIL.Image  # noqa: F401

        return
    except Exception:
        pass

    pil = types.ModuleType("PIL")
    image = types.ModuleType("PIL.Image")

    class Resampling(enum.IntEnum):
        NEAREST = 0
        LANCZOS = 1
        BILINEAR = 2
        BICUBIC = 3
        BOX = 4
        HAMMING = 5

    class _Image:  # placeholder type for annotations like `int | Image.Image`
        pass

    image.Image = _Image
    image.Resampling = Resampling
    pil.Image = image
    sys.modules["PIL"] = pil
    sys.modules["PIL.Image"] = image


def _default_cache_dir() -> str:
    """A stable, persistent cache dir so the model is downloaded once, not into
    the OS temp (which gets swept and forces a re-download)."""
    path = Path.home() / ".cache" / "decisionai" / "fastembed"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


class FastEmbedEmbedder:
    """Implements application.ports.Embedder with a local quantized BGE-small.

    The ONNX model is loaded lazily on first use, so constructing the embedder
    (in deps wiring) is cheap and free of side effects. Loading it once and
    reusing the instance is the caller's job — see api/deps.get_embedder.
    """

    version = f"fastembed-{_MODEL_NAME}"
    dim = _DIM

    def __init__(
        self, model_name: str = _MODEL_NAME, cache_dir: str | None = None
    ) -> None:
        self._model_name = model_name
        self.version = f"fastembed-{model_name}"
        self._cache_dir = cache_dir or _default_cache_dir()
        self._model = None  # lazy

    def _ensure_model(self):
        if self._model is None:
            _install_pil_stub()
            from fastembed import TextEmbedding

            self._model = TextEmbedding(
                model_name=self._model_name, cache_dir=self._cache_dir
            )
        return self._model

    @staticmethod
    def _normalize(vec: np.ndarray) -> tuple[float, ...]:
        norm = float(np.linalg.norm(vec))
        if norm == 0.0:
            return tuple(float(x) for x in vec)
        return tuple(float(x) for x in (vec / norm))

    def embed_documents(self, texts: Sequence[str]) -> tuple[tuple[float, ...], ...]:
        if not texts:
            return ()
        model = self._ensure_model()
        return tuple(self._normalize(np.asarray(v)) for v in model.embed(list(texts)))

    def embed_query(self, text: str) -> tuple[float, ...]:
        model = self._ensure_model()
        # query_embed prepends BGE's retrieval instruction to the query only.
        vec = next(iter(model.query_embed([text])))
        return self._normalize(np.asarray(vec))
