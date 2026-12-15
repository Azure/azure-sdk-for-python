---
changeKind: fix
packages:
  - azure-ai-agentserver-core
  - azure-ai-agentserver-responses
---

End stored Responses streams when the replay log cannot be written or closed.
Deliver events saved before the failure and send a sanitized stream error if
the client has not already received a terminal event.
