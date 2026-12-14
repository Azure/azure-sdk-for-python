---
changeKind: fix
packages:
  - sdk/ai/azure-ai-projects
---

Fixed async Realtime and GPT-Live event iteration to end normally when the server closes the WebSocket without sending a status code. Abnormal disconnects still raise `ConnectionResetError`.
