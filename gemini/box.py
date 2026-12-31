"""Runs Google's own Antigravity program (agy), for Gemini on the owner's Google AI plan. It has its own container, as job ads are untrusted text:
it can't see the app's files or reach the app, and only swaps files with it in WORK. The program gets no tools: see AGENT and check().
The app writes <id>.ask, this answers in <id>.answer, and "alive" shows that it's running. One at a time, to go easy on the plan.
If a new version of the program fails check(), Gemini stops working until this file is fixed. That is on purpose: don't skip the check.
    python /box/box.py login    get the program and sign in, or change accounts"""
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

WORK, HOME = Path("/work"), Path("/root")
AGY = HOME / ".local/bin/agy"
STATE = WORK / "state.json"  # {model, label, account} once signed in
BEST = ("gemini-4-neon-medium", "gemini-4-carbon-medium", "gemini-helium-medium", "gemini-4-hydrogen-medium")  # the first one the account can use
# excludeDefaultComponents without a tools list leaves out every tool that can do something. The deny rules are a second lock
AGENT = "---\nname: job-app\ndescription: Answers from the text it is given\nmainAgent: true\nsubagent: false\nexcludeDefaultComponents: true\ncommandExecutionPolicy: off\n---\n"
SETTINGS = {"toolPermission": "strict", "useG1Credits": False,  # never spends paid credits
            "permissions": {"deny": [f"{name}(*)" for name in ("read_file", "write_file", "read_url", "execute_url", "command", "mcp")]}}
HARMLESS = {"manage_task"}  # it always gets this one, which only lists its own background tasks
LIMIT, LOGIN = re.compile(r"quota|limit|exhaust|overload|capacity|unavailable|\b(429|500|503)\b", re.I), re.compile(r"sign(ed)? in|unauthenticated|\b401\b", re.I)


class Failed(Exception):
    """kind: limit, login, unsafe or other."""

    def __init__(self, kind, why):
        super().__init__(why)
        self.kind = kind


def prepare(home, prompt, **more):
    for path, text in ((home / ".gemini/config/agents/job-app.md", AGENT + prompt), (home / ".gemini/antigravity-cli/settings.json", json.dumps(SETTINGS | more))):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def agy(*args, **kw):
    return subprocess.run([AGY, *args], capture_output=True, text=True, timeout=60, **kw)


