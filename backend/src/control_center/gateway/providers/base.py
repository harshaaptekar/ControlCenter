from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from control_center.gateway.domain.models import InternalChunk, InternalRequest, InternalResponse


class Provider(ABC):
    """One LLM vendor. Add a vendor by adding a subclass; nothing else changes (Open/Closed)."""

    name: str

    @abstractmethod
    def handles(self, model: str) -> bool:
        """True if this provider serves `model`."""

    @abstractmethod
    async def complete(self, request: InternalRequest) -> InternalResponse:
        """Full answer in one response."""

    @abstractmethod
    def stream(self, request: InternalRequest) -> AsyncIterator[InternalChunk]:
        """Answer as chunks, yielded as soon as the vendor sends them."""
