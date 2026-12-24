from abc import ABC, abstractmethod


class MusicAdapter(ABC):
    name: str = ""

    @abstractmethod
    async def search(self, query: str, limit: int = 20) -> list[dict]:
        ...

    @abstractmethod
    async def get_features(self, track_id: str) -> dict | None:
        ...

    @abstractmethod
    async def sync_library(self, user_id: str) -> dict:
        ...

    @abstractmethod
    def playback_info(self, track_id: str, client_type: str = "desktop") -> dict:
        ...

    def can_play(self) -> bool:
        return False


class AdapterRegistry:
    def __init__(self):
        self._adapters: dict[str, MusicAdapter] = {}

    def register(self, name: str, adapter: MusicAdapter) -> None:
        self._adapters[name] = adapter

    def get(self, name: str) -> MusicAdapter:
        if name not in self._adapters:
            raise KeyError(f"No adapter registered as '{name}'")
        return self._adapters[name]

    def list(self) -> list[str]:
        return list(self._adapters.keys())
