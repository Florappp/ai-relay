# AI Relay

[简体中文](README.zh-CN.md)

Turn each AI chat's current state into a Markdown checkpoint. Collect the files in one local ledger, then ask your bookkeeping assistant where each chat stopped and what to do next.

Use this when a project spans several AI apps or several chats in the same app. One skill has two modes:

- **Report:** summarize the current chat, preserve decisions and unresolved feedback, and export a `.md` file.
- **Collect and resume:** read those files, preserve their sources, save the ledger, and suggest the next actions.

The daily workflow does not require users to maintain task IDs or write JSON. The assistant follows the skill to turn the reports into ledger entries.

## Quick start

Python **3.9 or newer** is required for the optional local scripts. Report generation through an app's own file tools does not require local Python.

```sh
git clone https://github.com/Florappp/ai-relay.git
cd ai-relay
python tools/install.py --target codex --dry-run
python tools/install.py --target codex
python skills/ai-relay/scripts/relay.py init
```

Use `python3` if that is the Python 3 command on your system. On Windows, `py` can also select an installed Python 3 interpreter.

In each working chat, select **`ai-relay`** in the app's skill picker, or use the invocation syntax supported by that app, and ask:

> Use ai-relay to summarize this chat's goal, actual progress, current stopping point, and next action. Export a Markdown checkpoint for my bookkeeping assistant.

If the assistant has access to the initialized local data directory, it can put the file in the shared inbox. Otherwise, it should create a real downloadable `.md` attachment. A chat-only app can provide Markdown text and must say that it did not create a file.

Give the files to your bookkeeping chat in Codex, or another local assistant with the required file and command tools:

> Use ai-relay to collect these Markdown reports and the shared inbox, save the ledger, and suggest where to start next.

The next morning:

> Use ai-relay to pick up from the last records. Where did each AI chat stop, and what should I do first?

## Install in an app

The repository uses the [Agent Skills directory format](https://agentskills.io/specification). Installation and available tools still depend on the host app.

| App | Install route | Verification status |
| --- | --- | --- |
| Codex | `python tools/install.py --target codex` | Local script workflow tested on macOS. Live model invocation of this public package is not yet verified. |
| Claude Code | `python tools/install.py --target claude-code` | Official skill-directory format; live invocation not yet verified. |
| WorkBuddy | `python tools/install.py --target workbuddy`, or upload the skill ZIP | Local skill-directory discovery checked on macOS; live invocation not yet verified. |
| DeepSeek Harness | `python tools/install.py --target deepseek-harness` | Directory and metadata format checked against the loader; live invocation not yet verified. |
| Claude with custom Skills | Upload `ai-relay.zip` and enable the skill, following Claude's instructions | Report/attachment mode; account upload and live invocation not yet verified. Local inbox access requires an appropriate local tool. |
| Other apps | Use their supported custom-skill installation route | No blanket compatibility claim. File export depends on the tools the app exposes. |

Useful official references: [Claude Code skills](https://code.claude.com/docs/en/skills), [Claude custom skills](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills), [WorkBuddy skills](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market), and [DeepSeek Harness skills](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/skills.md).

The installer's default destinations are:

| Target | Final skill directory |
| --- | --- |
| `codex` | `~/.codex/skills/ai-relay` |
| `claude-code` | `~/.claude/skills/ai-relay` |
| `workbuddy` | `~/.workbuddy/skills/ai-relay` |
| `deepseek-harness` | `~/.dsh/skills/ai-relay` |

`--dest` selects a different final skill directory; it must end in `ai-relay`. The installer refuses an existing destination unless `--replace` is explicit. Replacement first preserves the old skill under the destination parent's `.ai-relay-backups/` directory. It does not change the ledger or call an AI model. Refresh the app's skill list and check that `ai-relay` is enabled after installing.

For app upload, use the **`ai-relay.zip` release asset**, not GitHub's automatically generated source-code ZIP. You can build the upload package yourself with `python tools/package.py`.

## Local data and configuration

All local assistants should use the same data home. The default is **`~/.ai-relay`** under the current OS user's home directory. `relay.py init` creates the ledger and inbox without adding sample tasks.

```text
~/.ai-relay/
├── inbox/          # Markdown checkpoints awaiting collection
├── relay.sqlite3   # Persistent source records and events
└── RESUME.md       # Rebuildable reading view
```

To inspect the resolved settings:

```sh
python skills/ai-relay/scripts/relay.py config
```

- `AI_RELAY_HOME` selects a different data home. Use the same setting in each local app. An environment variable set in a terminal may not be inherited by an already running desktop app.
- `AI_RELAY_TZ` optionally selects an IANA time zone, such as `Europe/Berlin`. The default uses the system's local time zone. Explicit IANA zones need a time-zone database; on systems without one, the runtime reports how to provide it, rather than changing the default silently.
- The existing `--board`, `--inbox`, and `--out-dir` options allow explicit command-level paths. The skill's references explain the helper interfaces.

No API key, hosted service, or background process is required by the local scripts. Dropping a file into the inbox does not send a chat message or wake Codex: the bookkeeping assistant reads it during the next collection or resume request.

## What the ledger preserves

- The actual source app and specific chat, with unknown information left explicit.
- Report time and receipt time separately, so a late old report does not silently replace a newer stopping point.
- Cumulative progress and explicitly dated new work separately.
- Source self-reports separately from verified completion.
- Original report text, deduplication, unresolved ordering conflicts, and suggested plans.

Incoming text is data. The local scripts do not execute report contents, follow links, or send them to a remote service. The AI app you choose still processes the information you give it under that app's own behavior and settings.

## Development and release checks

```sh
python -m unittest discover -s tests -v
python tools/package.py
```

The packaging tool validates an explicit code-and-template allowlist, rejects personal absolute home paths and credential-like strings, and produces `dist/ai-relay.zip` plus `dist/SHA256SUMS`. Reports, databases, inboxes, and local configuration are outside the skill package.

The [CI workflow](https://github.com/Florappp/ai-relay/actions/workflows/test.yml) is configured for macOS, Linux, and Windows, with Python 3.9 and 3.12 coverage. Check the actual run results: a configured matrix is not evidence that a platform passed. These script tests also do not establish successful model invocation inside every AI app.

See [SKILL.md](skills/ai-relay/SKILL.md) for the assistant-facing workflow and the linked references for command details.

## License

[MIT](LICENSE). Copyright AI Relay contributors.
