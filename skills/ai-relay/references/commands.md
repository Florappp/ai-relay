# 本地账本命令

入口：`python3 <技能目录>/scripts/relay.py`。Python 3.9+ 标准库，默认使用系统时区；AI_RELAY_TZ 可指定 IANA 时区。默认数据目录为 `~/.ai-relay`；临时验证必须用 `--board <临时目录>`。

```text
relay.py [--board PATH] init
relay.py [--board PATH] show [--id TASK_ID] [--date YYYY-MM-DD]
relay.py [--board PATH] apply --input JSON_FILE
relay.py [--board PATH] packet --id TASK_ID
relay.py [--board PATH] render
relay.py [--board PATH] doctor
```

`show` 返回 JSON，包含当前任务和修订号。`apply` 输入一个 JSON 对象，`--input -` 则从标准输入读取。推荐先通过文件工具写好 JSON，再传文件路径；不要把用户文本拼进 shell 命令。

## 建档与普通停点

```json
{
  "op": "create",
  "task": {
    "id": "demo-copy",
    "project": "示例项目",
    "title": "修改首页文案",
    "owner": "WorkBuddy",
    "session": "博物馆首页修改聊天；链接待补充",
    "phase": "文案第二轮",
    "status": "doing",
    "version": "v4",
    "artifacts": ["path/to/revised-copy.md"],
    "next_step": "对照 Claude 的反馈修改首页第一屏文案"
  },
  "note": "补录当前停点",
  "evidence": "用户本轮陈述；文件尚待核实"
}
```

例子中的项目、路径和状态是格式示范，不要直接导入真实账本。状态可用 `todo`、`doing`、`review`、`blocked`、`paused`、`done`；`prepared` 与 `waiting` 由交接操作产生。

```json
{
  "op": "update",
  "id": "demo-copy",
  "expected_revision": 1,
  "changes": {
    "phase": "文案复核",
    "status": "review",
    "next_step": "检查修改后的首页，确认反馈第 2 条是否落实"
  },
  "milestone": "已修改首页标题与按钮文案，保存新版待复核",
  "note": "记录本轮实际完成的部分",
  "evidence": "本轮实际保存的文件路径与核对结果"
}
```

`milestone` 表示具体工作做完，可与任务仍在进行并存。修改普通停点时保持原有交接事实；不要用普通 `update` 跳过正在等待的交接。完成目标时才将状态改为 `done`，`next_step` 仍要明确，可为“无需后续”。

## 生成、发送、收到

先 `show --id` 读取最新修订号，然后写：

```json
{
  "op": "prepare",
  "id": "demo-copy",
  "expected_revision": 2,
  "handoff": {
    "target": "Claude",
    "session": "首页文案复核聊天；链接待补充",
    "input_version": "v4",
    "input_refs": ["实际输入文件路径"],
    "request": "反馈原文或具体要求；尤其保留不能改动的事实",
    "expected_output": "逐条修改建议，注明涉及的位置",
    "acceptance": "逐条回应原反馈，并标明仍需确认的事实"
  },
  "note": "准备交给 Claude 复核",
  "evidence": "本轮用户要求生成交接内容"
}
```

随后 `packet --id demo-copy` 生成给目标 AI 的接力单。记录自动生成的交接 ID。此时状态是待发送，当前负责人不会被悄悄改成目标 AI。

有依据确认发送后：

```json
{
  "op": "sent",
  "id": "demo-copy",
  "expected_revision": 3,
  "handoff_id": "从上一条结果读取",
  "session": "用户实际发到的聊天名或链接",
  "note": "用户确认已发送",
  "evidence": "用户本轮明确说已经发过去了"
}
```

收到回执或普通回复后，用实际 ID 和最新修订号：

```json
{
  "op": "receive",
  "id": "demo-copy",
  "expected_revision": 4,
  "handoff_id": "从账本读取",
  "based_on_version": "v4",
  "summary": "返回内容摘要；没有核实的文件要注明",
  "artifacts": ["返回文件路径，或回复所在会话的定位"],
  "receiver": "Codex",
  "receiver_session": "当前聊天的已知名称或定位",
  "note": "登记收到的复核意见，待检查",
  "evidence": "用户贴回的 Claude 回复"
}
```

回执内的 `task_id`、`handoff_id`、`based_on_version` 必须和账本核对；不直接将回执当作 `apply` 输入。普通回复缺少版本时先标明未知，不猜成当前版本。接收操作不自动修改当前版本，也不自动完成任务；它同时核对原接力输入与当前任务版本。可传 `next_step` 指定已核对后的下一步，不传时生成待检查动作。

版本警示只能在实际核对后处理。通过 `update` 额外传 `version_resolution`（非空字符串，写明如何处理版本差异），并保留 `note`、`evidence`，才能消除当前任务的警示；原交接中的警示历史仍会保留。普通状态更新不会清除警示。

放弃一次交接可用 `cancel`，带任务 ID、修订号、交接 ID、`note`、`evidence`。取消不代表完成，应保留恢复动作。

## 收工与恢复

先逐项更新当前任务，再登记收工记录：

```json
{
  "op": "close_day",
  "tomorrow": [
    {"id": "demo-copy", "action": "打开 v4 和 Claude 的复核意见，先处理第 2 条"}
  ],
  "note": "今天收工；未发出的交接仍保留待发送",
  "evidence": "本轮实际任务状态及用户确定的恢复顺序"
}
```

日期默认使用配置时区的当天；可传 `date` 指定 `YYYY-MM-DD`。读 `show` 与生成的 `RESUME.md` 获取早晨摘要。收工快照不会覆盖任务后续更新；新状态与旧收工动作冲突时按当前事实重新安排。

并发修订冲突会拒绝写入，必须重新读。如果 `apply` 已提交但阅读版生成失败，应读 `show` 核对并 `render`，不重放已提交的变更。`doctor` 检查数据库与阅读版可用性，不填充示例数据。
