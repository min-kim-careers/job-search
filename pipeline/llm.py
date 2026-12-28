"""The only file that knows which AI is used. ask() runs Claude Code on your Claude plan (no API key).
To use another AI, write another ask() with the same inputs and answer."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

MODEL = os.environ.get("CLAUDE_MODEL") or "haiku"


used = {"requests": 0, "read": 0, "written": 0}  # tokens since the app started


class Busy(Exception):
    """Plan limit reached or service overloaded: stop, and try again on the next run."""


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


def ready():
    return bool(_program() and (os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or Path.home().joinpath(".claude/.credentials.json").exists()))


def ask(prompt, text, schema):
    """Instructions, text to work on, JSON schema -> (answer as a dict, model name)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE")) and "ADZUNA" not in k}
    if token := os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):  # an API key would be billed, so only the plan login is passed on
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    command = [_program(), "-p", "--safe-mode", "--tools", "", "--strict-mcp-config",  # no files, commands or connectors
               "--no-session-persistence", "--model", MODEL, "--effort", "medium", "--output-format", "json",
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
            raise RuntimeError("Claude refused the login. Run claude setup-token again and update .env")
        if code in (429, 500, 502, 503, 529) or "limit" in why.lower():
            raise Busy(why)
        raise RuntimeError(f"Claude: {why}")
    if not isinstance(reply.get("structured_output"), dict):
        raise RuntimeError("Claude's answer wasn't in the right format")
    return reply["structured_output"], next(iter(reply.get("modelUsage") or {}), MODEL)
