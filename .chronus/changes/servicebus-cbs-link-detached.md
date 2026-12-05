---
changeKind: fix
packages:
  - azure-servicebus
---

Fixed a bug where operations on a connection whose `$cbs` authentication link had been detached waited until their timeout, or indefinitely without one. They now raise the link's AMQP error, or a retryable error when the service sent none.
