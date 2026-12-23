"""One small interface to whichever language model is available.

Default: an open model served by llama.cpp inside the GitHub Actions runner (see
scripts/local_model.sh). No account, no key, no cost for a public repository.
Optional: set the OPENAI_API_KEY secret to use an OpenAI-compatible service instead
(OPENAI_MODEL and OPENAI_BASE_URL choose which one).
"""
import json, os, sys, time, urllib.error, urllib.request

LOCAL_URL = os.getenv("LOCAL_LLM_URL", "http://127.0.0.1:8080/v1")


class ModelUnavailable(RuntimeError):
    """No model could answer. The caller must not invent text in its place."""


class Model:
    def __init__(self, url, name, label, key="", local=True, seed=None):
        self.url, self.name, self.label, self.key, self.local, self.seed = url.rstrip("/"), name, label, key, local, seed
        self.calls, self.seconds, self.words = 0, 0.0, 0

    def chat(self, system, user, max_tokens=180, temperature=0.95, schema=None, slot=None, tries=2):
        """Return plain text, or a dict when a JSON schema is given."""
        body = {"model": self.name, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if self.local:
            body.update(max_tokens=max_tokens, temperature=temperature, top_p=0.95, top_k=64, cache_prompt=True,
                        chat_template_kwargs={"enable_thinking": False})
            if slot is not None:
                body["id_slot"] = slot
            if self.seed is not None:
                body["seed"] = self.seed + self.calls
        else:
            body.update(max_completion_tokens=max_tokens * 3, temperature=min(temperature, 1.0))
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}
        problem = None
        for attempt in range(tries):
            try:
                text = self._post(body)
                return json.loads(text) if schema else text
            except urllib.error.HTTPError as error:
                problem = f"HTTP {error.code}"
                if error.code == 400 and "temperature" in body and not self.local:
                    body.pop("temperature")  # some hosted models only accept their default
                elif error.code in (401, 403):
                    break
            except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
                problem = type(error).__name__
            time.sleep(2 * (attempt + 1))
        raise ModelUnavailable(problem or "no answer")

    def _post(self, body):
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        started = time.time()
        request = urllib.request.Request(self.url + "/chat/completions", data=json.dumps(body).encode(), headers=headers)
        with urllib.request.urlopen(request, timeout=420 if self.local else 60) as response:
            answer = json.load(response)
        text = answer["choices"][0]["message"].get("content") or ""
        if not text.strip():
            raise ValueError("empty answer")
        self.calls += 1
        self.seconds += time.time() - started
        self.words += len(text)
        return text


def connect(seed=None):
    """Pick the configured model, or raise ModelUnavailable."""
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if key:
        name = os.getenv("OPENAI_MODEL", "").strip() or "gpt-4o-mini"
        return Model(os.getenv("OPENAI_BASE_URL", "").strip() or "https://api.openai.com/v1", name, name, key, local=False)
    try:
        with urllib.request.urlopen(LOCAL_URL.rsplit("/v1", 1)[0] + "/health", timeout=5) as response:
            if response.status != 200:
                raise OSError(response.status)
    except OSError as error:
        print("Local model is not running:", type(error).__name__, file=sys.stderr)
        raise ModelUnavailable("local model is not running") from None
    return Model(LOCAL_URL, "local", os.getenv("LOCAL_LLM_LABEL", "").strip() or "本機開源模型", seed=seed)
