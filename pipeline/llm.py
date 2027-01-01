"""The only file that knows which AI is used. The rest asks for an answer with ask(), and shows what about() says.
To add another AI, write a class like Claude and add it to PROVIDERS. It says its name, its models, whether it's ready and what a request used.

Which AI does what:
- The AI in use, provider(), is Claude or Gemini on the owner's own plan. It gets the resume, preferences and messages, and does all the matching and writing.
- The free Gemini API key is a helper for either one. It only reads job ads, as Google may use what a free key gets: judge._two_steps().
- Indeed's search only works with Claude, so it's off when Gemini is in use: daily.connectors().
If the key fails once while matching, the AI in use reads those ads too, in the same request as the match. The next match tries the key first again.
If the AI in use is at a limit, it raises Busy and the jobs wait. The key never takes over its part, as it must not get the resume.
"""
import json
import os
import random
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

from pipeline import db

MODEL = os.environ.get("CLAUDE_MODEL") or "haiku"  # until the owner picks one
# goes in instructions between what stays the same and what changes. Claude Code keeps each side for an hour, and a kept side costs a tenth to send again, so put what changes last
CUT = "\n__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__\n"
EASY = set()  # answers that need little thinking, by schema. Thinking is most of what the AI writes
used = {"requests": 0, "read": 0, "written": 0}  # tokens since the app started
HIGH = 0.8  # with this much of a limit used, the app leaves the rest for the owner
last = threading.local()  # what the last request in this thread used, until note() saves it. stop: see stopped()


def easy(schema):
    """Marks a simple step, so it's asked for with low effort. Never for matching, letters or resumes."""
    EASY.add(id(schema))
    return schema


class Busy(Exception):
    """Plan limit reached or service overloaded: stop, and try again on the next run. who: the AI, if it isn't the one in use."""

    def __init__(self, why="", who=""):
        super().__init__(why)
        self.who = who


class Overloaded(Busy):
    """The service has too many users right now. Not the owner's limit, so trying again soon is fine and uses nothing up."""


def problem(e):
    """What a Busy means, for the owner."""
    return f"{GEMINI.helper if e.who == GEMINI.helper else 'The AI'} is busy or at its limit ({e})"


class Cancelled(Exception):
    """The owner cancelled what this request was for."""


def stopped():
    """Whether the request in this thread should end now: last.stop is an Event that whoever asked can set. By thread, so cancelling a match never ends a chat message."""
    return bool((event := getattr(last, "stop", None)) and event.is_set())


def _run(command, text, timeout, **more):
    """subprocess.run(), but it's killed as soon as stopped()."""
    if not getattr(last, "stop", None):
        return subprocess.run(command, input=text, capture_output=True, text=True, timeout=timeout, **more)
    until = time.time() + timeout
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True, **more) as p:
        while True:
            try:
                out, err = p.communicate(text, timeout=.5)
                return subprocess.CompletedProcess(command, p.returncode, out, err)
            except subprocess.TimeoutExpired:
                text = None  # already given to it
                if not (cancelled := stopped()) and time.time() < until:
                    continue
            os.killpg(p.pid, signal.SIGKILL)  # with anything it started
            p.communicate()
            raise Cancelled if cancelled else subprocess.TimeoutExpired(command[:1], timeout)


def _leave(work):
    """work(), a web request, but not waited for any longer once stopped(). It can't be taken back, so its answer is ignored."""
    if not getattr(last, "stop", None):
        return work()
    got = {}

    def go():
        try:
            got["answer"] = work()
        except BaseException as e:
            got["error"] = e
    (thread := threading.Thread(target=go, daemon=True)).start()
    while thread.is_alive():
        thread.join(.5)
        if stopped():
            raise Cancelled
    if "error" in got:
        raise got["error"]
    return got["answer"]


RETRY = (5, 15, 30, 60, 120)  # seconds between tries, about 4 minutes in all. Google asks for growing waits. Not for matching, where the AI in use takes over at once
ONCE = 120  # seconds to wait for an answer when it's only asked once


