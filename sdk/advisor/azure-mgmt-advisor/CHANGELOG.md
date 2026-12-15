# Release History

## 10.1.0b1 (2026-12-07)

### Features Added

- Client `AdvisorManagementClient` now targets API version `2026-08-01-preview`
- Operation group `RecommendationsOperations` added parameter `mode` in method `list`
- Operation group `RecommendationsOperations` added method `list_by_service_group`
- Operation group `RecommendationsOperations` added method `get_by_service_group`
- Operation group `RecommendationsOperations` added method `update_by_service_group`
- Operation group `RecommendationMetadataOperations` added parameter `filter` in method `list`
- Model `RecommendationProperties` added properties `criticality_score`, `criticality`, `score_changed_at`, `service_group_id` and `savings`
- Added model `ResourceRecommendationSavings`
- Added model `ResourceRecommendationSavingsDetails`
- Added enum `RecommendationListMode`

### Breaking Changes

- Module `azure.mgmt.advisor.types` no longer contains the `TypedDict` classes for models that are only returned by the service (`AdvisorScoreEntity`, `AdvisorScoreEntityProperties`, `ArmErrorResponse`, `ARMErrorResponseBody`, `AssessmentTypeResult`, `ErrorAdditionalInfo`, `ErrorDetail`, `ErrorResponse`, `MetadataEntity`, `MetadataEntityProperties`, `MetadataSupportedValueDetail`, `OperationDisplayInfo`, `OperationEntity`, `PredictionResponse`, `PredictionResponseProperties`, `RecommendationProperties`, `RecommendationPropertiesResourceWorkload`, `RecommendationPropertiesReview`, `ResiliencyReview`, `ResiliencyReviewProperties`, `ResourceMetadata`, `ResourceRecommendationBase`, `ScoreEntity`, `ShortDescription`, `TimeSeriesEntity`, `TrackedRecommendationProperties` and `WorkloadResult`). Operations still return the corresponding classes in `azure.mgmt.advisor.models`.

### Other Changes

- The generated operation group class `resiliencyReviewsOperations` keeps its lowercase name (pylint C4727 `client-incorrect-naming-convention`). This finding already exists in the released package and comes from the service spec.

## 10.0.0b2 (2026-07-07)

### Features Added

  - Client `AdvisorManagementClient` added parameter `cloud_setting` in method `__init__`
  - Client `AdvisorManagementClient` added method `predict`
  - Client `AdvisorManagementClient` added method `send_request`
  - Client `AdvisorManagementClient` added operation group `advisor_scores`
  - Client `AdvisorManagementClient` added operation group `assessments`
  - Client `AdvisorManagementClient` added operation group `resiliency_reviews`
  - Client `AdvisorManagementClient` added operation group `assessment_types`
  - Client `AdvisorManagementClient` added operation group `workloads`
  - Model `ConfigData` added property `system_data`
  - Model `ConfigData` moved instance variable `exclude`, `low_cpu_threshold` and `digests` under property `properties` whose type is `ConfigDataProperties`
  - Model `MetadataEntity` added property `system_data`
  - Model `MetadataEntity` moved instance variable `display_name`, `depends_on`, `applicable_scenarios` and `supported_values` under property `properties` whose type is `MetadataEntityProperties`
  - Model `Resource` added property `system_data`
  - Model `ResourceRecommendationBase` added property `system_data`
  - Model `ResourceRecommendationBase` moved instance variable `category`, `impact`, `impacted_field`, `impacted_value`, `last_updated`, `metadata`, `recommendation_type_id`, `short_description`, `suppression_ids`, `extended_properties`, `resource_metadata`, `description`, `label`, `learn_more_link`, `potential_benefits`, `actions`, `remediation` and `exposed_metadata_properties` under property `properties` whose type is `RecommendationProperties`
  - Model `SuppressionContract` added property `system_data`
  - Model `SuppressionContract` moved instance variable `suppression_id`, `ttl` and `expiration_time_stamp` under property `properties` whose type is `SuppressionProperties`
  - Added model `AdvisorScoreEntity`
  - Added model `AdvisorScoreEntityProperties`
  - Added enum `Aggregated`
  - Added model `AssessmentResult`
  - Added model `AssessmentResultProperties`
  - Added model `AssessmentTypeResult`
  - Added enum `Control`
  - Added enum `CreatedByType`
  - Added enum `Duration`
  - Added model `ErrorAdditionalInfo`
  - Added model `ErrorDetail`
  - Added model `ErrorResponse`
  - Added model `ExtensionResource`
  - Added model `PredictionRequest`
  - Added model `PredictionRequestProperties`
  - Added model `PredictionResponse`
  - Added model `PredictionResponseProperties`
  - Added enum `PredictionType`
  - Added enum `Priority`
  - Added model `ProxyResource`
  - Added enum `RecommendationDismissReason`
  - Added model `RecommendationPatchPayload`
  - Added model `RecommendationPropertiesResourceWorkload`
  - Added model `RecommendationPropertiesReview`
  - Added model `RecommendationStatePropertiesPayload`
  - Added enum `RecommendationStatus`
  - Added model `ResiliencyReview`
  - Added model `ResiliencyReviewProperties`
  - Added enum `ReviewStatus`
  - Added enum `Risk`
  - Added model `ScoreEntity`
  - Added model `SystemData`
  - Added model `TimeSeriesEntity`
  - Added model `TrackedRecommendationProperties`
  - Added model `WorkloadResult`
  - Operation group `RecommendationsOperations` added method `list_by_tenant`
  - Added operation group `AdvisorScoresOperations`
  - Added operation group `AssessmentTypesOperations`
  - Added operation group `AssessmentsOperations`
  - Added operation group `WorkloadsOperations`
  - Added operation group `resiliencyReviewsOperations`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. Please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - Method `RecommendationsOperations.list` changed its parameter `skip_token` from `positional_or_keyword` to `keyword_only`
  - Method `SuppressionsOperations.list` changed its parameter `skip_token` from `positional_or_keyword` to `keyword_only`

