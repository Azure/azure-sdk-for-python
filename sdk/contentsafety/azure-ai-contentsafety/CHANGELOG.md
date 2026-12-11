# Release History

## 1.1.0b2 (2027-02-01)

### Features Added

- Added support for service API version `2027-02-01-preview`, which is now the default.
- Added optional `include_category_descriptions` property to `AnalyzeTextOptions` to request a description for each analyzed category.
- Added optional `description` property to `TextCategoriesAnalysis`.

## 1.1.0b1 (2026-09-14)

### Features Added

- Added support for Content Provenance Detection operations.
- Added support for Unified Moderate policy evaluation.
- Added support for prompt shielding and protected-material detection.
- Added regular-expression matching for text blocklist items.

### Breaking Changes

- Python 3.10 or later is now required.

## 1.0.0 (2023-12-15)

### Features Added

- Support Microsoft Entra ID Authentication
- Support 8 severity level for AnalyzeText

### Breaking Changes

Contract change for AnalyzeText, AnalyzeImage, Blocklist management related methods. The changes are listed below:

#### AnalyzeText

- AnalyzeTextOptions
  - Renamed breakByBlocklists to haltOnBlocklistHit
  - Added AnalyzeTextOutputType model for the `output_type` property.
- AnalyzeTextResult
  - Renamed TextBlocklistMatchResult to TextBlocklistMatch
  - Replaced TextAnalyzeSeverityResult by TextCategoriesAnalysis

#### AnalyzeImage

- AnalyzeImageOptions
  - Added AnalyzeImageOutputType
- AnalyzeImageResult
  - Replaced ImageAnalyzeSeverityResult by ImageCategoriesAnalysis

#### Blocklist management

- Added BlocklistClient
- Renamed AddBlockItemsOptions to AddOrUpdateTextBlocklistItemsOptions
- Renamed AddBlockItemsResult to AddOrUpdateTextBlocklistItemsResult
- Renamed RemoveBlockItemsOptions to RemoveTextBlocklistItemsOptions
- Renamed TextBlockItemInfo to TextBlocklistItem

## 1.0.0b1 (2023-05-22)

- Initial version