def _patiently(work):
    """work(), tried again by itself while the service is overloaded. Cancelling or Stop ends the wait."""
    for seconds in (*RETRY, 0):
        try:
            return work()
        except Overloaded:
            if not seconds:
                raise
        until = time.time() + seconds + random.random() * 2
        while time.time() < until:
            if stopped():
                raise Cancelled
            time.sleep(.5)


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


def _messages(output):
    """Claude Code's output, one JSON message on each line. Anything else is left out."""
    for line in output.splitlines():
        try:
            if isinstance(m := json.loads(line), dict):
                yield m
        except ValueError:
            pass


class Claude:
    """Claude Code, on the owner's Claude plan. Never the paid API."""
    name, plan = "Claude", "Claude plan"
    models = {"haiku": "Haiku", "sonnet": "Sonnet", "opus": "Opus"}  # from the least of the plan used to the most
    privacy = "https://privacy.claude.com/en/"  # what its maker does with what it gets
    fix = "Add a token in Settings, AI provider"  # what to do if it has no login
    limits = True  # it says how much of the plan is used
    past = {"haiku": {"batch": 3000, "emails": 26000, "indeed": 44000}}  # tokens seen in real runs, until the app has recorded its own

    def program(self):
        return _program()

    def ready(self):
        return bool(_program() and (os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or Path.home().joinpath(".claude/.credentials.json").exists()))

    def keep_limits(self, output):
        """Save how much of the plan is used, which comes with every answer. Each window is counted apart."""
        names, found = {"five_hour": "5-hour limit", "seven_day": "Weekly limit"}, {}
        for m in _messages(output):
            if m.get("type") == "rate_limit_event":
                for key, w in ((m.get("rate_limit_info") or {}).get("unifiedWindows") or {}).items():
                    if key in names and isinstance(w, dict) and isinstance(w.get("utilization"), (int, float)):
                        found[names[key]] = {"name": names[key], "used": w["utilization"], "resets": w.get("resetsAt")}
        if found:
            db.set_event(f"limits {self.name}", json.dumps(list(found.values())))

    def ask(self, prompt, text, schema, model):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE")) and "ADZUNA" not in k}
        if token := os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):  # an API key would be billed, so only the plan login is passed on
            env["CLAUDE_CODE_OAUTH_TOKEN"] = token
        command = [_program(), "-p", "--safe-mode", "--tools", "", "--strict-mcp-config",  # no files, commands or connectors
                   "--no-session-persistence", "--model", model, "--effort", "low" if id(schema) in EASY else "medium", "--output-format", "stream-json", "--verbose",  # stream-json also says how much of the plan is used
                   "--system-prompt", prompt, "--json-schema", json.dumps(schema)]
        with tempfile.TemporaryDirectory() as empty:
            try:
                done = _run(command, text, 600, env=env, cwd=empty)
            except subprocess.TimeoutExpired:  # its own message holds the whole prompt, so it must not reach the log
                raise Busy("no answer in 10 minutes") from None
        self.keep_limits(done.stdout)
        reply = next((m for m in _messages(done.stdout) if m.get("type") == "result"), None)
        if not reply:
            raise RuntimeError(f"The AI gave no usable answer: {done.stderr.strip()[:200] or "nothing came back"}")
        each = (reply.get("modelUsage") or {}).values()
        count(model, sum(m.get(k, 0) for m in each for k in ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens")), sum(m.get("outputTokens", 0) for m in each))
        if reply.get("is_error"):
            why, code = str(reply.get("result") or reply.get("subtype"))[:200], reply.get("api_error_status")
            if code in (401, 403):
                raise RuntimeError("Claude refused the login. Get a new token in Settings, AI provider")
            if code in (429, 500, 502, 503, 529) or "limit" in why.lower():
                raise Busy(why)
            raise RuntimeError(f"Claude: {why}")
        if not isinstance(reply.get("structured_output"), dict):
            raise RuntimeError("Claude's answer wasn't in the right format")
        return reply["structured_output"], next(iter(reply.get("modelUsage") or {}), model)


def _fits(value, schema):
    """Whether an answer has the shape that was asked for."""
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "number": (int, float), "null": type(None)}
    allowed = schema.get("type", [])
    if allowed and not any(isinstance(value, kinds[k]) and not (isinstance(value, bool) and k in ("integer", "number")) for k in ([allowed] if isinstance(allowed, str) else allowed)):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, dict):
        return all(k in value for k in schema.get("required", [])) and all(_fits(value[k], s) for k, s in schema.get("properties", {}).items() if k in value)
    return not isinstance(value, list) or all(_fits(v, schema.get("items", {})) for v in value)


