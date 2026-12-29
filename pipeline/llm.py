"""The only file that knows which AI is used: the service, key and model chosen in Settings.
The default is Claude Code on the owner's Claude plan (no API key). Nothing ever switches service by itself, as others can cost money."""
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from pipeline import keys

# Addresses are fixed, so a key can only go to its own service. models: tried in order if one is busy. cost: shown in Settings.
SERVICES = {
    "plan": {"name": "Claude plan", "short": "Claude", "key": "CLAUDE_CODE_OAUTH_TOKEN", "models": "haiku", "get_key": "https://code.claude.com/docs/en/authentication",
             "cost": "Uses your Claude plan, with no extra bill. Run claude setup-token on any computer and paste the token here."},
    "gemini": {"name": "Gemini", "short": "Gemini", "key": "GEMINI_API_KEY", "models": "gemini-flash-latest,gemini-flash-lite-latest",
               "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "get_key": "https://aistudio.google.com/apikey",
               "cost": "Free only if billing is off for the key's project. Google may use what you send on the free plan, including your profile.",
               "extra": {"max_tokens": 16000, "reasoning_effort": "low"}},
    "openai": {"name": "OpenAI", "short": "OpenAI", "key": "OPENAI_API_KEY", "models": "gpt-6-luna",
               "url": "https://api.openai.com/v1/chat/completions", "get_key": "https://platform.openai.com/api-keys",
               "cost": "Costs money for each use.", "extra": {"max_completion_tokens": 16000}},
    "claude_api": {"name": "Claude API", "short": "Claude", "key": "CLAUDE_API_KEY", "models": "claude-haiku-5-5",
               "url": "https://api.anthropic.com/v1/chat/completions", "get_key": "https://platform.claude.com/keys/api-keys",
               "cost": "Costs money for each use, on top of any Claude plan.", "extra": {"max_tokens": 16000}},
    "openrouter": {"name": "OpenRouter", "short": "OpenRouter", "key": "OPENROUTER_API_KEY", "models": "google/gemini-3.5-flash-lite",
                   "url": "https://openrouter.ai/api/v1/chat/completions", "get_key": "https://openrouter.ai/settings/keys",
                   "cost": "Most models cost money for each use.",
                   # only use hosts that support the JSON schema and don't keep the data for training
                   "extra": {"max_tokens": 16000, "provider": {"require_parameters": True, "data_collection": "deny"}}},
}
used = {"requests": 0, "read": 0, "written": 0}  # tokens since the app started


class Busy(Exception):
    """Limit reached or service overloaded: stop, and try again on the next run."""


def service():
    chosen = keys.get("AI_SERVICE")
    return chosen if chosen in SERVICES else "plan"


def name():
    return SERVICES[service()]["short"]


def models(chosen):
    """The models chosen in Settings, or the default, as comma-separated text."""
    return keys.get(f"{chosen.upper()}_MODEL") or (os.environ.get("CLAUDE_MODEL") if chosen == "plan" else "") or SERVICES[chosen]["models"]


def split(text):
    return [m.strip() for m in text.split(",") if m.strip()]


def ready():
    if service() != "plan":
        return bool(keys.get(SERVICES[service()]["key"]))
    return bool(_program() and (keys.get("CLAUDE_CODE_OAUTH_TOKEN") or Path.home().joinpath(".claude/.credentials.json").exists()))


def ask(prompt, text, schema):
    """Instructions, text to work on, JSON schema -> (answer as a dict, model name)."""
    chosen, busy = service(), None
    for model in split(models(chosen)):
        try:
            return ask_with(chosen, model, keys.get(SERVICES[chosen]["key"]), prompt, text, schema)
        except Busy as e:
            busy = e
    raise busy


def ask_with(chosen, model, key, prompt, text, schema):
    return (_plan if chosen == "plan" else _api)(chosen, model, key, prompt, text, schema)


def _program():
    """Claude Code from the claude-agent-sdk package (Docker), or the one installed on this computer."""
    try:
        import claude_agent_sdk
        found = Path(claude_agent_sdk.__file__).parent / "_bundled" / "claude"
        if found.exists():
            return str(found)
    except ImportError:
        pass
    return shutil.which("claude")


