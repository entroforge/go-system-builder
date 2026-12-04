# WF-E3 workflow fixtures

本目录只包含 WF-E3 的离线测试资产：

- `fixtures/event-*.json`：T4、非 T4、CI-1 未绿、REJECT、completed/success 与提示注入事件。
- `fixtures/report-*.json`：PASS、REJECT 与缺证据报告。
- `fixtures/pr.diff`：固定 PR diff。
- `fixtures/deleted.diff`：删除文件 diff。
- `fixtures/prompt-injection.md`：结构化提示注入样本。
- `fixtures/benign-prose.md`：良性文案误报回归样本。
- `fake_adapter.py`：fake CI 与 fake PR adapter，不访问网络、不调用真实平台。

在资源仓根目录运行：

```bash
python3 -B skills/t4-security-audit/scripts/test_t4_audit.py -v
python3 -B skills/t4-security-audit/scripts/test_validate_t4_audit_report.py -v
```
