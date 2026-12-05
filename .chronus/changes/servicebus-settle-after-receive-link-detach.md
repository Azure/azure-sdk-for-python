---
changeKind: fix
packages:
  - azure-servicebus
---

Fixed a bug where settling a message raised a non-retryable `ServiceBusError` ("Link already closed.") after the service detached the receive link, for example because the queue was updated. This happened when another operation, such as a lock renewal, had already processed the detach. Settlement now falls back to the management link in that case too, which raises `MessageLockLostError` if the lock is gone.