### Other Changes

  - Deleted model `ConfigurationListResult`/`MetadataEntityListResult`/`OperationEntityListResult`/`ResourceRecommendationBaseListResult`/`SuppressionContractListResult` which actually were not used by SDK users

## 9.0.1 (2026-05-13)

### Other Changes

  - Regenerated with latest code generator tool

## 10.0.0b1 (2022-10-28)

### Features Added

  - Model ResourceMetadata has a new parameter action
  - Model ResourceMetadata has a new parameter plural
  - Model ResourceMetadata has a new parameter singular
  - Model ResourceRecommendationBase has a new parameter actions
  - Model ResourceRecommendationBase has a new parameter description
  - Model ResourceRecommendationBase has a new parameter exposed_metadata_properties
  - Model ResourceRecommendationBase has a new parameter label
  - Model ResourceRecommendationBase has a new parameter learn_more_link
  - Model ResourceRecommendationBase has a new parameter potential_benefits
  - Model ResourceRecommendationBase has a new parameter remediation

### Breaking Changes

  - Model ResourceRecommendationBase no longer has parameter risk

## 9.0.0 (2020-12-22)

**Features**

  - Model SuppressionContract has a new parameter expiration_time_stamp

## 9.0.0b1 (2020-11-03)

This is beta preview version.

This version uses a next-generation code generator that introduces important breaking changes, but also important new features (like unified authentication and async programming).

**General breaking changes**

- Credential system has been completly revamped:

  - `azure.common.credentials` or `msrestazure.azure_active_directory` instances are no longer supported, use the `azure-identity` classes instead: https://pypi.org/project/azure-identity/
  - `credentials` parameter has been renamed `credential`

