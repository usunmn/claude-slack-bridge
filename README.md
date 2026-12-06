# claude-slack-bridge

Talk to [Claude Code](https://docs.claude.com/en/docs/claude-code/overview) from Slack.

One Slack bot serves many projects: each channel is mapped to a folder on your
machine. Mention the bot in a channel and Claude Code answers from that
channel's folder, with its `CLAUDE.md`, memory and files. Inside the thread you
keep talking without mentioning the bot again.

[한국어 설명](README.ko.md)

```
#project-a  ──┐                        ┌─> claude -p  (cwd: ~/code/project-a)
              ├─ Slack (Socket Mode) ─ bridge.py
#project-b  ──┘                        └─> claude -p  (cwd: ~/code/project-b)
```

- **One thread = one Claude Code session.** Follow-ups in the same thread resume
  the same session (`claude --resume`), so Claude remembers the conversation.
  A new thread starts a fresh session.
- **Mention to start, then just talk.** The first message needs `@bot`; later
  replies in that thread don't.
- **Owner only.** The bot answers only the Slack users listed in `owner_ids`.
  If that list is empty it answers nobody.
- **Access level per channel:** `read`, `edit` or `full` (see below).
- **No public server needed.** Socket Mode keeps an outbound connection from
  your machine, so it works behind NAT and firewalls.
- If you mention the bot inside an existing thread (for example a notification
  posted by `notify.py`), the earlier messages are passed to Claude as context.

## Requirements

- Claude Code CLI installed and logged in (`claude` on `PATH`, or set `claude_path`)
- Python 3.10+ with [uv](https://docs.astral.sh/uv/) (or `pip install -r requirements.txt`)
- A Slack workspace where you can install apps
- The machine must stay on: Claude Code runs locally

## Setup

1. **Create the Slack app.** Go to <https://api.slack.com/apps> → *Create New App* →
   *From a manifest*, pick your workspace and paste [`slack-manifest.json`](slack-manifest.json).
   Change the name if you like.
2. **Install it** to the workspace (*Install App*). Copy the **Bot User OAuth Token** (`xoxb-…`).
3. **Create an app-level token.** *Basic Information* → *App-Level Tokens* →
   *Generate Token* with the `connections:write` scope. Copy it (`xapp-…`).
4. **Store the tokens** as environment variables (names are configurable):
   ```sh
   export SLACK_BOT_TOKEN=xoxb-...
   export SLACK_APP_TOKEN=xapp-...
   ```
   On Windows: `[Environment]::SetEnvironmentVariable('SLACK_BOT_TOKEN','xoxb-...','User')`.
   Never put tokens in `config.json` or commit them.
5. **Invite the bot** to each channel: `/invite @Claude Bridge`.
6. **Configure.** `cp config.example.json config.json` and fill in:
   - `owner_ids`: your Slack member ID (profile → ⋮ → *Copy member ID*, starts with `U`)
   - `channels`: channel ID (channel details → bottom, starts with `C`) → project folder
7. **Run it.**
   ```sh
   uv run bridge.py
   ```
   Then post `@Claude Bridge what is this project?` in a configured channel.

## Configuration

| Key | Default | Meaning |
|---|---|---|
| `bot_name` | `Claude` | Name Claude uses for itself in replies |
| `owner_ids` | `[]` | Slack user IDs the bot answers. Empty = answers nobody |
| `channels` | `{}` | `channel_id → { cwd, access, name?, tools?, extra_prompt? }` |
| `bot_token_env` / `app_token_env` | `SLACK_BOT_TOKEN` / `SLACK_APP_TOKEN` | Environment variable names holding the tokens |
| `extra_prompt` | `""` | Extra instructions appended to every session (per channel override: `channels.*.extra_prompt`) |
| `timeout_sec` | `900` | Max seconds per reply |
| `max_parallel` | `3` | Threads processed at the same time |
| `claude_path` | `claude` on `PATH` | Path to the Claude Code CLI |
| `data_dir` | this folder | Where `threads.json` and `logs/` are written |

Set `BRIDGE_CONFIG=/path/to/config.json` to keep the config elsewhere.

### Access levels

| `access` | Claude can | How |
|---|---|---|
| `read` (default) | Read and search files, search and fetch the web | `--tools Read,Glob,Grep,WebSearch,WebFetch`, no MCP servers |
| `edit` | The above + edit and create files in the project folder | adds `Edit,Write`, `--permission-mode acceptEdits` |
| `full` | Everything, including shell commands and your MCP servers | `--permission-mode bypassPermissions` |

You can also give a channel an explicit `tools` list (for `read`/`edit`).

> **Security:** with `full` access, anyone who can post as an owner in that
> channel can run arbitrary commands on your machine. Your Slack account becomes
> a key to this computer. Keep `owner_ids` minimal, use a private channel, and
> protect the Slack account with 2FA. Start with `read`.

## Notifications from scripts

`notify.py` posts a message as the bot using only the standard library, handy
for cron jobs:

```sh
python notify.py C0123456789 "Nightly build finished"
```

Mention the bot in that message's thread to ask Claude about it.

## Keep it running

- **Windows:** register `start.ps1` in Task Scheduler at logon. Running it through
  `conhost.exe --headless pwsh.exe -NoProfile -ExecutionPolicy Bypass -File start.ps1`
  avoids a console window. It restarts the bridge if it exits and refuses to
  start a second copy.
- **macOS / Linux:** run `start.sh` from launchd, `systemd --user`, or `@reboot` cron.

Logs go to `logs/bridge.log`.

## Continue a Slack conversation in the terminal

`threads.json` maps each thread to its Claude Code session ID. In the project
folder run `claude --resume <session-id>` to pick it up in your terminal.

## License

MIT
