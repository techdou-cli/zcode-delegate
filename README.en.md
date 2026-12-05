# zcode-delegate

<!-- techdou-show:begin -->

[简体中文](README.md)

![ZCode CLI delegation project illustration](.github/readme/techdou-show.webp)

<!-- techdou-show:end -->

Delegate a bounded analysis, code review, or edit to the CLI bundled with ZCode Desktop. The parent agent owns authorization and verification. The wrapper maps permission modes, resumes threads, and records cache usage reported by the CLI.

## Setup on a new device

You need ZCode Desktop, an active Z.AI or BigModel login, Node.js, and Python 3.10 or later. Skill version 0.3.0 was checked on Windows against ZCode CLI 0.18.0 for version, help, and required flags. macOS and Linux are untested.

Clone [techdou/zcode-delegate](https://github.com/techdou/zcode-delegate) into a skill directory recognized by your host, then run this command from the checkout:

```bash
python scripts/run.py --doctor
```

The wrapper checks `--entry`, `ZCODE_CLI_ENTRY`, known desktop installation locations, and `PATH`, in that order. Point it at the desktop bundle’s `resources/glm/zcode.cjs` or a native executable. Set `NODE_EXE` to override Node for a JavaScript entry. The wrapper rejects `.cmd` and `.bat` entries. The repository includes a [POSIX launcher](launchers/zcode) and a [Windows launcher](launchers/zcode.cmd) for terminal use.

Run `--doctor` again after a desktop update. It checks that the local CLI starts and advertises the required options. Verify login, model execution, and resume behavior separately.

## Examples

```bash
python scripts/run.py --mode ask --cwd <workspace> --task "<bounded task>"
python scripts/run.py --session auto --session-key op-42 --mode edit --cwd <workspace> --task-file task.md --meta-output .zcode-run-meta.json
```

`--task-file` reads UTF-8 and simplifies shell quoting. The wrapper still passes the task as an argument, so long input is subject to Windows command-line length limits. Use `--attach <path>` to supply a file, `--dry-run` to preview the command, or `--extra` to pass through CLI options. `--timeout` takes integer seconds and defaults to 1800.

## Permissions and side effects

| Mode | ZCode CLI | Use |
|---|---|---|
| `ask`, `review` | `--mode plan` | Questions, analysis, and review. Headless runs cannot approve writes. |
| `edit` | `--mode edit` | Auto-approve file edits. The parent agent checks and verifies the diff. |
| `agent` | `--mode yolo` | Auto-approve edits and commands. Use only for trusted, authorized tasks. |

Headless ZCode relies on approval gates and has no operating-system sandbox. In `agent` mode it runs with the host account’s permissions, and `--cwd` selects the working directory. Respect the current permission boundary if an action is gated. The worker shares the desktop login, quota, and configured plugins, and may leave a `.video_agent/plugin_root` marker in the working directory. On Windows, a Job Object cleans up the child process tree after a timeout. Observations on CLI 0.17.0 showed that headless runs load the full agent runtime and use the account’s default model.

## Sessions and usage

`--session auto` resumes a mapping for the same session key and working directory when available. `continue` requires a mapping, `new` starts a new session, and `off` runs once. The wrapper stops if a resumed run returns a missing or different `sessionId`. Use `--list-sessions` to see tracked sessions.

`--meta-output .zcode-run-meta.json` records the CLI’s reported usage. Use the provider’s `cacheReadTokens` for cache accounting. Pass only the material needed for the task and keep credentials in their original configuration location.

## Maintenance and sources

See [SKILL.md](SKILL.md) for flags, exit status, and observed limits, and [CHANGELOG.md](CHANGELOG.md) for release history. This project is available under the [MIT License](LICENSE).
