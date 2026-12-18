---
changeKind: fix
packages:
  - sdk/evaluation/azure-ai-evaluation
---

Preserved all tool result parts for each tool call when formatting evaluator conversations. Multiple parts are rendered as an ordered JSON array, including results split across messages for the same call. Single-result formatting and tool-call pairing are unchanged.
