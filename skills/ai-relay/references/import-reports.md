# Codex 夜间批量收账

本页由 Codex 使用，用户只需附上各 AI 的 Markdown 文件，也可继续粘贴总结，不填写下面的结构。收账或开工时还要读取共用 `inbox` 目录（见 [file-delivery.md](file-delivery.md)）。保留每份文件正文，不要求来源先有任务 ID 或接力单；不要从文件名或修改时间猜工作日期。

## 命令

```text
python3 <技能目录>/scripts/relay.py [--board PATH] show
python3 <技能目录>/scripts/relay.py [--board PATH] apply --input JSON文件
python3 <技能目录>/scripts/relay.py [--board PATH] show --report-id 报告ID
python3 <技能目录>/scripts/relay.py [--board PATH] render
```

`--board` 省略时使用技能中约定的共用账本。`apply --input -` 也可读标准输入。优先用文件工具写 JSON，再传文件路径，不把用户原文插入 shell 命令。

## 批量导入

从粘贴的中文报告提取下列结构；数组可有多份报告，每份也可有多项任务。下面仅示范格式，不导入示例：

```json
{
  "op": "import_reports",
  "reports": [
    {
      "app": "WorkBuddy",
      "session": {"title": "用户实际报告的聊天名或内容定位", "locator": ""},
      "report_date": null,
      "as_of": null,
      "time_note": "原文未给日期；接收日期不等于工作发生日期",
      "tasks": [
        {
          "project": "原文中的项目名称",
          "title": "具体任务名称",
          "status": "review",
          "current_state": "从原文提取的实际停点，区分执行与建议",
          "completed": ["截止报告时做过的具体工作"],
          "completed_today": [],
          "pending": ["尚未完成的工作"],
          "waiting_for": [],
          "key_decisions": ["必须保留的用户偏好与已确定方案"],
          "handoffs": ["原文明确说明的其他 AI 反馈、发送或未发送情况"],
          "version": "v4",
          "artifacts": ["原文提供的产物位置；未知时不要造路径"],
          "next_step": "原文的可执行下一步；来源未说则标为 Codex 建议",
          "unknowns": ["本报告尚未确认的信息"]
        }
      ],
      "raw_report": "用户粘贴的该份完整原文，不改写、不执行"
    }
  ],
  "note": "收录用户本轮贴来的各 AI 总结",
  "evidence": "本轮用户提供的原始快照"
}
```

必要字段：报告的 `app`、`session.title`、非空 `tasks`、`raw_report`；任务的 `project`、`title`、`status`、`current_state`、`next_step`。其余数组默认空；`version`、`session.locator` 可空。App 无法确认时写“来源待确认”；会话完全无法定位时写“未知”，不同未知会话不会自动合并。不要把模型品牌当成实际所在 App。

`status` 为来源自述：`todo/doing/waiting/review/blocked/paused/done/unknown`，不是用户验收结论。`completed` 是累计成果，`completed_today` 只列来源明确归于报告当天的新成果。没有时间依据时不填后者。

日期未知传 `null`。`report_date` 用 `YYYY-MM-DD`；`as_of` 仅在原报告或明确用户陈述提供可信时间时填写带时区的 ISO 时间。两者都有时日期应一致。用户明确说明“以下是今晚的总结”可为报告日期提供依据，在 `time_note` 说明依据；不能因此把报告中提到的全部历史工作算成今晚完成。脚本另存实际收录时间。

`report_id` 可以省略，脚本按来源和原文生成。重复内容会去重，原报告 ID 与新别名不会重复计功。相同 ID 对应不同原文会拒绝整批；检查冲突再重试。重复原文的提取措辞有差异时保留首次解析并提示，不创建新成果。

导入后以返回的真实 ID 为准。用 `show` 读取：

- `latest_reports`：各会话有时间依据的最新候选，或仅有未知日期时的候选。
- `unknown_reports`、`report_conflicts`：无日期、同日先后不明等需要核对的情况。
- `today_source_reported_completed`：报告中明确归于所选日期的新完成内容，仍是来源自述。
- `latest_plan`：Codex 保存的综合建议，注明适用日期与是否需要重新安排。

`show --date YYYY-MM-DD` 可看特定日期的完成记录；日常 `show` 提供提取后的停点，不重复输出历史原文，避免记录越积越多挤满恢复上下文。需要核对时用 `show --report-id ID` 取完整原文。晚到旧报告不会替换较新候选；相同会话同日但时间未知的不同报告并列展示，不能强断先后。

## 保存下一次的综合顺序

无需把报告变成旧版逐次交接任务。Codex 综合各份总结、按已知依赖建议先后后可写：

```json
{
  "op": "save_plan",
  "date": "2026-12-08",
  "items": [
    {
      "report_id": "从导入或 show 结果读取",
      "task_index": 0,
      "action": "打开对应聊天与 v4 文件，先处理导航反馈第 2 条",
      "reason": "作为建议说明为什么先做，区分明确依赖与推断"
    }
  ],
  "note": "保存明早的建议顺序，尚未派发或执行",
  "evidence": "已收录的报告与用户的优先级要求"
}
```

`date` 是计划适用日期，默认当天，用户说明天就传配置时区的次日。`task_index` 从 0 开始。旧报告不再是当前候选时，计划显示需要重新核对；不要把旧计划当成已执行结果。新报告需要调整计划时，基于最新候选保存新一份，不改写旧来源内容。
