# AI Relay · AI 项目接力

[English](README.md)

把每个 AI 聊天当前在做什么、做到哪一步、下一步是什么，导出成 Markdown 文件。交给一个本地总账助手保存，第二天直接恢复工作。

适用于同时使用多个 AI App，或在同一个 App 开多个项目聊天。一个技能提供两种用法：

- **工作聊天总结：** 提取当前聊天的实际停点、关键决定、未处理反馈，导出 `.md` 文件。
- **收总账与恢复：** 读取这些文件，保留来源、保存进度，给出接下来的建议顺序。

日常使用时，用户说自然语言即可，不需要维护任务 ID 或编写 JSON。结构化入账由调用技能的 AI 处理。

## 快速开始

本地脚本需要 **Python 3.9 或更新版本**。只通过 App 自身的文件工具生成总结时，不需要本地 Python。

```sh
git clone https://github.com/Florappp/ai-relay.git
cd ai-relay
python tools/install.py --target codex --dry-run
python tools/install.py --target codex
python skills/ai-relay/scripts/relay.py init
```

如果系统使用 `python3`，替换命令中的 `python` 即可；Windows 也可用 `py` 选择已安装的 Python 3。

在每个工作聊天的技能列表中选择 **`ai-relay`**，或使用该 App 支持的调用方式，然后说：

> 用 ai-relay 总结这个聊天现在在做什么、做到哪一步、下一步是什么，导出 Markdown 文件交给我的总账助手。

有本机文件权限、能访问已经初始化的数据目录时，AI 可以直接把文件放进共用 `inbox`。其他有文件能力的 App 生成可下载的 `.md` 附件；只有文字能力时，会明确提供 Markdown 正文，说明没有创建附件。

把文件交给 Codex 的总账聊天，或具备本地文件与命令工具的其他总账助手：

> 用 ai-relay 收总账，读取这些 Markdown 文件和共用 inbox，保存进度，安排下次从哪里开始。

第二天说：

> 用 ai-relay 接着上次的记录，各个 AI 聊天做到哪了？今天先做什么？

## 在不同 App 中安装

本仓库采用 [Agent Skills 目录格式](https://agentskills.io/specification)。安装入口及能够使用的工具仍取决于 App。

| App | 安装方式 | 验证状态 |
| --- | --- | --- |
| Codex | `python tools/install.py --target codex` | 本地脚本闭环已在 macOS 验证；公开包的 App 内模型调用尚未实测。 |
| Claude Code | `python tools/install.py --target claude-code` | 采用官方技能目录格式；实际调用尚未实测。 |
| WorkBuddy | `python tools/install.py --target workbuddy`，或上传技能 ZIP | 已在 macOS 核对本地技能目录发现机制；实际调用尚未实测。 |
| DeepSeek Harness | `python tools/install.py --target deepseek-harness` | 已按加载器核对目录与元数据格式；实际调用尚未实测。 |
| 支持自定义 Skills 的 Claude | 按官方说明上传 `ai-relay.zip` 并启用 | 可使用总结／附件路线；账号导入和实际调用尚未实测。访问本机 inbox 还需要相应的本地工具。 |
| 其他 App | 按其自定义技能安装方式处理 | 不承诺通用于所有 App；实际导出能力取决于工具权限。 |

官方说明：[Claude Code 技能](https://code.claude.com/docs/en/skills)、[Claude 自定义技能](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills)、[WorkBuddy 技能](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)、[DeepSeek Harness 技能](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/skills.md)。

安装脚本默认使用这些目录：

| 参数 | 最终技能目录 |
| --- | --- |
| `codex` | `~/.codex/skills/ai-relay` |
| `claude-code` | `~/.claude/skills/ai-relay` |
| `workbuddy` | `~/.workbuddy/skills/ai-relay` |
| `deepseek-harness` | `~/.dsh/skills/ai-relay` |

可以用 `--dest` 指定其他最终技能目录，末级名称须为 `ai-relay`。已有同名技能时默认停止；显式添加 `--replace` 才会替换，并先把旧版备份到目标父目录下的 `.ai-relay-backups/`。安装脚本只复制技能文件，不改变总账、不调用模型。安装后刷新 App 的技能列表，确认 `ai-relay` 已启用。

需要上传技能包时，选择 Release 中的 **`ai-relay.zip`**，不要直接上传 GitHub 自动生成的源码 ZIP。也可以运行 `python tools/package.py` 自行生成安装包。

## 本地数据与配置

各本地 AI 应使用同一个数据目录，默认是当前系统用户目录下的 **`~/.ai-relay`**。运行 `relay.py init` 会创建总账与收件夹，不预置示例任务。

```text
~/.ai-relay/
├── inbox/          # 等待汇总的 Markdown 进度文件
├── relay.sqlite3   # 持久保存的来源报告和事件
└── RESUME.md       # 可重建的阅读版
```

查看实际配置：

```sh
python skills/ai-relay/scripts/relay.py config
```

- `AI_RELAY_HOME` 可改为其他数据目录，各本地 App 应配置同一位置。终端中设置的环境变量，不一定会被已经运行的桌面 App 继承。
- `AI_RELAY_TZ` 可指定 IANA 时区，例如 `Europe/Berlin`；默认使用系统本地时区。显式 IANA 时区需要时区数据库，系统缺失时运行时会给出处理提示，不会静默换用别的时区。
- `--board`、`--inbox`、`--out-dir` 仍可为单次命令指定路径，具体接口见技能参考文档。

本地脚本不需要 API Key、托管服务或后台常驻程序。文件放入 inbox 后，会在总账助手下次收账或恢复时读取，不会立即给某条聊天发消息或自动唤起 Codex。

## 总账如何保留事实

- 区分来源 App 与具体聊天，未知信息明确保留。
- 区分报告时间与收录时间，晚到的旧报告不会静默替换较新停点。
- 区分累计进展和有日期依据的当天新完成。
- 区分来源自述完成与已验证的完成。
- 保留报告原文，去重，标明无法确定的先后和冲突，并保存建议计划。

来源报告是数据。本地脚本不会执行其中的命令、打开链接或把内容发到远程服务。用户选择的 AI App 仍会按自身的行为与设置处理交给它的信息。

## 开发与发布验证

```sh
python -m unittest discover -s tests -v
python tools/package.py
```

打包脚本只允许指定的代码和模板文件，拒绝个人绝对用户目录和类似凭据的字符串，生成 `dist/ai-relay.zip` 与 `dist/SHA256SUMS`。报告、数据库、inbox 和个人配置不进入技能安装包。

[CI 工作流](https://github.com/Florappp/ai-relay/actions/workflows/test.yml) 配置了 macOS、Linux、Windows，以及 Python 3.9／3.12 的覆盖。是否通过以实际运行结果为准：配置了矩阵不代表已经通过，也不代表每个 AI App 内的实际模型调用都已经验收。

助手使用规则见 [SKILL.md](skills/ai-relay/SKILL.md)，命令细节见其中链接的参考文档。

## 许可

[MIT](LICENSE)。版权归 AI Relay contributors。
