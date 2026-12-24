---
changeKind: fix
packages:
  - azure-eventhub
---

Fixed `max_wait_time` of the buffered producer and of `receive_batch` growing by the size of the step when the system clock is set back while events are waiting. These waits are now measured with a monotonic clock.
