# zcode-delegate

<!-- techdou-show:begin -->

![ZCode CLI delegation — 把审查和编辑任务交给 ZCode](.github/readme/techdou-show.webp)

用本机 ZCode CLI 承接范围明确的审查或编辑任务，按任务设定权限模式，并在需要时续接已有会话。

**可以这样问**

> 让 ZCode 续接上次任务，把 README 的安装说明补齐，我想看改了哪几处。

<!-- techdou-show:end -->


把本地 ZCode CLI（桌面版自带、headless `-p` 模式）封装成可委托的子 worker，供父 agent 调度：[github.com/techdou/zcode-delegate](https://github.com/techdou/zcode-delegate)。能力与 codex-delegate 同族：

- 四档权限模式映射（ask/review → `--mode plan`，edit → `--mode edit`，agent → `--mode yolo`）
- `--session auto|continue|new|off` 会话续接（`--resume sess_...` + 本地注册表，resume 后校验 sessionId，不一致即 fail closed）
- `--meta-output` 缓存统计（直接取 provider 上报的 `cacheReadTokens`，不推测）
- Windows 用 Job Object 约束 CLI 及其子进程；超时时清理整棵进程树
- `--doctor` / `--dry-run` / `--extra` 透传

与 codex-delegate 的关键差异：zcode headless **没有 OS 级沙箱**，`agent` 模式等于完全信任；CLI 入口在桌面版安装目录内，桌面更新会换版本。详见 [SKILL.md](SKILL.md)。

## 部署（新设备）

当前技能版本 **0.3.0**；Windows 已用 ZCode CLI **0.18.0** 核验 `--version`、`--help` 和必需选项（未发起模型调用）。桌面版更新后，用 `--doctor` 重新核验。

脚本按 `--entry` → `ZCODE_CLI_ENTRY` → 常见桌面版安装位置 → `PATH` 查找 CLI，不要求安装全局启动器。建议使用桌面版自带的 `resources/glm/zcode.cjs`（需要 Node）或原生可执行文件；脚本不执行 `.cmd` / `.bat` 启动器。

## 用法示例：

```bash
python scripts/run.py --doctor
python scripts/run.py --mode ask --cwd <workspace> --task "<bounded task>"
python scripts/run.py --session auto --session-key op-42 --mode edit --cwd <workspace> --task-file task.md --meta-output .zcode-run-meta.json
```