def _plan(chosen, model, key, prompt, text, schema):
    """Claude Code on the owner's plan."""
    private = ("ANTHROPIC_", "CLAUDE", "ADZUNA", *(s["key"] for s in SERVICES.values()))
    env = {k: v for k, v in os.environ.items() if not k.startswith(private)}
    if key:  # an API key would be billed, so only the plan login is passed on
        env["CLAUDE_CODE_OAUTH_TOKEN"] = key
    command = [_program(), "-p", "--safe-mode", "--tools", "", "--strict-mcp-config",  # no files, commands or connectors
               "--no-session-persistence", "--model", model, "--effort", "medium", "--output-format", "json",
               "--system-prompt", prompt, "--json-schema", json.dumps(schema)]
    with tempfile.TemporaryDirectory() as empty:
        try:
            done = subprocess.run(command, input=text, env=env, cwd=empty, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:  # its own message holds the whole prompt, so it must not reach the log
            raise Busy("no answer in 10 minutes") from None
    try:
        reply = json.loads(done.stdout)
    except ValueError:
        raise RuntimeError(f"Claude gave no usable answer: {(done.stderr or done.stdout).strip()[:200]}") from None
    used["requests"] += 1
    for m in (reply.get("modelUsage") or {}).values():
        used["read"] += sum(m.get(k, 0) for k in ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens"))
        used["written"] += m.get("outputTokens", 0)
    if reply.get("is_error"):
        why, code = str(reply.get("result") or reply.get("subtype"))[:200], reply.get("api_error_status")
        if code in (401, 403):
            raise RuntimeError("Claude refused the login. Run claude setup-token again and save the new token in Settings")
        if code in (429, 500, 502, 503, 529) or "limit" in why.lower():
            raise Busy(why)
        raise RuntimeError(f"Claude: {why}")
    if not isinstance(reply.get("structured_output"), dict):
        raise RuntimeError("Claude's answer wasn't in the right format")
    return reply["structured_output"], next(iter(reply.get("modelUsage") or {}), model)


def _open(schema):
    """The schema without additionalProperties, which Gemini may refuse."""
    if isinstance(schema, dict):
        return {k: _open(v) for k, v in schema.items() if k != "additionalProperties"}
    return [_open(v) for v in schema] if isinstance(schema, list) else schema


def _api(chosen, model, key, prompt, text, schema):
    """Any service that takes an OpenAI style request."""
    s = SERVICES[chosen]
    shape = {"name": "answer", "schema": _open(schema)} if chosen == "gemini" else {"name": "answer", "strict": True, "schema": schema}
    body = {"model": model, "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
            "response_format": {"type": "json_schema", "json_schema": shape}} | s["extra"]
    request = urllib.request.Request(s["url"], data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}", "User-Agent": "job-search/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=300) as r:
            reply = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):  # the reply can repeat part of the key, so don't pass it on
            raise RuntimeError(f"{s['name']} refused the key ({e.code})") from None
        why = " ".join(e.read().decode(errors="replace").replace(key, "[key]").split())[:200]
        raise (Busy if e.code in (429, 500, 502, 503, 529) else RuntimeError)(f"{model} {e.code}: {why}") from None
    except OSError:
        raise Busy("no connection, or no answer in 5 minutes") from None
    except ValueError:
        raise RuntimeError(f"{s['name']} gave no usable answer") from None
    count = reply.get("usage") or {}
    used["requests"] += 1
    used["read"] += count.get("prompt_tokens") or 0
    used["written"] += count.get("completion_tokens") or 0
    if not reply.get("choices"):  # OpenRouter can report an error inside a normal reply
        raise RuntimeError(f"{model}: {str(reply.get('error') or 'no answer')[:200]}")
    choice = reply["choices"][0]
    if choice.get("finish_reason") == "length":
        raise RuntimeError(f"{model}'s answer was cut off")
    try:
        answer = json.loads(choice["message"]["content"])
    except (KeyError, TypeError, ValueError):
        answer = None
    if not isinstance(answer, dict):
        raise RuntimeError(f"{model}'s answer wasn't in the right format")
    return answer, reply.get("model") or model