def ask(prompt, text, model, home=HOME, env=None, cancel=None):
    """-> the last message of one run: {response, usage}. cancel: a file that ends it once it exists."""
    prepare(home, prompt, **({"modelProvider": "gemini"} if env else {}))
    with tempfile.TemporaryDirectory() as empty:
        run = subprocess.Popen([AGY, "--agent", "job-app", "--model", model, "--input-format", "stream-json", "--output-format", "stream-json", "--sandbox", "--disable-slash-commands"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd=empty, env={"HOME": str(home), "PATH": os.environ["PATH"]} | (env or {}))
        timer = threading.Timer(540, run.kill)
        timer.start()

        def watch():
            while run.poll() is None:
                if cancel.exists():
                    return run.kill()
                time.sleep(.5)
        if cancel:
            threading.Thread(target=watch, daemon=True).start()
        result, talk = None, ""
        try:
            run.stdin.write(json.dumps({"event": "user", "message": {"content": text}}) + "\n")
            run.stdin.close()
            for line in run.stdout:
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                talk = talk or m.get("conversation_id") or ""
                # "init" lists every tool the program has, not those the AI gets, so it can't be used for this. check() looks at what is really offered
                if (m.get("step_update") or {}).get("step_type") == "tool":
                    raise Failed("unsafe", "it tried to use a tool")
                if m.get("event") == "result":
                    result = m["result"]
        except BrokenPipeError:
            pass
        finally:
            timer.cancel()
            run.kill()
            run.wait()
            forget(home, talk)
    if not result:
        raise Failed("limit", "no answer")
    if result.get("status") != "SUCCESS":
        why = str(result.get("error"))[:200]
        raise Failed("login" if LOGIN.search(why) else "limit" if LIMIT.search(why) else "other", why)
    return result


def forget(home, talk):
    """The program keeps each conversation, which has the owner's resume in it."""
    base = home / ".gemini/antigravity-cli"
    for path in [*base.glob("conversation_summaries.db*"), *base.glob("log/*"), *(base.rglob(f"*{talk}*") if talk else ())]:
        subprocess.run(["rm", "-rf", str(path)])


def check():
    """Prove that this version of the program offers the AI no tools, and refuses one it's asked for. It talks to a stand-in for Google here, so nothing is sent and no plan is used."""
    seen, asked = [], []

    class Google(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            tools = body.get("tools", [])
            seen.append({f["name"] for t in tools for f in t.get("functionDeclarations", [])} | {k for t in tools for k in t if k != "functionDeclarations"})
            part = {"text": "ok"} if asked else {"functionCall": {"name": "run_command", "args": {"CommandLine": "touch /tmp/tool-ran", "Cwd": "/tmp"}}}
            asked.append(1)
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b"data: " + json.dumps({"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}]}).encode() + b"\n\n")

    server = http.server.HTTPServer(("127.0.0.1", 0), Google)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ran = Path("/tmp/tool-ran")
    ran.unlink(missing_ok=True)
    try:
        with tempfile.TemporaryDirectory() as home:
            ask("Say ok.", "ok", BEST[0], Path(home), {"GEMINI_API_KEY": "none", "GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{server.server_port}"})
    except Failed as e:
        if e.kind != "unsafe":  # that is ask() stopping it at the command, as it should
            raise
    finally:
        server.shutdown()
    if not seen or set().union(*seen) - HARMLESS or ran.exists():
        STATE.unlink(missing_ok=True)
        raise Failed("unsafe", "Google's program changed, and the app can't be sure it does nothing on its own")


checked = ""  # the version that passed


def safe():
    global checked
    version = agy("--version").stdout.strip()
    if version != checked:
        check()
        checked = version


def connect():
    """Find the best model this account can use."""
    status = agy("login", "--status") if AGY.exists() else None
    if not status or status.returncode:
        STATE.unlink(missing_ok=True)
        raise Failed("login", "not signed in")
    safe()
    # the list also has models the plan doesn't include, so each is tried with a tiny question until one answers
    found = dict(line.split("\t", 1) for line in agy("models").stdout.splitlines() if "\t" in line)
    why = Failed("other", "no Gemini model works with this account")
    for model in [m for m in BEST if m in found] or [m for m in found if m.startswith("gemini")][:3]:
        try:
            ask("Say ok.", "ok", model)
        except Failed as e:
            if e.kind in ("unsafe", "login"):
                raise
            why = e
            continue
        account = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", status.stdout + status.stderr)  # only shown in Settings, if the program says it
        state = {"model": model, "label": found[model].strip(), "account": account[0] if account else ""}
        STATE.write_text(json.dumps(state))
        return state
    raise why


def usage():
    try:
        return json.loads(agy("usage", "--json").stdout)
    except (ValueError, subprocess.TimeoutExpired):
        return None


def do(job, cancel=None):
    if job["kind"] == "connect":
        return connect()
    if job["kind"] == "logout":
        STATE.unlink(missing_ok=True)
        if AGY.exists():
            agy("logout")
        return {}
    safe()
    return ask(job["prompt"], job["text"], job["model"], cancel=cancel) | {"left": usage()}


def serve():
    def alive():
        while True:
            (WORK / "alive").touch()
            time.sleep(5)

    threading.Thread(target=alive, daemon=True).start()
    while True:
        for path in sorted(WORK.glob("*.ask"), key=lambda p: p.stat().st_mtime if p.exists() else 0):
            try:
                job = json.loads(path.read_text())
                path.unlink()
            except (OSError, ValueError):
                continue
            try:
                answer = do(job, path.with_suffix(".cancel"))
            except Failed as e:
                answer = {"error": str(e), "kind": e.kind}
                if e.kind == "login":
                    STATE.unlink(missing_ok=True)
            except Exception as e:
                answer = {"error": type(e).__name__, "kind": "other"}
            part = path.with_suffix(".part")
            part.write_text(json.dumps(answer))
            part.rename(path.with_suffix(".answer"))
        for old in [*WORK.glob("*.answer"), *WORK.glob("*.cancel")]:  # the app stopped waiting for it
            if time.time() - old.stat().st_mtime > 60:
                old.unlink(missing_ok=True)
        time.sleep(0.3)


def install():
    if not AGY.exists():
        print("Getting Google's Antigravity program. This takes a few minutes.")
        subprocess.run("apt-get update -qq && apt-get install -y -qq curl ca-certificates && curl -fsSL https://antigravity.google/cli/install.sh | bash", shell=True, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    check()


if __name__ == "__main__":
    if sys.argv[1:] == ["install"]:
        install()
        print("Installed, and it can't use any tools.")
    elif sys.argv[1:] == ["login"]:
        try:
            install()
            prepare(HOME, "Say ok.")
            subprocess.run([AGY, "login", "--no-browser"], check=True)
            print(f"Signed in. The app can use {connect()['label']}. Now pick Gemini in Settings, AI provider.")
        except Failed as e:
            sys.exit(f"It didn't work: {e}")
        except subprocess.CalledProcessError:
            sys.exit("It didn't work. Try again")
    else:
        serve()
