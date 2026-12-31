# Release History

## 1.3.4 (Unreleased)

### Features Added

### Breaking Changes

### Bugs Fixed

### Other Changes

## 1.3.3 (2026-12-30)

### Bugs Fixed

- Voice Live telemetry now records system instructions and completed response content only when content recording is enabled.

## 1.3.2 (2026-12-21)

### Bugs Fixed

- The async connection now raises `ConnectionClosed` with the server's close reason when the WebSocket is closed, instead of an empty reason ([#45555](https://github.com/Azure/azure-sdk-for-python/issues/45555)).
- A WebSocket `CLOSING` message now ends `recv()` and iteration with `ConnectionClosed`, instead of logging "Unexpected WebSocket message type" and raising a misleading code `1006` "Empty WebSocket frame" error ([#45555](https://github.com/Azure/azure-sdk-for-python/issues/45555)).
- Voice Live tracing now records only non-sensitive MCP tool metadata without changing the session or response configuration sent to the service.

## 1.3.1 (2026-10-23)

### Bugs Fixed

- WebSocket connections now reject HTTP redirects to prevent forwarding authentication headers to redirected endpoints.

### Other Changes

- The SDK now identifies Voice Live WebSocket connections through the `User-Agent` header and
  `x-ms-client-sdk` query parameter.

## 1.3.0 (2026-08-03)

### Features Added

- **Azure Realtime Native Voice Support**: Added `AzureRealtimeNativeVoice` and
  `AzureRealtimeNativeVoiceName`, and expanded `voice` fields to accept Azure realtime native voices.
- **Input Text Streaming Support**: Added `ClientEventInputTextDelta` and `ClientEventInputTextDone`
  for incrementally streaming text input into existing conversation items.
- **Hosted Agent Invocation Input**: Added `invoke_input` to `ResponseCreateParams` and
  `ServerEventResponseInvocationDelta` for hosted agent invocation passthrough data.
- **Echo Cancellation Configuration**: Added `EchoCancellationReferenceSource` and new
  `reference_source` / `channels` options on `AudioEchoCancellation` to support both the default
  server loopback reference path and client-provided stereo echo reference input.
- **Parallel Tool Call Control**: Added `parallel_tool_calls` to session models so callers can
  control whether tool calls may run in parallel.
- **Session Expiration**: Added `expires_at` to `ResponseSession`, a server-set `datetime` indicating
  when the session expires.

### Breaking Changes

- **Default API Version Update**: Changed the SDK default API version from `2026-06-01-preview` to
  the GA version `2026-07-15`. Pass `api_version="2026-06-01-preview"` explicitly to keep the previous
  default behavior.

### Bugs Fixed

- **Image Input Field Rename**: Renamed `RequestImageContentPart.url` to `image_url`. Update
  image input construction to use `image_url=` instead of `url=`.

### Other Changes

- **Removed Preview Features**: The following features introduced in `1.3.0b1` are not part of the GA
  release and have been removed:
  - **WebRTC Call Negotiation Support**: Removed `ClientEventRtcCallSdpCreate`,
    `ServerEventRtcCallSdpCreated`, `ServerEventRtcCallError`, and `RtcCallErrorDetails`.
  - **Audio Playback Lifecycle Events**: Removed `ServerEventOutputAudioBufferStarted` and
    `ServerEventOutputAudioBufferStopped`.
  - **Smart End-of-Turn Detection**: Removed `SmartEndOfTurnDetection`.

## 1.3.0b1 (2026-05-28)

### Features Added

- **Azure Realtime Native Voice Support**: Added `AzureRealtimeNativeVoice` and
  `AzureRealtimeNativeVoiceName`, and expanded `voice` fields to accept Azure realtime native voices.
- **WebRTC Call Negotiation Support**: Added `ClientEventRtcCallSdpCreate`, `ServerEventRtcCallSdpCreated`,
  `ServerEventRtcCallError`, and `RtcCallErrorDetails` for SDP-based WebRTC call setup.
- **Input Text Streaming Support**: Added `ClientEventInputTextDelta` and `ClientEventInputTextDone`
  for incrementally streaming text input into existing conversation items.
- **Hosted Agent Invocation Input**: Added `invoke_input` to `ResponseCreateParams` and
  `ServerEventResponseInvocationDelta` for hosted agent invocation passthrough data.
- **Audio Playback Lifecycle Events**: Added `ServerEventOutputAudioBufferStarted` and
  `ServerEventOutputAudioBufferStopped` to track model audio playback start and stop.
- **Echo Cancellation Configuration**: Added `EchoCancellationReferenceSource` and new
  `reference_source` / `channels` options on `AudioEchoCancellation` to support both the default
  server loopback reference path and client-provided stereo echo reference input.
- **Smart End-of-Turn Detection**: Added `SmartEndOfTurnDetection` as an audio-based end-of-turn
  detection option.
- **Parallel Tool Call Control**: Added `parallel_tool_calls` to session models so callers can
  control whether tool calls may run in parallel.

### Breaking Changes

- **Image Input Field Rename**: Renamed `RequestImageContentPart.url` to `image_url`. Update
  image input construction to use `image_url=` instead of `url=`.
- **Default API Version Update**: Changed the SDK default API version from `2026-04-10` to
  `2026-06-01-preview`. Pass `api_version="2026-04-10"` explicitly to keep the previous default
  behavior.

### Bug Fixes

- **Deserialization Improvements**: Improved XML model deserialization and common scalar header
  deserialization paths for better compatibility and lower overhead.

## 1.2.0 (2026-05-22)

### Features Added

- **Web Search & File Search**: Added support for built-in web search and file search tools:
  - New item types: `ResponseWebSearchCallItem`, `ResponseFileSearchCallItem`
  - New server events for web/file search lifecycle (`searching`, `in_progress`, `completed`)
  - New models: `ActionFind`, `ActionOpenPage`, `ActionSearch`, `ActionSearchSource`, `FileSearchResult`
  - New enum values: `ItemType.WEB_SEARCH_CALL`, `ItemType.FILE_SEARCH_CALL`
  - New `SessionIncludeOption` enum for controlling what data is included in session responses
- **MCP (Model Context Protocol) Support**: Added comprehensive support for Model Context Protocol integration:
  - `MCPServer` tool type for defining MCP server configurations with authorization, headers, and approval requirements
  - `MCPTool` model for representing MCP tool definitions with input schemas and annotations
  - `MCPApprovalType` enum for controlling approval workflows (`never`, `always`, or tool-specific)
  - New item types for MCP approval and call workflows
  - New server events for MCP tool listing, call lifecycle, and approval flows
- **Avatar Enhancements**:
  - Added `AzureAvatarVoiceSyncVoice` for avatar voice sync configuration
  - Added `ServerEventSessionAvatarSwitchToIdle` and `ServerEventSessionAvatarSwitchToSpeaking` events
  - Added `ServerEventResponseVideoDelta` for avatar video frame streaming
  - Added `ClientEventOutputAudioBufferClear` and `ServerEventOutputAudioBufferCleared` for output buffer management
  - Added `AvatarConfigTypes` enum with support for `video-avatar` and `photo-avatar` types
  - Added `AvatarOutputProtocol` enum for avatar streaming protocols (`webrtc`, `websocket`)
  - Added `Scene` model for controlling avatar zoom, position, rotation, and movement amplitude
  - Added `output_audit_audio` field to `AvatarConfig`
- **OpenTelemetry Tracing Support**: Added `VoiceLiveInstrumentor` for opt-in OpenTelemetry-based
  tracing of VoiceLive WebSocket connections, following Azure SDK and GenAI semantic conventions.
  - Enable via `AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING=true` environment variable
  - Content recording controlled by `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT`
  - Comprehensive session-level telemetry: session ID, audio format, first-token latency,
    turn count, interruption count, audio bytes sent/received, message size
  - Response & function call ID tracking for end-to-end tracing
  - Agent v2 telemetry with agent identity and configuration tracking
  - MCP telemetry with tool call and approval flow tracking
- **Agent Session Configuration**: Added flattened `connect()` keyword arguments for configuring Azure AI Foundry agents
  at connection time with `agent_name`, `project_name`, `agent_version`, `conversation_id`, and more
- **Transcription Improvements**:
  - Added `TranscriptionPhrase` and `TranscriptionWord` models for detailed transcription data
  - Added `ServerEventResponseAudioTranscriptAnnotationAdded` event
  - Added `gpt-4o-transcribe-diarize` and `mai-transcribe-1` transcription model support
- **Interim Response Configuration**: Added `StaticInterimResponseConfig` and `LlmInterimResponseConfig`
  for generating interim responses during latency or tool calls
- **Image Content Support**: Added `RequestImageContentPart` for image inputs in conversations
- **Reasoning Effort Control**: Added `reasoning_effort` field with `ReasoningEffort` enum
- **Response Metadata**: Added `metadata` field to `Response` and `ResponseCreateParams`
- **Server Warning Events**: Added `ServerEventWarning` for handling non-fatal warnings
- **Personal Voice Models**: Added `DragonHDOmniLatestNeural` and `MAI-Voice-1` model options
- **Enhanced OpenAI Voices**: Added `marin` and `cedar` voices to `OpenAIVoiceName` enum
- **Enhanced Azure Personal Voice**: Added `custom_lexicon_url`, `prefer_locales`, `locale`, `style`,
  `pitch`, `rate`, and `volume` properties
- **Pre-generated Assistant Messages**: Added `pre_generated_assistant_message` in `ResponseCreateParams`
- **Explicit Null Values**: Enhanced `RequestSession` to properly serialize explicitly set `None` values

### Breaking Changes

- Removed Foundry Agent Tool classes (`FoundryAgentTool`, `ResponseFoundryAgentCallItem`, etc.) —
  use flattened Azure AI Foundry keyword arguments with `connect()` instead
- **Audio Format Values**: Changed `OutputAudioFormat` enum values to use underscore format
  (`pcm16_8000hz`, `pcm16_16000hz`) instead of the previous hyphenated values.
  This is a breaking change for code that compares, persists, or serializes the raw enum values.
  Legacy hyphenated values continue to deserialize for backward compatibility.
- Renamed `AvatarConfig.type` field to `avatar_type` to avoid conflict with Python's built-in `type`

### Other Changes

- Updated default API version to `2026-04-10`

## 1.2.0b5 (2026-04-06)

### Features Added

- **OpenTelemetry Tracing Support**: Added `VoiceLiveInstrumentor` for opt-in OpenTelemetry-based
  tracing of VoiceLive WebSocket connections, following Azure SDK and GenAI semantic conventions
  (v1.34.0). Instrumentation covers connection lifecycle (`connect`, `close`), message send/receive,
  and captures voice-specific attributes (`gen_ai.voice.session_id`, `gen_ai.voice.event_type`).
  - Enable via `AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING=true` environment variable.
  - Content recording controlled by `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT`.
  - Aligned with `azure-ai-agents` / `azure-ai-projects` tracing model.
- **Enhanced Telemetry Tracking**: Added comprehensive session-level and per-message telemetry:
  - **Session ID**: Automatically captured from `session.created`/`session.updated` events and set on
    the parent connect span (`gen_ai.voice.session_id`).
  - **Audio format/codec**: Input and output audio formats extracted from `session.update` sends
    (`gen_ai.voice.input_audio_format`, `gen_ai.voice.output_audio_format`).
  - **First-token latency**: Time from `response.create` to first `response.audio.delta` or
    `response.text.delta`, recorded as `gen_ai.voice.first_token_latency_ms`.
    `response.text.delta` is used for latency detection only and is not tracked as a normal recv event.
  - **Turn count**: Number of completed responses (`response.done`) per session
    (`gen_ai.voice.turn_count`).
  - **Interruption count**: Number of `response.cancel` sends per session
    (`gen_ai.voice.interruption_count`).
  - **Audio bytes sent/received**: Total audio payload bytes transferred
    (`gen_ai.voice.audio_bytes_sent`, `gen_ai.voice.audio_bytes_received`).
  - **Message size**: WebSocket message size on each send/recv span
    (`gen_ai.voice.message_size`).
  - **Rate limit / error events**: Server `error` and `rate_limits.updated` events recorded as
    span events with error codes and rate limit details.
- **Response & Function Call ID Tracking**: All recv and send spans now carry correlation IDs for
  end-to-end tracing across events:
  - `gen_ai.response.id`, `gen_ai.conversation.id`, `gen_ai.voice.call_id`, `gen_ai.voice.item_id`,
    `gen_ai.voice.previous_item_id`, `gen_ai.voice.output_index` extracted from top-level and nested
    fields on every event span.
  - `gen_ai.response.finish_reasons` from `response.done` events (also propagated to the connect span).
- **Agent v2 Telemetry**: Added agent identity and configuration tracking on the connect span:
  - `gen_ai.agent.id` and `gen_ai.agent.thread_id` extracted from `session.created`/`session.updated`
    server events.
  - `gen_ai.agent.version` and `gen_ai.agent.project_name` from Azure AI Foundry `connect()` keyword arguments at connect time.
- **MCP (Model Context Protocol) Telemetry**: Added tracking for MCP tool calls and approval flows:
  - Per-event: `gen_ai.voice.mcp.server_label`, `gen_ai.voice.mcp.tool_name`,
    `gen_ai.voice.mcp.approval_request_id`, `gen_ai.voice.mcp.approve` on recv/send spans.
  - Session-level: `gen_ai.voice.mcp.call_count` and `gen_ai.voice.mcp.list_tools_count` counters
    flushed on session close.
  - Nested item extraction is guarded by event type to prevent forward-compatibility issues.

### Other Changes

- Updated default API version to `2026-01-01-preview`.

## 1.2.0b4 (2026-02-12)

### Features Added

- **Agent Session Configuration**: Added flattened `connect()` keyword arguments for configuring Azure AI Foundry agents at connection time:
  - `agent_name`: The name of the agent (required)
  - `project_name`: The Foundry project containing the agent (required)
  - `agent_version`: Optional version specification
  - `conversation_id`: Optional existing conversation ID to continue
  - `authentication_identity_client_id`: Optional client ID for authentication
  - `foundry_resource_override`: Optional Foundry resource override
- **Server Warning Events**: Added `ServerEventWarning` and `ServerEventWarningDetails` for handling non-fatal warnings from the service
- **New Event Type**: Added `ServerEventType.WARNING` for warning event handling

### Breaking Changes

- **Removed Foundry Agent Tools**: The following classes and enums related to Foundry agent tools have been removed:
  - `FoundryAgentTool` - Use flattened Azure AI Foundry keyword arguments with `connect()` instead
  - `ResponseFoundryAgentCallItem`
  - `FoundryAgentContextType` enum
  - `ToolType.FOUNDRY_AGENT` enum value
  - `ItemType.FOUNDRY_AGENT_CALL` enum value
  - `ServerEventResponseFoundryAgentCallArgumentsDelta`
  - `ServerEventResponseFoundryAgentCallArgumentsDone`
  - `ServerEventResponseFoundryAgentCallInProgress`
  - `ServerEventResponseFoundryAgentCallCompleted`
  - `ServerEventResponseFoundryAgentCallFailed`
  - Related `ServerEventType` enum values for Foundry agent events

## 1.2.0b3 (2026-02-02)

### Features Added

- **Support for Explicit Null Values**: Enhanced `RequestSession` to properly serialize explicitly set `None` values (e.g., `turn_detection=None` now correctly sends `"turn_detection": null` in the WebSocket message)
- **Interim Response Configuration**: Added support for interim response generation during latency or tool calls:
  - `StaticInterimResponseConfig` for static interim response texts that are randomly selected
  - `LlmInterimResponseConfig` for LLM-generated context-aware interim responses
  - `InterimResponseTrigger` enum with `latency` and `tool` triggers
  - `interim_response` field in `RequestSession` and `ResponseSession`
- **Foundry Agent Integration**: Added support for Azure AI Foundry agents:
  - `FoundryAgentTool` for defining Foundry agent configurations
  - `ResponseFoundryAgentCallItem` for Foundry agent call responses
  - `FoundryAgentContextType` enum for context management (`no_context`, `agent_context`)
  - Server events for Foundry agent call lifecycle: `ServerEventResponseFoundryAgentCallArgumentsDelta`, `ServerEventResponseFoundryAgentCallArgumentsDone`, `ServerEventResponseFoundryAgentCallInProgress`, `ServerEventResponseFoundryAgentCallCompleted`, `ServerEventResponseFoundryAgentCallFailed`
- **Reasoning Effort Control**: Added `reasoning_effort` field to `RequestSession`, `ResponseSession`, and `ResponseCreateParams` for controlling reasoning models effort levels with `ReasoningEffort` enum (`none`, `minimal`, `low`, `medium`, `high`, `xhigh`)
- **Response Metadata**: Added `metadata` field to `Response` and `ResponseCreateParams` for attaching up to 16 key-value pairs (max 64 chars for keys, 512 chars for values)
- **Array Encoding Support**: Enhanced serialization to support pipe, space, comma, and newline-delimited array encoding formats
- **Custom Text Normalization**: Added `custom_text_normalization_url` field to `AzureStandardVoice`, `AzureCustomVoice`, and `AzurePersonalVoice` for custom text normalization configurations
- **Avatar Scene Configuration**: Added `Scene` model for controlling avatar's zoom level, position (x/y), rotation (x/y/z pitch/yaw/roll), and movement amplitude in the video frame
- **Enhanced Avatar Configuration**: Added `scene` and `output_audit_audio` fields to `AvatarConfig` for scene control and audit audio forwarding via WebSocket

### Other Changes

- **Dependency Update**: Updated minimum `azure-core` version from 1.36.0 to 1.37.0
- **Security Enhancement**: Removed `eval()` usage in serialization utilities, replaced with explicit type checking for improved security
- **Serialization Improvements**: Enhanced model_base deserialization for mutable types and array-encoded strings

### Bug Fixes

- **Audio Format Values**: Fixed `OutputAudioFormat` enum values to use underscore format (`pcm16_8000hz`, `pcm16_16000hz`) instead of hyphenated format for consistency with wire protocol and backward compatibility

## 1.2.0b2 (2025-11-20)

### Features Added

- **Enhanced Avatar Configuration**: Expanded avatar functionality with new configuration options:
  - Added `AvatarConfigTypes` enum with support for `video-avatar` and `photo-avatar` types
  - Added `PhotoAvatarBaseModes` enum for photo avatar base models (e.g., `vasa-1`)
  - Added `AvatarOutputProtocol` enum for avatar streaming protocols (`webrtc`, `websocket`)
  - Enhanced `AvatarConfig` model with new properties: `type`, `model`, and `output_protocol`
- **Image Content Support**: Added support for image inputs in conversations:
  - New `RequestImageContentPart` model for including images in requests
  - New `RequestImageContentPartDetail` enum for controlling image detail levels (`auto`, `low`, `high`)
  - Added `INPUT_IMAGE` to `ContentPartType` enum
  - Enhanced token details models (`InputTokenDetails`, `CachedTokenDetails`) with `image_tokens` tracking
- **Enhanced OpenAI Voices**: Added new OpenAI voice options:
  - Added `marin` and `cedar` voices to `OpenAIVoiceName` enum
- **Extended Azure Personal Voice Configuration**: Enhanced `AzurePersonalVoice` with additional customization options:
  - Added support for custom lexicon via `custom_lexicon_url`
  - Added `prefer_locales` for locale preferences
  - Added `locale`, `style`, `pitch`, `rate`, and `volume` properties for fine-tuned voice control
- **Enhanced MCP Server Events**: Added completion status events for MCP tool calls:
  - `ServerEventResponseMcpCallInProgress` for tracking in-progress MCP calls
  - `ServerEventResponseMcpCallCompleted` for successful MCP call completion
  - `ServerEventResponseMcpCallFailed` for failed MCP calls
- **Pre-generated Assistant Messages**: Added support for pre-generated assistant messages in `ResponseCreateParams` via the `pre_generated_assistant_message` property

## 1.2.0b1 (2025-11-14)

### Features Added

- **MCP (Model Context Protocol) Support**: Added comprehensive support for Model Context Protocol integration:
  - `MCPServer` tool type for defining MCP server configurations with authorization, headers, and approval requirements
  - `MCPTool` model for representing MCP tool definitions with input schemas and annotations
  - `MCPApprovalType` enum for controlling approval workflows (`never`, `always`, or tool-specific)
  - New item types: `MCPApprovalResponseRequestItem`, `ResponseMCPApprovalRequestItem`, `ResponseMCPApprovalResponseItem`, `ResponseMCPCallItem`, and `ResponseMCPListToolItem`
  - New server events: `ServerEventMcpListToolsInProgress`, `ServerEventMcpListToolsCompleted`, `ServerEventMcpListToolsFailed`, `ServerEventResponseMcpCallArgumentsDelta`, and `ServerEventResponseMcpCallArgumentsDone`
  - Client event `MCP_APPROVAL_RESPONSE` for responding to approval requests
  - Enhanced `ItemType` enum with MCP-related types: `mcp_list_tools`, `mcp_call`, `mcp_approval_request`, and `mcp_approval_response`

## 1.1.0 (2025-11-03)

### Features Added

- Added support for Agent configuration through the new `AgentConfig` model
- Added `agent` field to `ResponseSession` model to support agent-based conversations
- The `AgentConfig` model includes properties for agent type, name, description, agent_id, and thread_id

## 1.1.0b1 (2025-10-06)

### Features Added

- **AgentConfig Support**: Re-introduced `AgentConfig` functionality with enhanced capabilities:
  - `AgentConfig` model added back to public API with full import and export support
  - `agent` field re-added to `ResponseSession` model for session-level agent configuration
  - Updated cross-language package mappings to include `AgentConfig` support
  - Provides foundation for advanced agent configuration scenarios

## 1.0.0 (2025-10-01)

### Features Added

- **Enhanced WebSocket Connection Options**: Significantly improved WebSocket connection configuration with transport-agnostic design:
  - Added new timeout configuration options: `receive_timeout`, `close_timeout`, and `handshake_timeout` for fine-grained control
  - Enhanced `compression` parameter to support both boolean and integer types for advanced zlib window configuration
  - Added `vendor_options` parameter for implementation-specific options passthrough (escape hatch for advanced users)
  - Improved documentation with clearer descriptions for all connection parameters
  - Better support for common aliases from other WebSocket ecosystems (`max_size`, `ping_interval`, etc.)
  - More robust option mapping with proper type conversion and safety checks
- **Enhanced Type Safety**: Improved type safety for content parts with proper enum usage:
  - `InputAudioContentPart`, `InputTextContentPart`, and `OutputTextContentPart` now use `ContentPartType` enum values instead of string literals
  - Better IntelliSense support and compile-time type checking for content part discriminators

### Breaking Changes

- **Improved Naming Conventions**: Updated model and enum names for better clarity and consistency:
  - `OAIVoice` enum renamed to `OpenAIVoiceName` for more descriptive naming
  - `ToolChoiceObject` model renamed to `ToolChoiceSelection` for better semantic meaning
  - `ToolChoiceFunctionObject` model renamed to `ToolChoiceFunctionSelection` for consistency
  - Updated type unions and imports to reflect the new naming conventions
  - Cross-language package mappings updated to maintain compatibility across SDKs
- **Session Model Architecture**: Separated `ResponseSession` and `RequestSession` models for better design clarity:
  - `ResponseSession` no longer inherits from `RequestSession` and now inherits directly from `_Model`
  - All session configuration fields are now explicitly defined in `ResponseSession` instead of being inherited
  - This provides clearer separation of concerns between request and response session configurations
  - May affect type checking and code that relied on the previous inheritance relationship
- **Model Cleanup**: Removed unused `AgentConfig` model and related fields from the public API:
  - `AgentConfig` class has been completely removed from imports and exports
  - `agent` field removed from `ResponseSession` model (including constructor parameter)
  - Updated cross-language package mappings to reflect the removal
- **Model Naming Convention Update**: Renamed `EOUDetection` to `EouDetection` for better naming consistency:
  - Class name changed from `EOUDetection` to `EouDetection` 
  - All inheritance relationships updated: `AzureSemanticDetection`, `AzureSemanticDetectionEn`, and `AzureSemanticDetectionMultilingual` now inherit from `EouDetection`
  - Type annotations updated in `AzureSemanticVad`, `AzureSemanticVadEn`, `AzureSemanticVadMultilingual`, and `ServerVad` classes
  - Import statements and exports updated to reflect the new naming
- **Enhanced Content Part Type Safety**: Content part discriminators now use enum values instead of string literals:
  - `InputAudioContentPart.type` now uses `ContentPartType.INPUT_AUDIO` instead of `"input_audio"`
  - `InputTextContentPart.type` now uses `ContentPartType.INPUT_TEXT` instead of `"input_text"`  
  - `OutputTextContentPart.type` now uses `ContentPartType.TEXT` instead of `"text"`

### Other Changes

- Initial GA release

## 1.0.0b5 (2025-09-26)

### Features Added

- **Enhanced Semantic Detection Type Safety**: Added new `EouThresholdLevel` enum for better type safety in end-of-utterance detection:
  - `LOW` for low sensitivity threshold level
  - `MEDIUM` for medium sensitivity threshold level  
  - `HIGH` for high sensitivity threshold level
  - `DEFAULT` for default sensitivity threshold level
- **Improved Semantic Detection Configuration**: Enhanced semantic detection classes with better type annotations:
  - `threshold_level` parameter now supports both string values and `EouThresholdLevel` enum
  - Cleaner type definitions for `AzureSemanticDetection`, `AzureSemanticDetectionEn`, and `AzureSemanticDetectionMultilingual`
  - Improved documentation for threshold level parameters
- **Comprehensive Unit Test Suite**: Added extensive unit test coverage with 200+ test cases covering:
  - All enum types and their functionality
  - Model creation, validation, and serialization
  - Async connection functionality with proper mocking
  - Client event handling and workflows
  - Voice configuration across all supported types
  - Message handling with content part hierarchy
  - Integration scenarios and real-world usage patterns
  - Recent changes validation and backwards compatibility
- **API Version Update**: Updated to API version `2025-10-01` (from `2025-05-01-preview`)
- **Enhanced Type Safety**: Added new `AzureVoiceType` enum with values for better Azure voice type categorization:
  - `AZURE_CUSTOM` for custom voice configurations
  - `AZURE_STANDARD` for standard voice configurations  
  - `AZURE_PERSONAL` for personal voice configurations
- **Improved Message Handling**: Added `MessageRole` enum for better role type safety in message items
- **Enhanced Model Documentation**: Comprehensive documentation improvements across all models:
  - Added detailed docstrings for model classes and their parameters
  - Enhanced enum value documentation with descriptions
  - Improved type annotations and parameter descriptions
- **Enhanced Semantic Detection**: Added improved configuration options for all semantic detection classes:
  - Added `threshold_level` parameter with options: `"low"`, `"medium"`, `"high"`, `"default"` (recommended over deprecated `threshold`)
  - Added `timeout_ms` parameter for timeout configuration in milliseconds (recommended over deprecated `timeout`)
- **Video Background Support**: Added new `Background` model for video background customization:
  - Support for solid color backgrounds in hex format (e.g., `#00FF00FF`)
  - Support for image URL backgrounds
  - Mutually exclusive color and image URL options
- **Enhanced Video Parameters**: Extended `VideoParams` model with:
  - `background` parameter for configuring video backgrounds using the new `Background` model
  - `gop_size` parameter for Group of Pictures (GOP) size control, affecting compression efficiency and seeking performance
- **Improved Type Safety**: Added `TurnDetectionType` enum for better type safety and IntelliSense support
- **Package Structure Modernization**: Simplified package initialization with namespace package support
- **Enhanced Error Handling**: Added `ConnectionError` and `ConnectionClosed` exception classes to the async API for better WebSocket error management

### Breaking Changes

- **Cross-Language Package Identity Update**: Updated package ID from `VoiceLive` to `VoiceLive.WebSocket` for better cross-language consistency
- **Model Refactoring**: 
  - Renamed `UserContentPart` to `MessageContentPart` for clearer content part hierarchy
  - All message items now require a `content` field with list of `MessageContentPart` objects
  - `OutputTextContentPart` now inherits from `MessageContentPart` instead of being standalone
- **Enhanced Type Safety**: 
  - Azure voice classes now use `AzureVoiceType` enum discriminators instead of string literals
  - Message role discriminators now use `MessageRole` enum values for better type safety
- **Removed Deprecated Parameters**: Completely removed deprecated parameters from semantic detection classes:
  - Removed `threshold` parameter from all semantic detection classes (`AzureSemanticDetection`, `AzureSemanticDetectionEn`, `AzureSemanticDetectionMultilingual`)
  - Removed `timeout` parameter from all semantic detection classes
  - Users must now use `threshold_level` and `timeout_ms` parameters respectively
- **Removed Synchronous API**: Completely removed synchronous WebSocket operations to focus exclusively on async patterns:
  - Removed sync `connect()` function and sync `VoiceLiveConnection` class from main patch implementation
  - Removed sync `basic_voice_assistant.py` sample (only async version remains)
  - Simplified sync patch to minimal structure with empty exports
  - All functionality now available only through async patterns
- **Updated Dependencies**: Modified package dependencies to reflect async-only architecture:
  - Moved `aiohttp>=3.9.0,<4.0.0` from optional to required dependency
  - Removed `websockets` optional dependency as sync API no longer exists
  - Removed optional dependency groups `websockets`, `aiohttp`, and `all-websockets`
- **Model Rename**:
  - Renamed `AudioInputTranscriptionSettings` to `AudioInputTranscriptionOptions` for consistency with naming conventions
  - Renamed `AzureMultilingualSemanticVad` to `AzureSemanticVadMultilingual` for naming consistency with other multilingual variants
- **Enhanced Type Safety**: Turn detection discriminator types now use enum values instead of string literals for better type safety

### Bug Fixes

- **Serialization Improvements**: Fixed type casting issue in serialization utilities for better enum handling and type safety

### Other Changes

- **Testing Infrastructure**: Added comprehensive unit test suite with extensive coverage:
  - 8 main test files with 200+ individual test methods
  - Tests for all enums, models, async operations, client events, voice configurations, and message handling
  - Integration tests covering real-world scenarios and recent changes
  - Proper mocking for async WebSocket connections
  - Backwards compatibility validation
  - Test coverage for all recent changes and enhancements
- **API Documentation**: Updated API view properties to reflect model structure changes, new enums, and cross-language package identity
- **Documentation Updates**: Comprehensive updates to all markdown documentation:
  - Updated README.md to reflect async-only nature with updated examples and installation instructions
  - Updated samples README.md to remove sync sample references
  - Enhanced BASIC_VOICE_ASSISTANT.md with comprehensive async implementation guide
  - Added MIGRATION_GUIDE.md for users upgrading from previous versions

## 1.0.0b4 (2025-09-19)

### Features Added

- **Personal Voice Models**: Added `PersonalVoiceModels` enum with support for `DragonLatestNeural`, `PhoenixLatestNeural`, and `PhoenixV2Neural` models
- **Enhanced Animation Support**: Added comprehensive server event classes for animation blendshapes and viseme handling:
  - `ServerEventResponseAnimationBlendshapeDelta` and `ServerEventResponseAnimationBlendshapeDone`
  - `ServerEventResponseAnimationVisemeDelta` and `ServerEventResponseAnimationVisemeDone`
- **Audio Timestamp Events**: Added `ServerEventResponseAudioTimestampDelta` and `ServerEventResponseAudioTimestampDone` for better audio timing control
- **Improved Error Handling**: Added `ErrorResponse` class for better error management
- **Enhanced Base Classes**: Added `ConversationItemBase` and `SessionBase` for better code organization and inheritance
- **Token Usage Improvements**: Renamed `Usage` to `TokenUsage` for better clarity
- **Audio Format Improvements**: Reorganized audio format enums with separate `InputAudioFormat` and `OutputAudioFormat` enums for better clarity
- **Enhanced Output Audio Format Support**: Added more granular output audio format options including specific sampling rates (8kHz, 16kHz) for PCM16

### Breaking Changes

- **Model Cleanup**: Removed experimental classes `AzurePlatformVoice`, `LLMVoice`, `AzureSemanticVadServer`, `InputAudio`, `NoTurnDetection`, and `ToolChoiceFunctionObjectFunction`
- **Class Rename**: Renamed `Usage` class to `TokenUsage` for better clarity
- **Enum Reorganization**:
  - Replaced `AudioFormat` enum with separate `InputAudioFormat` and `OutputAudioFormat` enums
  - Removed `Phi4mmVoice` enum
  - Removed `EMOTION` value from `AnimationOutputType` enum
  - Removed `IN_PROGRESS` value from `ItemParamStatus` enum
- **Server Events**: Removed `RESPONSE_EMOTION_HYPOTHESIS` from `ServerEventType` enum

### Other Changes

- **Package Structure**: Simplified package initialization with namespace package support
- **Sample Updates**: Improved basic voice assistant samples
- **Code Optimization**: Streamlined model definitions with significant code reduction
- **API Configuration**: Updated API view properties for better tooling support

## 1.0.0b3 (2025-09-17)

### Features Added

- **Transcription improvement**: Added phrase list
- **New Voice Types**: Added `AzurePlatformVoice` and `LLMVoice` classes
- **Enhanced Speech Detection**: Added `AzureSemanticVadServer` class
- **Improved Function Calling**: Enhanced async function calling sample with better error handling
- **English-Specific Detection**: Added `AzureSemanticDetectionEn` class for optimized English-only semantic end-of-utterance detection
- **English-Specific Voice Activity Detection**: Added `AzureSemanticVadEn` class for enhanced English-only voice activity detection

### Breaking Changes

- **Transcription**: Removed `custom_model` and `enabled` from `AudioInputTranscriptionSettings`.
- **Async Authentication**: Fixed credential handling for async scenarios
- **Model Serialization**: Improved error handling and deserialization

### Other Changes

- **Code Modernization**: Updated type annotations throughout

## 1.0.0b2 (2025-09-10)

### Features Added

- Async function call

### Bugs Fixed

- Fixed function calling: ensure `FunctionCallOutputItem.output` is properly serialized as a JSON string before sending to the service.

## 1.0.0b1 (2025-08-28)

### Features Added

- Added WebSocket connection support through `connect()`.
- Added `VoiceLiveConnection` for managing WebSocket connections.
- Added models of Voice Live preview.
- Added WebSocket-based examples in the samples directory.

### Other Changes

- Initial preview release.
