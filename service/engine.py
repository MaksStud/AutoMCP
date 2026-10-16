from typing import Any
from core.config import settings


class MCPCore:
    def __init__(self):
        self.version: str = settings.version
        self.lifecycle: list[str, Any] = [] 

    def register_lifecycle(self, lifecycle: Lifecycle) -> None:
        ...



class Lifecycle:

    def __init__(self):
        self.name: str = ''
        self.protocol_version = 