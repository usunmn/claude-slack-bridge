# /// script
# requires-python = ">=3.10"
# dependencies = ["slack_bolt>=1.21"]
# ///
"""claude-slack-bridge: talk to Claude Code from Slack.

One Slack bot, many projects: each channel is mapped to a project folder in
config.json. Mention the bot to start a conversation; inside that thread it
keeps replying without a mention. One Slack thread = one Claude Code session
(resumed with `claude --resume`).

Run:  uv run bridge.py            (or: pip install slack_bolt && python bridge.py)
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

HOME = Path(__file__).resolve().parent
CONFIG_FILE = Path(os.environ.get("BRIDGE_CONFIG", HOME / "config.json"))
if not CONFIG_FILE.exists():
    raise SystemExit(f"Config not found: {CONFIG_FILE} (copy config.example.json to config.json)")
CONFIG = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

DATA_DIR = Path(CONFIG.get("data_dir") or HOME)
DATA_DIR.mkdir(parents=True, exist_ok=True)
THREADS_FILE = DATA_DIR / "threads.json"
LOG_DIR = DATA_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(LOG_DIR / "bridge.log", encoding="utf-8"), logging.StreamHandler()],
)
log = logging.getLogger("bridge")


def env(name: str) -> str:
    """Read an environment variable. On Windows, also check the user's registry
    environment so a freshly set variable works without logging out."""
    value = os.environ.get(name)
    if not value and os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                value = winreg.QueryValueEx(key, name)[0]
        except OSError:
            value = None
    if not value:
        raise SystemExit(f"Environment variable {name} is not set")
    return value


BOT_NAME = CONFIG.get("bot_name", "Claude")
OWNER_IDS = set(CONFIG.get("owner_ids", []))
CHANNELS: dict = CONFIG.get("channels", {})
TIMEOUT = int(CONFIG.get("timeout_sec", 900))
CLAUDE = CONFIG.get("claude_path") or shutil.which("claude") or "claude"

ACCESS_TOOLS = {
    "read": "Read,Glob,Grep,WebSearch,WebFetch",
    "edit": "Read,Glob,Grep,WebSearch,WebFetch,Edit,Write",
}
ACCESS_NOTES = {
    "read": ("You are in read-only mode: you can read and search files and the web, but you cannot edit files, "
             "run commands or use MCP tools. If asked to, tell the user to do it from a terminal."),
    "edit": ("You can read and edit files inside the project folder. You cannot run commands or use MCP tools. "
             "If asked to, tell the user to do it from a terminal. After editing, briefly say what you changed."),
    "full": ("You have full access: file edits, shell commands and MCP tools. Follow the project's CLAUDE.md. "
             "Before anything hard to undo (publishing, deleting, sending data outside), say what you will do "
             "and wait for the user to confirm in the thread. Briefly report what you did."),
}
SYSTEM_PROMPT = (
    "You are replying inside a Slack thread as the bot '{name}'. Reply in the language the user writes in. "
    "Be concise and lead with the answer. Use Slack mrkdwn (*bold*, `code`, bullet lists); do not use tables. "
    "Refer to files by paths relative to the project folder. {access} {extra}"
)

# ---- thread <-> session store ----
_lock = threading.Lock()
_thread_locks: dict[str, threading.Lock] = {}
THREADS: dict = json.loads(THREADS_FILE.read_text(encoding="utf-8")) if THREADS_FILE.exists() else {}


def save_threads() -> None:
    tmp = THREADS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(THREADS, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(THREADS_FILE)


def thread_lock(key: str) -> threading.Lock:
    with _lock:
        return _thread_locks.setdefault(key, threading.Lock())


# ---- Claude Code ----
def claude_command(channel_cfg: dict, session_id: str, resume: bool) -> list[str]:
    access = channel_cfg.get("access", "read")
    if access not in ACCESS_NOTES:
        raise ValueError(f"unknown access '{access}' (use read, edit or full)")
    cmd = [CLAUDE, "-p", "--output-format", "json"]
    if access == "full":
        cmd += ["--permission-mode", "bypassPermissions"]
    else:
        tools = channel_cfg.get("tools") or ACCESS_TOOLS[access]
        cmd += [
            "--permission-mode", "acceptEdits" if access == "edit" else "default",
            "--strict-mcp-config",  # no MCP servers
            "--tools", tools,
        ]
    extra = channel_cfg.get("extra_prompt") or CONFIG.get("extra_prompt", "")
    cmd += ["--append-system-prompt", SYSTEM_PROMPT.format(name=BOT_NAME, access=ACCESS_NOTES[access], extra=extra)]
    cmd += ["--resume", session_id] if resume else ["--session-id", session_id]
    return cmd


def run_claude(prompt: str, channel_cfg: dict, session_id: str, resume: bool) -> str:
    cmd = claude_command(channel_cfg, session_id, resume)
    proc = subprocess.run(cmd, input=prompt, cwd=channel_cfg["cwd"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=TIMEOUT)
    try:
        out = json.loads(proc.stdout)
        text = out.get("result") or ""
        if out.get("is_error") and not text:
            text = f"Error: {out.get('subtype', 'unknown')}"
    except json.JSONDecodeError:
        text = (proc.stdout or proc.stderr or "").strip()[-1500:] or f"claude exited with code {proc.returncode}"
    return text.strip() or "(empty reply)"


def chunks(text: str, size: int = 3500):
    """Split long replies at line breaks so each Slack message stays readable."""
    while text:
        if len(text) <= size:
            yield text
            return
        cut = text.rfind("\n", 0, size)
        cut = cut if cut > size // 2 else size
        yield text[:cut]
        text = text[cut:].lstrip("\n")


# ---- Slack ----
app = App(token=env(CONFIG.get("bot_token_env", "SLACK_BOT_TOKEN")))
BOT_ID = app.client.auth_test()["user_id"]
MENTION = re.compile(rf"<@{BOT_ID}>\s*")
POOL = ThreadPoolExecutor(max_workers=int(CONFIG.get("max_parallel", 3)))


def channel_for(event: dict) -> dict | None:
    """Only configured channels, only humans listed in owner_ids. An empty
    owner_ids list means the bot answers nobody (it can run code on this machine)."""
    cfg = CHANNELS.get(event.get("channel"))
    if not cfg or event.get("bot_id") or event.get("user") == BOT_ID:
        return None
    if event.get("user") not in OWNER_IDS:
        return None
    return cfg


def thread_context(channel: str, thread_ts: str, upto_ts: str) -> str:
    """When the bot is first mentioned inside an existing thread (e.g. a
    notification), pass the earlier messages along as context."""
    try:
        msgs = app.client.conversations_replies(channel=channel, ts=thread_ts, limit=30)["messages"]
    except Exception as exc:  # noqa: BLE001
        log.warning("could not read thread: %s", exc)
        return ""
    lines = []
    for m in msgs:
        if m.get("ts") == upto_ts:
            break
        who = BOT_NAME if (m.get("bot_id") or m.get("user") == BOT_ID) else "user"
        lines.append(f"[{who}] {MENTION.sub('', m.get('text', ''))}")
    return "\n".join(lines)


def react(method, channel: str, ts: str) -> None:
    try:
        method(channel=channel, timestamp=ts, name="eyes")
    except Exception:  # noqa: BLE001
        pass


def handle(event: dict, channel_cfg: dict) -> None:
    channel = event["channel"]
    thread_ts = event.get("thread_ts") or event["ts"]
    key = f"{channel}:{thread_ts}"
    text = MENTION.sub("", event.get("text", "")).strip() or "hi"
    with thread_lock(key):
        info = THREADS.get(key)
        resume = info is not None
        if not resume:
            info = {"session": str(uuid.uuid4()), "cwd": channel_cfg["cwd"]}
            if event.get("thread_ts"):
                ctx = thread_context(channel, thread_ts, event["ts"])
                if ctx:
                    text = f"(earlier messages in this thread)\n{ctx}\n\n(question)\n{text}"
        react(app.client.reactions_add, channel, event["ts"])
        log.info("%s %s %s: %s", key, "resume" if resume else "new", info["session"], text[:80])
        try:
            reply = run_claude(text, channel_cfg, info["session"], resume)
            with _lock:
                THREADS[key] = info
                save_threads()
        except subprocess.TimeoutExpired:
            reply = f"No answer within {TIMEOUT // 60} minutes. Try splitting the request."
        except Exception as exc:  # noqa: BLE001
            log.exception("claude failed")
            reply = f"Error: {exc}"
        for part in chunks(reply):
            app.client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=part)
        react(app.client.reactions_remove, channel, event["ts"])


@app.event("app_mention")
def on_mention(event):
    cfg = channel_for(event)
    if cfg:
        POOL.submit(handle, event, cfg)


@app.event("message")
def on_message(event):
    # Thread replies in a conversation the bot already joined. Mentions are handled by app_mention.
    if event.get("subtype") or not event.get("thread_ts") or f"<@{BOT_ID}>" in event.get("text", ""):
        return
    cfg = channel_for(event)
    if cfg and f"{event['channel']}:{event['thread_ts']}" in THREADS:
        POOL.submit(handle, event, cfg)


if __name__ == "__main__":
    if not OWNER_IDS:
        log.warning("owner_ids is empty: the bot will not answer anyone")
    log.info("started as %s (%s), channels: %s", BOT_NAME, BOT_ID, ", ".join(CHANNELS) or "none")
    SocketModeHandler(app, env(CONFIG.get("app_token_env", "SLACK_APP_TOKEN"))).start()
