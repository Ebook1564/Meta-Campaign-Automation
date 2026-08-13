import requests
import json


class OllamaClient:
    def __init__(self, base_url="http://localhost:11434"):
        self.base_url = base_url

    def is_connected(self) -> bool:
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def list_models(self) -> list:
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                return [m["name"] for m in data.get("models", [])]
        except Exception:
            pass
        return []

    def embed(self, text: str, model: str = "nomic-embed-text") -> list:
        try:
            resp = requests.post(
                f"{self.base_url}/api/embed",
                json={"model": model, "input": text},
                timeout=30,
            )
            if resp.status_code == 200:
                data = resp.json()
                embeddings = data.get("embeddings", [])
                if embeddings:
                    return embeddings[0]
        except Exception:
            pass
        return []

    def embed_batch(self, texts: list, model: str = "nomic-embed-text") -> list:
        try:
            resp = requests.post(
                f"{self.base_url}/api/embed",
                json={"model": model, "input": texts},
                timeout=60,
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("embeddings", [])
        except Exception:
            pass
        return []

    def generate_json(self, prompt: str, model: str = "qwen2.5:7b", system: str = "",
                       options: dict = None, timeout: int = 30) -> dict:
        """Ask the model to return structured JSON (Ollama's format='json' mode)
        and parse it. Returns None on any failure (connection, non-200, bad JSON)
        so callers can fall back to a non-LLM path instead of crashing."""
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
        }
        if system:
            payload["system"] = system
        if options:
            payload["options"] = options

        try:
            resp = requests.post(f"{self.base_url}/api/generate", json=payload, timeout=timeout)
            if resp.status_code == 200:
                data = resp.json()
                return json.loads(data.get("response", ""))
        except Exception:
            pass
        return None

    def generate(self, prompt: str, model: str = "qwen2.5:7b", context: str = "") -> str:
        system_prompt = "You are a sales intelligence assistant. Answer questions about company leads based on the provided data. Be concise and specific."
        if context:
            full_prompt = f"Context:\n{context}\n\nQuestion: {prompt}\n\nAnswer:"
        else:
            full_prompt = prompt

        try:
            resp = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": model,
                    "prompt": full_prompt,
                    "system": system_prompt,
                    "stream": False,
                },
                timeout=120,
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("response", "")
        except Exception:
            pass
        return "Error: Could not generate response. Check if Ollama is running."

    def generate_stream(self, prompt: str, model: str = "qwen2.5:7b", context: str = ""):
        system_prompt = "You are a sales intelligence assistant. Answer questions about company leads based on the provided data. Be concise and specific."
        if context:
            full_prompt = f"Context:\n{context}\n\nQuestion: {prompt}\n\nAnswer:"
        else:
            full_prompt = prompt

        try:
            resp = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": model,
                    "prompt": full_prompt,
                    "system": system_prompt,
                    "stream": True,
                },
                timeout=120,
            )
            if resp.status_code == 200:
                for line in resp.iter_lines():
                    if line:
                        data = json.loads(line)
                        token = data.get("response", "")
                        yield token
                        if data.get("done"):
                            break
        except Exception:
            yield "Error: Could not generate response."
