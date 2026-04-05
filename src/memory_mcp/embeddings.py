from __future__ import annotations

from fastembed import TextEmbedding


class EmbeddingManager:
    """Local embedding manager using FastEmbed.

    Default model: BAAI/bge-small-en-v1.5 (384-dim).
    Runs 100% locally, no API keys needed.
    Supports English, Chinese, and other languages via BGE model family.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-small-en-v1.5",
        cache_dir: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir
        self._model: TextEmbedding | None = None

    @property
    def model(self) -> TextEmbedding:
        if self._model is None:
            self._model = TextEmbedding(
                model_name=self.model_name,
                cache_dir=self.cache_dir,
            )
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(vector) for vector in self.model.embed(texts)]

    def embed_query(self, query: str) -> list[float]:
        return self.embed([query])[0]

    @property
    def dimension(self) -> int:
        return 384
