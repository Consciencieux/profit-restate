# tests

当前含确定性单元测试（不访问网络、不需接口密钥）：

- `test_reference_opinion.py` — 简要参考意见 ready / withheld
- `test_agent_loop.py` — 附注智能体循环（mock httpx：find→submit、末步强制 tool_choice、无文本续问）

金标准（固定年报片段与核定答案）仍待选定演示样本后补齐。
