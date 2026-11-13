---
changeKind: fix
packages:
  - azure-servicebus
---

Fixed a bug where a management operation, such as a lock renewal or a peek, raised a non-retryable `ServiceBusError` wrapping `ValueError("Management Operation error occurred.")` and shut the sender or receiver down after the service had detached its management link or closed the connection, for example when it closed an inactive connection with `amqp:connection:forced`. Transient detaches and connection closes are now retried, except on a session receiver, which marks its session lock lost as it does for other connection errors. `amqp:unauthorized-access` now raises `ServiceBusAuthorizationError`. The next attempt opens a new management link instead of reusing the failed one. ([#50007](https://github.com/Azure/azure-sdk-for-python/issues/50007))
