---
changeKind: fix
packages:
  - azure-servicebus
---

Fixed a bug where operations running at the same time on one sender or receiver, such as the lock renewals of a sync `AutoLockRenewer`, each opened their own connection after a retryable connection failure. Connections were left open, and one operation could close the connection another had just opened, failing it with a non-retryable `ServiceBusError` wrapping `AttributeError`. These operations now share one reconnect, and an operation that was still running on the old connection is retried on the new one.
