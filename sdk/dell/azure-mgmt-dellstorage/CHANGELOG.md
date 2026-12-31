# Release History

## 2.0.0b1 (2026-12-15)

### Features Added

  - Package API versions: Dell.Storage: `2026-03-01-preview`.
  - Model `MarketplaceDetails` added property `saas_resource_id`
  - Added model `LatestLinkedSaaSResponse`
  - Operation group `FileSystemsOperations` added method `latest_linked_saa_s`

### Breaking Changes

  - Model `MarketplaceDetails` changed type of property `offer_id` from `str` to `Optional[str]`
  - Model `MarketplaceDetails` changed type of property `plan_id` from `str` to `Optional[str]`
  - Model `MarketplaceDetails` changed type of property `plan_name` from `str` to `Optional[str]`

## 1.0.0 (2026-01-19)

### Features Added

  - Model `DellStorageMgmtClient` added parameter `cloud_setting` in method `__init__`

## 1.0.0b1 (2025-05-07)

### Other Changes

  - Initial version
