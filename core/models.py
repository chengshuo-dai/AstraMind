import json
import time
from abc import ABC, abstractmethod
from typing import Generator, Optional
import requests
from core.logger import setup_logger

logger = setup_logger("astramind.models")


class BaseModelAdapter(ABC):
    """model adapter base class, unified interface"""

    def __init__(self, config: dict):
        self.config = config
        self.timeout = config.get("timeout", 60)

    @abstractmethod
    def chat(self, messages: list[dict], **kwargs) -> str:
        """non-streaming chat, Returnreply"""
        ...

    @abstractmethod
    def chat_stream(self, messages: list[dict], **kwargs) -> Generator[str, None, None]:
        """streaming chat, yield token by token"""
        ...

    def _retry(self, func, max_retries: int = 2):
        """request with retry"""
        last_error = None
        for attempt in range(max_retries + 1):
            try:
                return func()
            except Exception as e:
                last_error = e
                if attempt < max_retries:
                    time.sleep(1.5 ** attempt)
        raise last_error


class OllamaAdapter(BaseModelAdapter):
    """Ollama local model adapter"""

    def __init__(self, config: dict):
        super().__init__(config)
        self.base_url = config.get("base_url", "http://localhost:11434")
        self.model = config.get("model", "qwen2.5:7b")
        self.api_url = f"{self.base_url}/api/chat"

    def chat(self, messages: list[dict], **kwargs) -> str:
        def _call():
            resp = requests.post(
                self.api_url,
                json={
                    "model": self.model,
                    "messages": messages,
                    "stream": False,
                    "options": {"temperature": kwargs.get("temperature", 0.7)},
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json()["message"]["content"]

        logger.debug("Ollama chat: model=%s msg_count=%d", self.model, len(messages))
        result = self._retry(_call)
        logger.debug("Ollama response: %d chars", len(result))
        return result

    def chat_stream(self, messages: list[dict], **kwargs) -> Generator[str, None, None]:
        logger.debug("Ollama stream: model=%s msg_count=%d", self.model, len(messages))
        for attempt in range(3):
            try:
                resp = requests.post(
                    self.api_url,
                    json={
                        "model": self.model,
                        "messages": messages,
                        "stream": True,
                        "options": {"temperature": kwargs.get("temperature", 0.7)},
                    },
                    timeout=self.timeout,
                    stream=True,
                )
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if "message" in chunk and "content" in chunk["message"]:
                        yield chunk["message"]["content"]
                    if chunk.get("done"):
                        return
                return
            except Exception as e:
                if attempt < 2:
                    time.sleep(1.5 ** attempt)
                else:
                    raise e


class OpenAIAdapter(BaseModelAdapter):
    """OpenAI  API adapter(support GPT / domestic model provider / DeepSeek etc.)"""

    def __init__(self, config: dict):
        super().__init__(config)
        self.base_url = config.get("base_url", "https://api.openai.com/v1")
        self.api_key = config.get("api_key", "")
        self.model = config.get("model", "gpt-4o-mini")
        self.api_url = f"{self.base_url}/chat/completions"

    def _build_headers(self) -> dict:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

    def chat(self, messages: list[dict], **kwargs) -> str:
        def _call():
            resp = requests.post(
                self.api_url,
                headers=self._build_headers(),
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": kwargs.get("temperature", 0.7),
                    "stream": False,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

        logger.debug("OpenAI chat: model=%s msg_count=%d", self.model, len(messages))
        result = self._retry(_call)
        logger.debug("OpenAI response: %d chars", len(result))
        return result

    def chat_stream(self, messages: list[dict], **kwargs) -> Generator[str, None, None]:
        logger.debug("OpenAI stream: model=%s msg_count=%d", self.model, len(messages))
        for attempt in range(3):
            try:
                resp = requests.post(
                    self.api_url,
                    headers=self._build_headers(),
                    json={
                        "model": self.model,
                        "messages": messages,
                        "temperature": kwargs.get("temperature", 0.7),
                        "stream": True,
                    },
                    timeout=self.timeout,
                    stream=True,
                )
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line or line == b"data: [DONE]":
                        continue
                    if line.startswith(b"data: "):
                        chunk = json.loads(line[6:])
                        delta = chunk["choices"][0].get("delta", {})
                        if "content" in delta and delta["content"] is not None:
                            yield delta["content"]
                return
            except Exception as e:
                if attempt < 2:
                    time.sleep(1.5 ** attempt)
                else:
                    raise e


class ModelRouter:
    """model router: select adapter from configuration"""

    _adapters = {
        "ollama": OllamaAdapter,
        "openai": OpenAIAdapter,
    }

    def __init__(self, config: dict):
        models_config = config.get("models", {})
        self.default = models_config.get("default", "ollama")
        self.adapters: dict[str, BaseModelAdapter] = {}

        for name, adapter_cls in self._adapters.items():
            if name in models_config:
                self.adapters[name] = adapter_cls(models_config[name])

    def get(self, name: Optional[str] = None) -> BaseModelAdapter:
        """get specified model adapter, use default if unspecified"""
        target = name or self.default
        if target not in self.adapters:
            raise ValueError(f"Unknownmodel: {target}, available: {list(self.adapters)}")
        return self.adapters[target]

    @classmethod
    def register_adapter(cls, name: str, adapter_cls):
        """register custom adapter"""
        cls._adapters[name] = adapter_cls
