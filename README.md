# zcode-delegate

<!-- techdou-show:begin -->

[English](README.en.md)

![ZCode CLI delegation 项目配图](.github/readme/techdou-show.webp)

<!-- techdou-show:end -->

把范围明确的分析、代码审查或编辑任务交给 ZCode Desktop 自带的 CLI。父 Agent 负责授权与验收，包装脚本负责选择权限档位、续接会话，并记录 CLI 上报的缓存用量。

## 部署（新设备）

需要 ZCode Desktop、已登录的 Z.AI／BigModel 账号、Node.js 和 Python 3.10+。技能版本为 0.3.0，Windows 上用 ZCode CLI 0.18.0 核验过版本、帮助和必需选项。macOS 和 Linux 尚未实测。

从 [techdou/zcode-delegate](https://github.com/techdou/zcode-delegate) 克隆到宿主的技能目录，进入检出目录后检查：

```bash
python scripts/run.py --doctor
```

脚本按 `--entry`、`ZCODE_CLI_ENTRY`、已知桌面版安装位置、`PATH` 的顺序查找 CLI。可直接使用桌面版的 `resources/glm/zcode.cjs`，或指向原生可执行文件。`NODE_EXE` 可指定 Node 入口。包装脚本会拒绝 `.cmd` 和 `.bat` 入口。仓库仍提供 [POSIX 启动器](launchers/zcode) 和 [Windows 启动器](launchers/zcode.cmd) 供终端使用。

桌面版更新后重新运行 `--doctor`。体检结果只证明本机 CLI 能运行并声明相关选项。登录、模型调用和会话续接需分别验证。

## 用法示例

```bash
python scripts/run.py --mode ask --cwd <workspace> --task "<bounded task>"
python scripts/run.py --session auto --session-key op-42 --mode edit --cwd <workspace> --task-file task.md --meta-output .zcode-run-meta.json
```

`--task-file` 读取 UTF-8 文件，能简化调用端引号处理。任务仍经命令行参数传给 CLI，长输入受 Windows 命令行长度限制。可按需用 `--attach <path>` 附加资料，用 `--dry-run` 预览命令，或用 `--extra` 透传参数。`--timeout` 为整数秒，默认 1800 秒。

## 权限与副作用

| 模式 | ZCode CLI | 用途 |
|---|---|---|
| `ask`、`review` | `--mode plan` | 问答、分析、审查。无人值守模式下无法批准写入。 |
| `edit` | `--mode edit` | 自动批准文件编辑。父 Agent 检查差异并验证。 |
| `agent` | `--mode yolo` | 自动批准编辑和命令。只用于已授权的可信任务。 |

ZCode 无界面模式依赖审批门控，没有操作系统级沙箱。`agent` 模式下进程使用宿主账号权限，`--cwd` 选择工作目录。遇到审批拦截时保留原权限边界。每次运行共享桌面版登录、配额和已配置的插件，且可能在工作目录留下 `.video_agent/plugin_root`。Windows 包装器用 Job Object 回收超时退出的进程树。CLI 0.17.0 的实测记录中，无界面模式沿用账号默认模型，启动会加载完整 Agent 环境。

## 会话续接与用量

`--session auto` 优先续接相同会话键和工作目录的记录，`continue` 要求已有记录，`new` 新建会话，`off` 单次运行。包装器校验续接后的 `sessionId`，缺失或不匹配即停止。用 `--list-sessions` 查看记录。

`--meta-output .zcode-run-meta.json` 记录 CLI 返回的用量。以 provider 上报的 `cacheReadTokens` 为准。委派时只传任务所需材料，凭证留在原来的配置位置。

## 维护与来源

更多参数、退出状态和实测边界见 [SKILL.md](SKILL.md)，版本变更见 [CHANGELOG.md](CHANGELOG.md)。本项目采用 [MIT 许可证](LICENSE)。
