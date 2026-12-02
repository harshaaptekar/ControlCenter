import httpx

from control_center.gateway.providers.base import Provider
from control_center.gateway.providers.gemini import GeminiProvider
from control_center.shared.config import Settings
from control_center.shared.errors import ModelNotFoundError


class ProviderRegistry:
    """Finds the provider for a model name. M2 replaces the lookup with aliases + routing rules."""

    def __init__(self, providers: list[Provider]) -> None:
        self._providers = providers

    @classmethod
    def from_settings(cls, settings: Settings, http: httpx.AsyncClient) -> "ProviderRegistry":
        """Enable each provider that has an API key configured."""
        providers: list[Provider] = []
        if settings.gemini_api_key:
            providers.append(
                GeminiProvider(
                    http, settings.gemini_api_key.get_secret_value(), settings.gemini_base_url
                )
            )
        return cls(providers)

    def resolve(self, model: str) -> Provider:
        for provider in self._providers:
            if provider.handles(model):
                return provider
        raise ModelNotFoundError(
            f"The model '{model}' does not exist or no provider is configured for it."
        )

    @property
    def names(self) -> list[str]:
        return [provider.name for provider in self._providers]
