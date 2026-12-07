"""Message translation (BE-13): provider wrapper with a Redis cache.

Providers (TRANSLATION_PROVIDER):
- `libretranslate`: open source, can be self-hosted (LIBRETRANSLATE_URL, optional LIBRETRANSLATE_API_KEY);
- `deepl`: DEEPL_API_KEY (free keys use https://api-free.deepl.com, the default DEEPL_API_URL).

Empty = translation is off: messages never leave the server.
"""

import hashlib
import json
import logging
from dataclasses import dataclass
from typing import Protocol

import httpx
from redis.asyncio import Redis

from app.core.config import Settings

logger = logging.getLogger("app.translation")


@dataclass(frozen=True)
class Translation:
    text: str
    source_language: str | None  # detected by the provider
    language: str  # target


class TranslationError(Exception):
    """The provider failed or refused the text."""


class Translator(Protocol):
    name: str

    async def translate(self, text: str, target: str) -> Translation: ...


class LibreTranslate:
    name = "libretranslate"

    def __init__(self, http: httpx.AsyncClient, url: str, api_key: str = ""):
        self._http = http
        self._url = url.rstrip("/") + "/translate"
        self._api_key = api_key

    async def translate(self, text: str, target: str) -> Translation:
        body = {"q": text, "source": "auto", "target": target, "format": "text"}
        if self._api_key:
            body["api_key"] = self._api_key
        response = await self._http.post(self._url, json=body)
        if response.status_code != 200:
            raise TranslationError(f"LibreTranslate answered {response.status_code}: {response.text[:200]}")
        data = response.json()
        detected = (data.get("detectedLanguage") or {}).get("language")
        return Translation(text=data["translatedText"], source_language=detected, language=target)


class DeepL:
    name = "deepl"

    def __init__(self, http: httpx.AsyncClient, api_key: str, url: str):
        self._http = http
        self._api_key = api_key
        self._url = url.rstrip("/") + "/v2/translate"

    async def translate(self, text: str, target: str) -> Translation:
        response = await self._http.post(
            self._url,
            headers={"Authorization": f"DeepL-Auth-Key {self._api_key}"},
            json={"text": [text], "target_lang": target.upper()},
        )
        if response.status_code != 200:
            raise TranslationError(f"DeepL answered {response.status_code}: {response.text[:200]}")
        result = response.json()["translations"][0]
        detected = result.get("detected_source_language")
        return Translation(text=result["text"], source_language=detected.lower() if detected else None, language=target)


def translator_from_settings(settings: Settings, http: httpx.AsyncClient) -> Translator | None:
    provider = settings.translation_provider.strip().lower()
    if provider == "libretranslate" and settings.libretranslate_url:
        return LibreTranslate(http, settings.libretranslate_url, settings.libretranslate_api_key)
    if provider == "deepl" and settings.deepl_api_key:
        return DeepL(http, settings.deepl_api_key, settings.deepl_api_url)
    if provider:
        logger.warning("TRANSLATION_PROVIDER=%s is not configured completely; translation is off", provider)
    return None


class TranslationService:
    CACHE_PREFIX = "translation:"

    def __init__(self, translator: Translator | None, redis: Redis, cache_ttl_seconds: int):
        self._translator = translator
        self._redis = redis
        self._ttl = cache_ttl_seconds

    @property
    def available(self) -> bool:
        return self._translator is not None

    def _key(self, text: str, target: str) -> str:
        digest = hashlib.sha256(text.encode()).hexdigest()
        return f"{self.CACHE_PREFIX}{self._translator.name}:{target}:{digest}"

    async def translate(self, text: str, target: str) -> Translation:
        """Translate, or return the cached result. A text already in `target`
        comes back unchanged. Raises TranslationError."""
        if self._translator is None:
            raise TranslationError("Translation is not configured")
        key = self._key(text, target)
        cached = await self._redis.get(key)
        if cached:
            data = json.loads(cached)
            return Translation(text=data["text"], source_language=data["source"], language=target)
        try:
            result = await self._translator.translate(text, target)
        except TranslationError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise TranslationError(f"{self._translator.name} failed: {exc!r}") from exc
        if result.source_language == target:
            result = Translation(text=text, source_language=target, language=target)
        await self._redis.set(key, json.dumps({"text": result.text, "source": result.source_language}), ex=self._ttl)
        return result