class Gemini:
    """Google's Gemini, which does two separate jobs. Neither has tools, as ads are untrusted text.
    As the AI in use: on the owner's Google AI plan, through Google's own program in its own container (gemini/box.py). The app never sees that login.
    With a free API key, as a helper for whichever AI is in use: it only reads public job ads, see split().
    Google may use what it gets, and people may read it: https://ai.google.dev/gemini-api/terms and https://antigravity.google/terms"""
    name, model = "Gemini", "gemini-helium"  # the key's model: free on a key whose project has no billing
    helper = "The Gemini API key"  # what messages about the key call it
    fix = "Sign in with Google in Settings, AI provider"
    past = {}
    url = "https://generativelanguage.googleapis.com/v1beta"
    key = ""  # set by onboarding.py. Never in the environment, as the other AI's program gets a copy of that
    box = Path("/gemini")  # what it swaps with gemini/box.py

    def google(self):
        """{model, label} once signed in with Google, or None."""
        try:
            return json.loads((self.box / "state.json").read_text())
        except (OSError, ValueError):
            return None

    @property
    def models(self):
        signed = self.google()
        return {signed["model"]: signed["label"]} if signed else {self.model: "Gemini"}

    @property
    def plan(self):
        return "Google AI plan"

    @property
    def privacy(self):
        return "https://antigravity.google/terms"

    @property
    def limits(self):
        return bool(self.google())

    def program(self):
        return True

    def ready(self):
        return bool(self.google())

    def ask_box(self, kind, wait=600, **job):
        """Have Google's program do something, and wait for it. It does one at a time."""
        try:
            if time.time() - (self.box / "alive").stat().st_mtime > 60:
                raise OSError
        except OSError:
            raise Busy("its program isn't running. Start it with docker compose -f compose.dev.yml up -d", self.name) from None
        name, until = uuid.uuid4().hex, time.time() + wait
        asked, answer = self.box / f"{name}.ask", self.box / f"{name}.answer"
        # written under another name first, so the box never reads half a file
        (part := self.box / f"{name}.part").write_text(json.dumps(job | {"kind": kind}))
        part.rename(asked)
        while not answer.exists():
            if stopped():
                (self.box / f"{name}.cancel").touch()  # the box ends it if it has begun
                asked.unlink(missing_ok=True)
                raise Cancelled
            if time.time() > until:
                asked.unlink(missing_ok=True)
                raise Busy(f"no answer in {wait // 60} minutes", self.name)
            time.sleep(0.3)
        reply = json.loads(answer.read_text())
        answer.unlink()
        if "error" not in reply:
            return reply
        if reply["kind"] == "limit":
            raise Busy(reply["error"], self.name)
        raise RuntimeError("Gemini isn't signed in. Sign in again in Settings, AI provider" if reply["kind"] == "login" else f"Gemini: {reply['error']}")

    def keep_limits(self, left):
        """Save how much of the plan is used. The shape of Google's list is a guess until someone has signed in: what isn't recognised is left out."""
        found = {}

        def look(part, about=""):
            if isinstance(part, list):
                for p in part:
                    look(p, about)
            elif isinstance(part, dict):
                about += " " + " ".join(f"{k} {v}" for k, v in part.items() if isinstance(v, str)).lower()
                free = next((part[k] for k in ("remaining_fraction", "remainingFraction") if isinstance(part.get(k), (int, float))), None)
                name = "Weekly limit" if "week" in about else "5-hour limit" if re.search(r"\b(5|five)[ -]?h", about) else ""
                if free is not None and name and ("gemini" in about or "claude" not in about):
                    try:
                        resets = datetime.fromisoformat(part.get("reset_time") or part.get("resetTime")).timestamp()
                    except (TypeError, ValueError):
                        resets = None
                    if name not in found or 1 - free > found[name]["used"]:
                        found[name] = {"name": name, "used": min(1, max(0, 1 - free)), "resets": resets}
                for v in part.values():
                    look(v, about)

        look(left)
        if found:
            db.set_event(f"limits {self.name}", json.dumps(list(found.values())))

    def call(self, path, body=None, timeout=600):
        request = urllib.request.Request(f"{self.url}/{path}", json.dumps(body).encode() if body else None, {"x-goog-api-key": self.key, "Content-Type": "application/json", "Api-Revision": "2026-05-20"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as reply:
                return json.loads(reply.read())
        except urllib.error.HTTPError as e:  # its body isn't shown or logged
            if e.code in (400, 401, 403):
                raise RuntimeError("Gemini refused the key or the request. Test it in Settings, Gemini API key") from None
            if e.code in (500, 502, 503, 504):
                raise Overloaded(f"error {e.code}", self.helper) from None
            raise Busy("limit reached" if e.code == 429 else f"error {e.code}", self.helper) from None
        except (OSError, ValueError):
            raise Busy("no answer", self.helper) from None

    def ask(self, prompt, text, schema, model=None, once=False):
        """once: fail at the first problem, for matching. model: only given when it's the AI in use, by ask() below. Without it, the key is used, and the tokens aren't counted, as they aren't from the plan of the AI in use."""
        prompt = prompt.replace(CUT, "\n")  # only Claude Code knows it
        if model:
            if not (signed := self.google()):
                raise RuntimeError(f"Gemini has no login. {self.fix}")
            reply = self.ask_box("ask", prompt=f"{prompt}\n\nAnswer with JSON only, with no other text, in this shape:\n{json.dumps(schema)}", text=text, model=signed["model"])
            spent = reply.get("usage") or {}
            count(signed["model"], spent.get("input_tokens") or 0, (spent.get("output_tokens") or 0) + (spent.get("thinking_tokens") or 0))
            self.keep_limits(reply.get("left"))
            try:
                answer = json.loads(re.sub(r"^```\w*|```$", "", reply["response"].strip()))
            except (KeyError, ValueError):
                answer = None
            # the program has no tools, so the shape was only asked for in words and has to be checked here. The API below enforces it itself
            if not _fits(answer, schema):
                raise Busy("its answer wasn't in the right format", self.name)
            return answer, signed["model"]
        if not self.key:
            raise RuntimeError("Add a Gemini API key in Settings first")
        return logged(self.helper, self.model, lambda: self._ask_key(prompt, text, schema, once))

    def _ask_key(self, prompt, text, schema, once):
        reply = (lambda work: work() if once else _patiently(work))(lambda: _leave(lambda: self.call("interactions", {"model": self.model, "store": False, "system_instruction": prompt, "input": text, "generation_config": {"thinking_level": "low"},
                                           "response_format": {"type": "text", "mime_type": "application/json", "schema": schema}}, ONCE if once else 600)))
        last.spent = (reply.get("usage") or {}).get("total_tokens")  # only for the log
        try:
            return json.loads("".join(part["text"] for step in reply["steps"] if step["type"] == "model_output" for part in step["content"] if part["type"] == "text")), self.model
        except (KeyError, TypeError, ValueError):
            raise Busy("its answer wasn't in the right format", self.helper) from None

    def test(self, key):
        """Whether a key works: one request that uses no tokens."""
        trial = Gemini()
        trial.key = key
        try:
            trial.call(f"models/{self.model}")
            return "ok", "Working"
        except RuntimeError:
            return "refused", "Google refused that key"
        except Busy as e:
            return "untested", f"Gemini can't be reached ({e})"


CLAUDE, GEMINI = Claude(), Gemini()
PROVIDERS = [CLAUDE, GEMINI]  # the first is used until the owner picks another one's model


def model():
    picked = db.event("model")
    if picked and owner_of(picked["note"]) is GEMINI:  # which one it is depends on how it's connected
        return next(iter(GEMINI.models))
    return picked["note"] if picked and any(picked["note"] in p.models for p in PROVIDERS) else MODEL


def owner_of(name):
    """The provider that has this model."""
    # by its start, as Gemini's model depends on the account. If the owner has signed out, a saved one must not count as Claude's
    if name.startswith("gemini-") and GEMINI in PROVIDERS:
        return GEMINI
    return next((p for p in PROVIDERS if name in p.models), PROVIDERS[0])


def provider():
    return owner_of(model())


def name():
    return provider().name


def split():
    """Whether the free Gemini key reads the ads, for the AI in use to do the rest."""
    return bool(GEMINI.key)


def models():
    """{model: name} for the menu by the message box: those of each provider that is ready, and of the one in use. Gemini is only picked in Settings, which says what it means for privacy."""
    return {m: label for p in PROVIDERS if p is provider() or p.ready() and p is not GEMINI for m, label in p.models.items()}


def _last_model(p):
    """The model to go back to when the owner picks this provider again."""
    last = model() if p is provider() else (db.event(f"model {p.name}") or {}).get("note")
    return last if last in p.models else next(iter(p.models))


def each():
    """Every AI the app can use, for the setup and the model menu."""
    return [{"name": p.name, "plan": p.plan, "privacy": p.privacy, "ready": p.ready(), "installed": bool(p.program()), "model": _last_model(p)} for p in PROVIDERS]


def choose(name):
    db.set_event(f"model {provider().name}", model())
    db.set_event("model", name)


def ready():
    return provider().ready()


def no_login():
    return f"{name()} has no login. {provider().fix}"


def purpose(what, items=1):
    """What the next request in this thread is for, and how many things are in it, for the log."""
    last.what = what, items


def logged(who, model, work):
    """work(), one request to an AI, with a line in the log about how it went. Never log what was sent or answered."""
    (what, items), last.what = getattr(last, "what", None) or ("other", 1), None
    last.spent, began, how, error = None, time.time(), "worked", None
    try:
        if not (answer := work()):
            how = "no answer"
        return answer
    except Cancelled:
        how = "cancelled"
        raise
    except Exception as e:
        how, error = "failed", e
        raise
    finally:
        tokens = f"{last.spent:,} tokens" if last.spent else "tokens unknown"
        db.add_log(db.job.get(), "ai", f"{who}, {model}: {what}, {items} item(s), {tokens}, {time.time() - began:.0f} s, {how}", error)


def ask(prompt, text, schema):
    """Instructions, text to work on, JSON schema -> (answer as a dict, model name). Call purpose() first."""
    chosen = model()
    p = owner_of(chosen)
    return logged(p.name, chosen, lambda: p.ask(prompt, text, schema, chosen))


def count(model, read, written):
    """Every provider calls this once for each answer, with its tokens."""
    used["requests"] += 1
    used["read"] += read
    used["written"] += written
    last.request = (model, read + written)
    last.spent = read + written


def note(action, jobs=1):
    """Remember what the last request in this thread used, for the button that does this. jobs: how many it did at once."""
    model, tokens = getattr(last, "request", None) or ("", 0)
    last.request = None
    record(model, action, round(tokens / jobs))


def record(model, action, tokens):
    if tokens:
        db.set_event(f"tokens {owner_of(model).name} {model} {action}", str(tokens))


def uses(provider, model):
    """{action: tokens} as last recorded with this model."""
    start = f"tokens {provider.name} {model} "
    return provider.past.get(model, {}) | {e["name"].removeprefix(start): int(e["note"]) for e in db.run("SELECT name, note FROM events WHERE substr(name, 1, ?) = ?", (len(start), start))}


def high(p):
    """"weekly limit is 85% used" if a limit of this provider is nearly used up, or "". As of its last answer, and not if it has reset since."""
    saved = db.event(f"limits {p.name}")
    return next((f"{w['name'].lower()} is {w['used']:.0%} used" for w in json.loads(saved["note"]) if w["used"] >= HIGH and (w["resets"] or saved["time"] + 5 * 3600) > time.time()), "") if saved else ""


def about():
    """What the dashboard shows about the AI in use. limits: how much of the plan was used at that time, or None if not known yet."""
    p = provider()
    saved = db.event(f"limits {p.name}")
    return {"name": p.name, "plan": p.plan, "uses": uses(p, model()), "has_limits": p.limits, "limits": saved and {"at": saved["time"], "each": json.loads(saved["note"])}}