- The `config` attribute no longer exists on a client, configuration should be passed as kwarg. Example: `MyClient(credential, subscription_id, enable_logging=True)`. For a complete set of
  supported options, see the [parameters accept in init documentation of azure-core](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-core/CLIENT_LIBRARY_DEVELOPER.md#available-policies)
- You can't import a `version` module anymore, use `__version__` instead
- Operations that used to return a `msrest.polling.LROPoller` now returns a `azure.core.polling.LROPoller` and are prefixed with `begin_`.
- Exceptions tree have been simplified and most exceptions are now `azure.core.exceptions.HttpResponseError` (`CloudError` has been removed).
- Most of the operation kwarg have changed. Some of the most noticeable:

  - `raw` has been removed. Equivalent feature can be found using `cls`, a callback that will give access to internal HTTP response for advanced user
  - For a complete set of
  supported options, see the [parameters accept in Request documentation of azure-core](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-core/CLIENT_LIBRARY_DEVELOPER.md#available-policies)

**General new features**

- Type annotations support using `typing`. SDKs are mypy ready.
- This client has now stable and official support for async. Check the `aio` namespace of your package to find the async client.
- This client now support natively tracing library like OpenCensus or OpenTelemetry. See this [tracing quickstart](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/core/azure-core-tracing-opentelemetry) for an overview.

## 4.0.0 (2020-03-14)

**Features**

- Model ResourceRecommendationBase has a new parameter resource_metadata

**Breaking changes**

- Model ConfigData has a new signature

## 3.0.0 (2019-10-24)

**Features**

  - Added operation group RecommendationMetadataOperations

**General Breaking Changes**

This version uses a next-generation code generator that might introduce
breaking changes if from some import. In summary, some modules were
incorrectly visible/importable and have been renamed. This fixed several
issues caused by usage of classes that were not supposed to be used in
the first place. AdvisorManagementClient cannot be imported from
azure.mgmt.advisor.advisor_management_client anymore (import from
azure.mgmt.advisor works like before)
AdvisorManagementClientConfiguration import has been moved from
azure.mgmt.advisor.advisor_management_client to azure.mgmt.advisor A
model MyClass from a "models" sub-module cannot be imported anymore
using azure.mgmt.advisor.models.my_class (import from
azure.mgmt.advisor.models works like before) An operation class
MyClassOperations from an operations sub-module cannot be imported
anymore using azure.mgmt.advisor.operations.my_class_operations
(import from azure.mgmt.advisor.operations works like before) Last but
not least, HTTP connection pooling is now enabled by default. You should
always use a client as a context manager, or call close(), or use no
more than one client per process.

## 2.0.1 (2018-10-16)

**Bugfix**

  - Fix sdist broken in 2.0.0. No code change.

## 2.0.0 (2018-10-15)

**Features**

  - Model ResourceRecommendationBase has a new parameter
    extended_properties
  - Client class can be used as a context manager to keep the underlying
    HTTP session open for performance

**General Breaking changes**

This version uses a next-generation code generator that *might*
introduce breaking changes.

  - Model signatures now use only keyword-argument syntax. All
    positional arguments must be re-written as keyword-arguments. To
    keep auto-completion in most cases, models are now generated for
    Python 2 and Python 3. Python 3 uses the "*" syntax for
    keyword-only arguments.
  - Enum types now use the "str" mixin (class AzureEnum(str, Enum)) to
    improve the behavior when unrecognized enum values are encountered.
    While this is not a breaking change, the distinctions are important,
    and are documented here:
    <https://docs.python.org/3/library/enum.html#others> At a glance:
      - "is" should not be used at all.
      - "format" will return the string value, where "%s" string
        formatting will return `NameOfEnum.stringvalue`. Format syntax
        should be prefered.
  - New Long Running Operation:
      - Return type changes from
        `msrestazure.azure_operation.AzureOperationPoller` to
        `msrest.polling.LROPoller`. External API is the same.
      - Return type is now **always** a `msrest.polling.LROPoller`,
        regardless of the optional parameters used.
      - The behavior has changed when using `raw=True`. Instead of
        returning the initial call result as `ClientRawResponse`,
        without polling, now this returns an LROPoller. After polling,
        the final resource will be returned as a `ClientRawResponse`.
      - New `polling` parameter. The default behavior is
        `Polling=True` which will poll using ARM algorithm. When
        `Polling=False`, the response of the initial call will be
        returned without polling.
      - `polling` parameter accepts instances of subclasses of
        `msrest.polling.PollingMethod`.
      - `add_done_callback` will no longer raise if called after
        polling is finished, but will instead execute the callback right
        away.

**Note**

  - azure-mgmt-nspkg is not installed anymore on Python 3 (PEP420-based
    namespace package)

## 1.0.1 (2018-02-13)

  - Fix list_by_subscription return type
  - Fix list_by_resource_group return type

## 1.0.0 (2018-01-16)

  - GA Release

## 0.1.0 (2017-11-06)

  - Initial Release
