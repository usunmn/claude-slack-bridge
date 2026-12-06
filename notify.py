"""Post a one-off message as the bot (e.g. from a cron job). Standard library only.

Usage: python notify.py <channel-id> <message>
Reads the bot token from the environment variable named by `bot_token_env`
in config.json (default SLACK_BOT_TOKEN). Always exits 0 so it never breaks
the job that calls it.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

HOME = Path(__file__).resolve().parent


def token_env_name() -> str:
    cfg = Path(os.environ.get("BRIDGE_CONFIG", HOME / "config.json"))
    try:
        return json.loads(cfg.read_text(encoding="utf-8")).get("bot_token_env", "SLACK_BOT_TOKEN")
    except (OSError, ValueError):
        return "SLACK_BOT_TOKEN"


def token():
    name = token_env_name()
    value = os.environ.get(name)
    if not value and os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                value = winreg.QueryValueEx(key, name)[0]
        except OSError:
            pass
    return value


def main() -> None:
    if len(sys.argv) < 3:
        print("usage: python notify.py <channel-id> <message>")
        return
    t = token()
    if not t:
        print(f"{token_env_name()} is not set")
        return
    body = json.dumps({"channel": sys.argv[1], "text": sys.argv[2]}).encode("utf-8")
    req = urllib.request.Request("https://slack.com/api/chat.postMessage", data=body, headers={
        "Authorization": f"Bearer {t}", "Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            res = json.load(resp)
        print("ok" if res.get("ok") else f"slack error: {res.get('error')}")
    except Exception as exc:  # noqa: BLE001
        print(f"send failed: {exc}")


if __name__ == "__main__":
    main()
