# Release History

## 1.1.0b2 (2026-12-24)

### Features Added

  - Package API versions: Playwright.Management: `2026-12-01-preview`.
  - Model `PlaywrightWorkspaceProperties` added property `browser_profile`
  - Model `PlaywrightWorkspaceProperties` added property `browser_proxy`
  - Model `PlaywrightWorkspaceProperties` added property `session_artifacts`
  - Model `PlaywrightWorkspaceProperties` added property `storage_identity`
  - Model `PlaywrightWorkspaceProperties` added property `subnet_id`
  - Model `PlaywrightWorkspaceProperties` added property `web_bot_auth`
  - Model `PlaywrightWorkspaceUpdateProperties` added property `browser_profile`
  - Model `PlaywrightWorkspaceUpdateProperties` added property `browser_proxy`
  - Model `PlaywrightWorkspaceUpdateProperties` added property `session_artifacts`
  - Model `PlaywrightWorkspaceUpdateProperties` added property `storage_identity`
  - Model `PlaywrightWorkspaceUpdateProperties` added property `subnet_id`
  - Model `PlaywrightWorkspaceUpdateProperties` added property `web_bot_auth`
  - Added enum `IdentityType`
  - Added model `ManagedIdentity`
  - Added model `WebBotAuthSettings`
  - Added model `WebBotAuthSettingsUpdate`
  - Added enum `WebBotAuthSigningKey`
  - Operation group `PlaywrightWorkspacesOperations` added method `begin_update`

### Breaking Changes

  - Deleted or renamed method `PlaywrightWorkspacesOperations.update`

## 1.1.0b1 (2026-04-06)

### Features Added

  - Model `PlaywrightMgmtClient` added parameter `cloud_setting` in method `__init__`
  - Model `PlaywrightWorkspace` added property `identity`
  - Model `PlaywrightWorkspaceProperties` added property `reporting`
  - Model `PlaywrightWorkspaceProperties` added property `storage_uri`
  - Model `PlaywrightWorkspaceUpdate` added property `identity`
  - Model `PlaywrightWorkspaceUpdateProperties` added property `reporting`
  - Model `PlaywrightWorkspaceUpdateProperties` added property `storage_uri`
  - Added model `ManagedServiceIdentity`
  - Added enum `ManagedServiceIdentityType`
  - Added model `UserAssignedIdentity`

## 1.0.0 (2025-08-21)

### Features Added

  - Model `PlaywrightWorkspaceProperties` added property `workspace_id`

## 1.0.0b1 (2025-07-14)

### Other Changes

  - Initial version
