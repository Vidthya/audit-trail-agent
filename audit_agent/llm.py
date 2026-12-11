"""The language-model side, kept behind one small interface.

Anything with a complete(system, user) -> str method can be used. This lets the
tests and CI run with no API key, and a real model be plugged in for evaluation.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

from .rules import find_fields


class FakeLLM:
    """A stand-in for tests. It is NOT a language model and says nothing about
    how well a real one performs: it only lets us test the harness around it.

    hallucinate_every=k makes every k-th answer contain a made-up total with a
    made-up quote, to test that the grounding check catches it."""

    name = "fake-llm"
    version = "test"

    def __init__(self, hallucinate_every=0):
        self.hallucinate_every = hallucinate_every
        self.calls = 0

    def complete(self, system, user):
        self.calls += 1
        match = re.search(r"<document>\n(.*?)\n</document>", user, re.S)
        text = match.group(1) if match else ""
        raw = find_fields(text, tolerant=True)
        if self.hallucinate_every and self.calls % self.hallucinate_every == 0:
            raw["total"] = {"value": 999.99, "quote": "Total: GBP 999.99"}
        return json.dumps(raw)


class AnthropicLLM:
    """Real model through the Anthropic API. Needs `pip install anthropic` and an
    ANTHROPIC_API_KEY. Set ANTHROPIC_MODEL to choose a model.

    Note: written to the public API but not run against the live service while
    building this project, so run it on a small sample first."""

    def __init__(self, model=None):
        import anthropic  # imported here so the rest works without the package

        self.client = anthropic.Anthropic()
        self.model = model or os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
        self.name = self.model
        self.version = "api"

    def complete(self, system, user):
        message = self.client.messages.create(
            model=self.model, max_tokens=600, temperature=0,
            system=system, messages=[{"role": "user", "content": user}])
        return message.content[0].text


class MistralLLM:
    """Real model through the Mistral API, using only the standard library.

    Needs a MISTRAL_API_KEY environment variable. Set MISTRAL_MODEL to choose a
    model (default: mistral-small-latest). It asks for JSON mode, retries rate
    limits and server errors a few times, and reports the model name in the
    evidence trail like the other models do.

    Note: written to Mistral's public chat-completions documentation but not run
    against the live service while building this project, so try a small sample
    first (python -m audit_agent.run --n 20 --extractor mistral)."""

    URL = "https://api.mistral.ai/v1/chat/completions"

    def __init__(self, model=None, api_key=None, retries=4, timeout=60):
        self.api_key = api_key or os.environ.get("MISTRAL_API_KEY")
        if not self.api_key:
            raise RuntimeError("Set the MISTRAL_API_KEY environment variable first.")
        self.model = model or os.environ.get("MISTRAL_MODEL", "mistral-small-latest")
        self.name = self.model
        self.version = "api"
        self.retries = retries
        self.timeout = timeout

    def _post(self, payload):
        request = urllib.request.Request(
            self.URL, data=json.dumps(payload).encode(), method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json",
                     "Authorization": f"Bearer {self.api_key}"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode())

    def complete(self, system, user):
        payload = {"model": self.model, "temperature": 0, "max_tokens": 600,
                   "response_format": {"type": "json_object"},
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": user}]}
        for attempt in range(self.retries + 1):
            try:
                body = self._post(payload)
                return body["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as error:
                retryable = error.code == 429 or error.code >= 500
                if not retryable or attempt == self.retries:
                    raise
            except urllib.error.URLError:
                if attempt == self.retries:
                    raise
            time.sleep(2 ** attempt)


class OllamaLLM:
    """A model running on your own computer through Ollama (free, no API key).

    Install Ollama, then `ollama pull mistral` (an open-weight Mistral model).
    Set OLLAMA_MODEL to use a different model and OLLAMA_HOST if Ollama is not at
    http://localhost:11434. Local models on a CPU are slow: try --n 20 first.

    Note: written to Ollama's documented /api/chat endpoint but not run against a
    real Ollama install while building this project."""

    def __init__(self, model=None, host=None, timeout=600):
        self.model = model or os.environ.get("OLLAMA_MODEL", "mistral")
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        self.name = f"ollama:{self.model}"
        self.version = "local"
        self.timeout = timeout

    def _post(self, payload):
        request = urllib.request.Request(
            f"{self.host}/api/chat", data=json.dumps(payload).encode(), method="POST",
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode())

    def complete(self, system, user):
        payload = {"model": self.model, "stream": False, "format": "json",
                   "options": {"temperature": 0},
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": user}]}
        try:
            body = self._post(payload)
        except urllib.error.URLError as error:
            raise RuntimeError(
                f"Could not reach Ollama at {self.host}. Is it running, and have you run "
                f"`ollama pull {self.model}`? ({error})") from error
        return body["message"]["content"]
