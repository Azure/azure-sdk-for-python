# pylint: disable=line-too-long
# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------
from typing import Dict, List, Optional, Union, TYPE_CHECKING
from typing_extensions import Literal

from ._generated.models import (
    CallLocator,
    WebSocketMediaStreamingOptions as WebSocketMediaStreamingOptionsRest,
    WebSocketTranscriptionOptions as WebSocketTranscriptionOptionsRest,
    FileSource as FileSourceInternal,
    TextSource as TextSourceInternal,
    SsmlSource as SsmlSourceInternal,
    PlaySource as PlaySourceInternal,
    Choice as ChoiceInternal,
    ChannelAffinity as ChannelAffinityInternal,
    MediaStreamingSubscription as MediaStreamingSubscriptionInternal,
    TranscriptionSubscription as TranscriptionSubscriptionInternal,
    PiiRedactionOptions as PiiRedactionOptionsInternal,
    TeamsPhoneCallDetails as TeamsPhoneCallDetailsInternal,
    SummarizationOptions as SummarizationOptionsInternal,
    TeamsPhoneCallerDetails as TeamsPhoneCallerDetailsInternal,
    TeamsPhoneSourceDetails as TeamsPhoneSourceDetailsInternal,
    DtmfConfigurationOptions as DtmfConfigurationOptionsInternal
)
from ._shared.models import (
    CommunicationIdentifier,
    PhoneNumberIdentifier,
)
from ._generated.models._enums import PlaySourceType, RedactionType
from ._generated.models._enums import RecordingStorageKind
from ._utils import (
    deserialize_phone_identifier,
    deserialize_identifier,
    deserialize_comm_user_identifier,
    serialize_identifier,
)

if TYPE_CHECKING:
    from ._generated.models._enums import (
        MediaStreamingSubscriptionState,
        StreamingTransportType,
        MediaStreamingContentType,
        MediaStreamingAudioChannelType,
        TranscriptionSubscriptionState,
        TranscriptionResultType,
        CallConnectionState,
        RecordingState,
        RecordingKind,
        VoiceKind,
        DtmfTone,
        AudioFormat,
    )
    from ._generated.models import (
        CallParticipant as CallParticipantRest,
        CallConnectionProperties as CallConnectionPropertiesRest,
        AddParticipantResponse as AddParticipantResultRest,
        RemoveParticipantResponse as RemoveParticipantResultRest,
        TransferCallResponse as TransferParticipantResultRest,
        RecordingStateResponse as RecordingStateResultRest,
        MuteParticipantsResult as MuteParticipantsResultRest,
        SendDtmfTonesResult as SendDtmfTonesResultRest,
        CancelAddParticipantResponse as CancelAddParticipantResultRest,
        MoveParticipantsResponse as MoveParticipantsResponseRest,
    )


class CallInvite:
    """Details of call invitation for outgoing call.

    **DEPRECATED**: This model has been deprecated and will be removed from future releases.
    Please pass in the target `CommunicateIdentifier` directly.

    :param target: Target's identity.
    :type target: ~azure.communication.callautomation.CommunicationIdentifier
    :keyword source_caller_id_number: Caller's phone number identifier.
     Required for PSTN outbound call.
    :paramtype source_caller_id_number: ~azure.communication.callautomation.PhoneNumberIdentifier
    :keyword source_display_name: Set display name for caller
    :paramtype source_display_name: str
    """

    target: CommunicationIdentifier
    """Target's identity."""
    source_caller_id_number: Optional[PhoneNumberIdentifier]
    """ Caller's phone number identifier. Required for PSTN outbound call."""
    source_display_name: Optional[str]
    """Display name for caller"""

    def __init__(  # pylint: disable=unused-argument
        self,
        target: CommunicationIdentifier,
        *,
        source_caller_id_number: Optional[PhoneNumberIdentifier] = None,
        source_display_name: Optional[str] = None,
        **kwargs,
    ):
        self.target = target
        self.source_caller_id_number = source_caller_id_number
        self.source_display_name = source_display_name


class RoomCallLocator:
    """The locator to locate ongoing call, using room id.
    **DEPRECATED**: This model has been deprecated and will be removed from future releases.
    Please pass in the `room_id` directly.
    :param room_id: The room id of ongoing call.
    :type room_id: str
    """

    room_id: str
    """The acs room id of ongoing call."""
    kind: str = "roomCallLocator"
    """This is for locating the call with acs room id."""

    def __init__(self, room_id: str, **kwargs):  # pylint: disable=unused-argument
        self.room_id = room_id
        self.kind = "roomCallLocator"

    def _to_generated(self):
        return CallLocator(kind=self.kind, room_id=self.room_id)


class ServerCallLocator:
    """The locator to locate ongoing call, using server call id.

    **DEPRECATED**: This model has been deprecated and will be removed from future releases.
    Please pass in the `server_call_id` directly.

    :param server_call_id: The server call id of ongoing call.
    :type server_call_id: str
    """

    server_call_id: str
    """The server call id of ongoing call."""
    kind: str = "serverCallLocator"
    """This is for locating the call with server call id."""

    def __init__(self, server_call_id: str, **kwargs):  # pylint: disable=unused-argument
        self.server_call_id = server_call_id
        self.kind = "serverCallLocator"

    def _to_generated(self):
        return CallLocator(kind=self.kind, server_call_id=self.server_call_id)


class GroupCallLocator:
    """The locator to locate ongoing call, using group call id.

    **DEPRECATED**: This model has been deprecated and will be removed from future releases.
    Please pass in the `group_call_id` directly.

    :param group_call_id: The group call id of ongoing call.
    :type group_call_id: str
    """

    group_call_id: str
    """The group call id of ongoing call."""
    kind: str = "groupCallLocator"
    """This is for locating the call with group call id."""

    def __init__(self, group_call_id: str, **kwargs):  # pylint: disable=unused-argument
        self.group_call_id = group_call_id
        self.kind = "groupCallLocator"

    def _to_generated(self):
        return CallLocator(kind=self.kind, group_call_id=self.group_call_id)


class RecordingStorage:
    """Recording Storage for the recording.
    :param kind: Defines the kind of external storage.
    :type kind: str
    """

    kind: str
    """The recording storage kind"""


class AzureCommunicationsRecordingStorage(RecordingStorage):
    """
    Recording Storage for the recording.
    :param kind: Defines the kind of external storage.
    :type kind: ~azure.communication.callautomation.RecordingStorageKind or str
    """

    # This is intended to be read-only
    kind: Literal[  # type: ignore[reportIncompatibleVariableOverride]
        RecordingStorageKind.AZURE_COMMUNICATION_SERVICES
    ] = RecordingStorageKind.AZURE_COMMUNICATION_SERVICES
    """The kind of recording storage is set to AZURE_COMMUNICATION_SERVICES"""


class AzureBlobContainerRecordingStorage(RecordingStorage):
    """Recording Storage for the recording.
    :param kind: Defines the kind of external storage.
    :type kind: ~azure.communication.callautomation.RecordingStorageKind or str
    :param container_url: Defines the kind of external storage. Required.
    :type container_url: str
    """

    # This is intended to be read-only
    kind: Literal[RecordingStorageKind.AZURE_BLOB_STORAGE] = (  # type: ignore[reportIncompatibleVariableOverride]
        RecordingStorageKind.AZURE_BLOB_STORAGE
    )
    """The kind of recording storage is set to AZURE_BLOB_STORAGE"""
    container_url: str
    """The container url for the AZURE_BLOB_STORAGE type"""

    def __init__(self, container_url: str):
        self.container_url = container_url


class ChannelAffinity:
    """Channel affinity for a participant.

    All required parameters must be populated in order to send to Azure.

    :param target_participant: The identifier for the participant whose bitstream will be written to the
     channel represented by the channel number. Required.
    :type target_participant: ~azure.communication.callautomation.CommunicationIdentifier
    :param channel: Channel number to which bitstream from a particular participant will be written.
    :type channel: int
    """

    target_participant: CommunicationIdentifier
    """The identifier for the participant whose bitstream will be written to the
     channel represented by the channel number. Required."""
    channel: int
    """ Channel number to which bitstream from a particular participant will be written."""

    def __init__(self, target_participant: CommunicationIdentifier, channel: int):
        self.target_participant = target_participant
        self.channel = channel

    def _to_generated(self):
        return ChannelAffinityInternal(participant=serialize_identifier(self.target_participant), channel=self.channel)


class FileSource:
    """Media file source of URL to be played in action such as Play media.

    :param url: Url for the audio file to be played.
    :type url: str
    :keyword play_source_cache_id: Cached source id of the play media, if it exists.
    :paramtype play_source_cache_id: str
    """

    url: str
    """Url for the audio file to be played."""
    play_source_cache_id: Optional[str]
    """Cached source id of the play media, if it exists."""

    def __init__(self, url: str, *, play_source_cache_id: Optional[str] = None):
        self.url = url
        self.play_source_cache_id = play_source_cache_id

    def _to_generated(self):
        return PlaySourceInternal(
            kind=PlaySourceType.FILE,
            file=FileSourceInternal(uri=self.url),
            play_source_cache_id=self.play_source_cache_id,
        )


class TextSource:
    """TextSource to be played in actions such as Play media.

    :keyword text: Text for the cognitive service to be played. Required.
    :paramtype text: str
    :keyword source_locale: Source language locale to be played. Refer to available locales here:
        https://learn.microsoft.com/azure/cognitive-services/speech-service/language-support?tabs=stt-tts
    :paramtype source_locale: str
    :keyword voice_kind: Voice kind type. Known values are: "male" and "female".
    :paramtype voice_kind: str or ~azure.communication.callautomation.VoiceKind
    :keyword voice_name: Voice name to be played. Refer to available Text-to-speech voices here:
        https://learn.microsoft.com/azure/cognitive-services/speech-service/language-support?tabs=stt-tts
    :paramtype voice_name: str
    :keyword play_source_cache_id: Cached source id of the play media, if it exists.
    :paramtype play_source_cache_id: str
    :keyword custom_voice_endpoint_id: Endpoint where the custom voice was deployed.
    :paramtype custom_voice_endpoint_id: str
    """

    text: str
    """Text for the cognitive service to be played."""
    source_locale: Optional[str]
    """Source language locale to be played. Refer to available locales here:
        https://learn.microsoft.com/azure/cognitive-services/speech-service/language-support?tabs=stt-tts"""
    voice_kind: Optional[Union[str, "VoiceKind"]]
    """Voice kind type. Known values are: "male" and "female"."""
    voice_name: Optional[str]
    """Voice name to be played. Refer to available Text-to-speech voices here:
        https://learn.microsoft.com/azure/cognitive-services/speech-service/language-support?tabs=stt-tts"""
    play_source_cache_id: Optional[str]
    """Cached source id of the play media, if it exists."""
    custom_voice_endpoint_id: Optional[str]
    """Endpoint where the custom voice was deployed."""

    def __init__(
        self,
        *,
        text: str,
        source_locale: Optional[str] = None,
        voice_kind: Optional[Union[str, "VoiceKind"]] = None,
        voice_name: Optional[str] = None,
        play_source_cache_id: Optional[str] = None,
        custom_voice_endpoint_id: Optional[str] = None,
    ):
        self.text = text
        self.source_locale = source_locale
        self.voice_kind = voice_kind
        self.voice_name = voice_name
        self.play_source_cache_id = play_source_cache_id
        self.custom_voice_endpoint_id = custom_voice_endpoint_id

    def _to_generated(self):
        return PlaySourceInternal(
            kind=PlaySourceType.TEXT,
            text=TextSourceInternal(
                text=self.text,
                source_locale=self.source_locale,
                voice_kind=self.voice_kind,
                voice_name=self.voice_name,
                custom_voice_endpoint_id=self.custom_voice_endpoint_id,
            ),
            play_source_cache_id=self.play_source_cache_id,
        )


class SsmlSource:
    """SsmlSource to be played in actions such as Play media.

    :keyword ssml_text: Ssml string for the cognitive service to be played. Required.
    :paramtype ssml_text: str
    :keyword play_source_cache_id: Cached source id of the play media, if it exists.
    :paramtype play_source_cache_id: str
    :keyword custom_voice_endpoint_id: Endpoint id where the custom voice model is deployed.
    :paramtype custom_voice_endpoint_id: str
    """

    ssml_text: str
    """Ssml string for the cognitive service to be played."""
    play_source_cache_id: Optional[str]
    """Cached source id of the play media, if it exists."""
    custom_voice_endpoint_id: Optional[str]
    """Endpoint where the custom voice model was deployed."""

    def __init__(
        self,
        *,
        ssml_text: str,
        play_source_cache_id: Optional[str] = None,
        custom_voice_endpoint_id: Optional[str] = None,
    ):
        self.ssml_text = ssml_text
        self.play_source_cache_id = play_source_cache_id
        self.custom_voice_endpoint_id = custom_voice_endpoint_id

    def _to_generated(self):
        return PlaySourceInternal(
            kind=PlaySourceType.SSML,
            ssml=SsmlSourceInternal(ssml_text=self.ssml_text, custom_voice_endpoint_id=self.custom_voice_endpoint_id),
            play_source_cache_id=self.play_source_cache_id,
        )


class MediaStreamingOptions:
    """Configuration of Media streaming.

    :param transport_url: Transport URL for media streaming.
    :type transport_url: str
    :param transport_type: The type of transport to be used for media streaming.
    :type transport_type: str or ~azure.communication.callautomation.StreamingTransport
    :param content_type: Content type to stream, eg. audio, audio/video.
    :type content_type: str or ~azure.communication.callautomation.MediaStreamingContentType
    :param audio_channel_type: Audio channel type to stream, eg. unmixed audio, mixed audio.
    :type audio_channel_type: str or ~azure.communication.callautomation.MediaStreamingAudioChannelType
    :keyword start_media_streaming: Determines if the media streaming should be started immediately
     after call is answered or not. Required.
    :paramtype start_media_streaming: bool
    :param enable_bidirectional: A value indicating whether bidirectional streaming is enabled
    :type enable_bidirectional: bool
    :param audio_format: Specifies the audio format used for encoding
    :type audio_format: ~azure.communication.callautomation.AudioFormat
    """

    transport_url: str
    """Transport URL for media streaming."""
    transport_type: Union[str, "StreamingTransportType"]
    """The type of transport to be used for media streaming."""
    content_type: Union[str, "MediaStreamingContentType"]
    """Content type to stream, eg. audio, audio/video."""
    audio_channel_type: Union[str, "MediaStreamingAudioChannelType"]
    """Audio channel type to stream, eg. unmixed audio, mixed audio."""
    start_media_streaming: Optional[bool] = None
    """Determines if the media streaming should be started immediately
     after call is answered or not"""
    enable_bidirectional: Optional[bool] = None
    """A value indicating whether bidirectional streaming is enabled"""
    audio_format: Optional[Union[str, "AudioFormat"]] = None
    """Specifies the audio format used for encoding."""
    enable_dtmf_tones: Optional[bool] = None
    """A value that indicates whether to stream the DTMF tones."""

    def __init__(
        self,
        *,
        transport_url: str,
        transport_type: Union[str, "StreamingTransportType"],
        content_type: Union[str, "MediaStreamingContentType"],
        audio_channel_type: Union[str, "MediaStreamingAudioChannelType"],
        start_media_streaming: Optional[bool] = None,
        enable_bidirectional: Optional[bool] = None,
        audio_format: Optional[Union[str, "AudioFormat"]] = None,
        enable_dtmf_tones: Optional[bool] = None,
    ):
        self.transport_url = transport_url
        self.transport_type = transport_type
        self.content_type = content_type
        self.audio_channel_type = audio_channel_type
        self.start_media_streaming = start_media_streaming
        self.enable_bidirectional = enable_bidirectional
        self.audio_format = audio_format
        self.enable_dtmf_tones = enable_dtmf_tones

    def _to_generated(self):
        return WebSocketMediaStreamingOptionsRest(
            transport_url=self.transport_url,
            transport_type=self.transport_type,
            content_type=self.content_type,
            audio_channel_type=self.audio_channel_type,
            start_media_streaming=self.start_media_streaming,
            enable_bidirectional=self.enable_bidirectional,
            audio_format=self.audio_format,
            enable_dtmf_tones=self.enable_dtmf_tones,
        )


class TranscriptionOptions:
    """Configuration of live transcription.

    :param transport_url: Transport URL for live transcription. Required.
    :type transport_url: str
    :param transport_type: The type of transport to be used for live transcription, eg. Websocket.
     Required. "websocket"
    :type transport_type: str or ~azure.communication.callautomation.StreamingTransportType
    :param locale: Defines the locale for the data e.g en-CA, en-AU.
    :type locale: str
    :param start_transcription: Determines if the transcription should be started immediately after
     call is answered or not. Required.
    :type start_transcription: bool
    :param speech_recognition_model_endpoint_id: Endpoint where the custom model was deployed
    :type speech_recognition_model_endpoint_id: str
    :param enable_intermediate_results: Enables intermediate results for the transcribed speech
    :type enable_intermediate_results: bool
    """

    transport_url: str
    """Transport URL for live transcription."""
    transport_type: Union[str, "StreamingTransportType"]
    """The type of transport to be used for live transcription."""
    locale: Optional[str] = None
    """Defines the locale for the data."""
    start_transcription: bool
    """Determines if the transcription should be started immediately after call is answered or not."""
    speech_recognition_model_endpoint_id: Optional[str] = None
    """Endpoint where the custom model was deployed."""
    enable_intermediate_results: Optional[bool] = None
    """Enables intermediate results for the transcribed speech."""
    pii_redaction: Optional["PiiRedactionOptions"] = None
    """PII redaction configuration options."""
    enable_sentiment_analysis: Optional[bool] = None
    """Indicating if sentiment analysis should be used."""
    locales: Optional[List[str]] = None
    """List of languages for Language Identification."""
    summarization: Optional["SummarizationOptions"] = None
    """Summarization configuration options."""

    def __init__(
        self,
        *,
        transport_url: str,
        transport_type: Union[str, "StreamingTransportType"],
        start_transcription: bool,
        locale: Optional[str] = None,
        speech_recognition_model_endpoint_id: Optional[str] = None,
        enable_intermediate_results: Optional[bool] = None,
        pii_redaction: Optional["PiiRedactionOptions"] = None,
        enable_sentiment_analysis: Optional[bool] = None,
        locales: Optional[List[str]] = None,
        summarization: Optional["SummarizationOptions"] = None,
    ):
        self.transport_url = transport_url
        self.transport_type = transport_type
        self.locale = locale
        self.start_transcription = start_transcription
        self.speech_recognition_model_endpoint_id = speech_recognition_model_endpoint_id
        self.enable_intermediate_results = enable_intermediate_results
        self.pii_redaction=pii_redaction
        self.enable_sentiment_analysis=enable_sentiment_analysis
        self.locales=locales
        self.summarization=summarization

    def _to_generated(self):
        return WebSocketTranscriptionOptionsRest(
            transport_url=self.transport_url,
            transport_type=self.transport_type,
            locale=self.locale,
            start_transcription=self.start_transcription,
            speech_model_endpoint_id=self.speech_recognition_model_endpoint_id,
            enable_intermediate_results=self.enable_intermediate_results,
            pii_redaction_options=self.pii_redaction._to_generated() if self.pii_redaction else None, # pylint:disable=protected-access
            enable_sentiment_analysis=self.enable_sentiment_analysis,
            locales=self.locales,
            summarization_options=self.summarization._to_generated() if self.summarization else None # pylint:disable=protected-access
        )


class MediaStreamingSubscription:
    """Media streaming Subscription Object.

    :keyword id: Subscription Id.
    :paramtype id: str
    :keyword state: Media streaming subscription state. Known values are: "disabled", "inactive", and
     "active".
    :paramtype state: str or
     ~azure.communication.callautomation.MediaStreamingSubscriptionState
    :keyword subscribed_content_types: Subscribed media streaming content types.
    :paramtype subscribed_content_types: list[str or
     ~azure.communication.callautomation.MediaStreamingContentType]
    """

    id: Optional[str]
    """Subscription Id."""
    state: Optional[Union[str, "MediaStreamingSubscriptionState"]]
    """Media streaming subscription state."""
    subscribed_content_types: Optional[List[Union[str, "MediaStreamingContentType"]]]
    """Subscribed media streaming content types."""

    def __init__(
        self,
        *,
        id: Optional[str] = None,  # pylint: disable=redefined-builtin
        state: Optional[Union[str, "MediaStreamingSubscriptionState"]] = None,
        subscribed_content_types: Optional[List[Union[str, "MediaStreamingContentType"]]] = None,
    ) -> None:
        """
        :keyword id: Subscription Id.
        :paramtype id: str
        :keyword state: Media streaming subscription state. Known values are: "disabled", "inactive",
         and "active".
        :paramtype state: str or
         ~azure.communication.callautomation.MediaStreamingSubscriptionState
        :keyword subscribed_content_types: Subscribed media streaming content types.
        :paramtype subscribed_content_types: list[str or
         ~azure.communication.callautomation.MediaStreamingContentType]
        """

        self.id = id
        self.state = state
        self.subscribed_content_types = subscribed_content_types

    def _to_generated(self):
        return MediaStreamingSubscriptionInternal(
            id=self.id,
            state=self.state,
            subscribed_content_types=self.subscribed_content_types,
        )


class TranscriptionSubscription:
    """Transcription Subscription Object.

    :keyword id: Subscription Id.
    :paramtype id: str
    :keyword state: Transcription subscription state. Known values are: "disabled", "inactive", and
     "active".
    :paramtype state: str or
     ~azure.communication.callautomation.TranscriptionSubscriptionState
    :keyword subscribed_result_types: Subscribed transcription result types.
    :paramtype subscribed_result_types: list[str or
     ~azure.communication.callautomation.TranscriptionResultType]
    """

    id: Optional[str]
    """Subscription Id."""
    state: Optional[Union[str, "TranscriptionSubscriptionState"]]
    """Transcription subscription state."""
    subscribed_result_types: Optional[List[Union[str, "TranscriptionResultType"]]]
    """Subscribed transcription result types."""
    locale: Optional[str]
    """Specifies the locale used for transcription, e.g., en-CA or en-AU."""

    def __init__(
        self,
        *,
        id: Optional[str] = None,  # pylint: disable=redefined-builtin
        state: Optional[Union[str, "TranscriptionSubscriptionState"]] = None,
        subscribed_result_types: Optional[List[Union[str, "TranscriptionResultType"]]] = None,
        locale: Optional[str] = None,
    ) -> None:
        self.id = id
        self.state = state
        self.subscribed_result_types = subscribed_result_types
        self.locale = locale

    def _to_generated(self):
        return TranscriptionSubscriptionInternal(
            id=self.id, state=self.state, subscribed_result_types=self.subscribed_result_types, locale=self.locale
        )


class CallConnectionProperties:  # pylint: disable=too-many-instance-attributes
    """Detailed properties of the call.

    :keyword call_connection_id: The call connection id of this call leg.
    :paramtype call_connection_id: str
    :keyword server_call_id: The server call id of this call.
    :paramtype server_call_id: str
    :keyword targets: The targets of the call when the call was originally initiated.
    :paramtype targets: list[~azure.communication.callautomation.CommunicationIdentifier]
    :keyword call_connection_state: The state of the call.
    :paramtype call_connection_state: str or ~azure.communication.callautomation.CallConnectionState
    :keyword callback_url: The callback URL.
    :paramtype callback_url: str
    :keyword source_caller_id_number:
     The source caller Id, a phone number, that's shown to the
     PSTN participant being invited.
     Required only when calling a PSTN callee.
    :paramtype source_caller_id_number: ~azure.communication.callautomation.PhoneNumberIdentifier
    :keyword source_display_name:  Display name of the call if dialing out.
    :paramtype source_display_name: str
    :keyword source: Source identity of the caller.
    :paramtype source: ~azure.communication.callautomation.CommunicationIdentifier
    :keyword correlation_id: Correlation ID of the call
    :paramtype correlation_id: str
    :keyword answered_by: The identifier that answered the call
    :paramtype answered_by: ~azure.communication.callautomation.CommunicationUserIdentifier
    :keyword media_streaming_subscription: media_streaming_subscription for media streaming.
    :paramtype media_streaming_subscription: ~azure.communication.callautomation.MediaStreamingSubscription
    :keyword transcription_subscription: transcription_subscription for transcription.
    :paramtype transcription_subscription: ~azure.communication.callautomation.TranscriptionSubscription
    :keyword answered_for: Identity of the original Pstn target of an incoming Call. Only populated
     when the original target is a Pstn number.
    :paramtype answered_for: ~azure.communication.callautomation.PhoneNumberIdentifier
    """

    call_connection_id: Optional[str]
    """The call connection id of this call leg."""
    server_call_id: Optional[str]
    """The server call id of this call."""
    targets: Optional[List[CommunicationIdentifier]]
    """The targets of the call when the call was originally initiated."""
    call_connection_state: Optional[Union[str, "CallConnectionState"]]
    """The state of the call."""
    callback_url: Optional[str]
    """The callback URL."""
    source_caller_id_number: Optional[PhoneNumberIdentifier]
    """The source caller Id, a phone number, that's shown to the
     PSTN participant being invited.
     Required only when calling a PSTN callee."""
    source_display_name: Optional[str]
    """Display name of the call if dialing out."""
    source: Optional[CommunicationIdentifier]
    """Source identity of the caller."""
    correlation_id: Optional[str]
    """Correlation ID of the call"""
    media_streaming_subscription: Optional[MediaStreamingSubscription]
    """Media streaming subscription."""
    transcription_subscription: Optional[TranscriptionSubscription]
    """Transcription subscription."""
    answered_by: Optional[CommunicationIdentifier]
    """The identifier that answered the call"""
    answered_for: Optional[PhoneNumberIdentifier]
    """The phone identifier that answered the call"""
    dtmf_configuration_options: Optional["DtmfConfigurationOptions"]
    """Represents the configuration for DTMF functionality in calls."""

    def __init__(
        self,
        *,
        call_connection_id: Optional[str] = None,
        server_call_id: Optional[str] = None,
        targets: Optional[List[CommunicationIdentifier]] = None,
        call_connection_state: Optional[Union[str, "CallConnectionState"]] = None,
        callback_url: Optional[str] = None,
        source_caller_id_number: Optional[PhoneNumberIdentifier] = None,
        source_display_name: Optional[str] = None,
        source: Optional[CommunicationIdentifier] = None,
        correlation_id: Optional[str] = None,
        answered_by: Optional[CommunicationIdentifier] = None,
        media_streaming_subscription: Optional[MediaStreamingSubscription] = None,
        transcription_subscription: Optional[TranscriptionSubscription] = None,
        answered_for: Optional[PhoneNumberIdentifier] = None,
        dtmf_configuration_options: Optional["DtmfConfigurationOptions"] = None,
    ):
        self.call_connection_id = call_connection_id
        self.server_call_id = server_call_id
        self.targets = targets
        self.call_connection_state = call_connection_state
        self.callback_url = callback_url
        self.source_caller_id_number = source_caller_id_number
        self.source_display_name = source_display_name
        self.source = source
        self.correlation_id = correlation_id
        self.answered_by = answered_by
        self.media_streaming_subscription = media_streaming_subscription
        self.transcription_subscription = transcription_subscription
        self.answered_for = answered_for
        self.dtmf_configuration_options = dtmf_configuration_options

    @classmethod
    def _from_generated(cls, call_connection_properties_generated: "CallConnectionPropertiesRest"):
        target_models = []
        if call_connection_properties_generated.targets:
            for target in call_connection_properties_generated.targets:
                target_models.append(deserialize_identifier(target))

        media_streaming: Optional[MediaStreamingSubscription] = None
        if call_connection_properties_generated.media_streaming_subscription:
            media_streaming = MediaStreamingSubscription(
                id=call_connection_properties_generated.media_streaming_subscription.id,
                state=call_connection_properties_generated.media_streaming_subscription.state,
                subscribed_content_types=call_connection_properties_generated.media_streaming_subscription.subscribed_content_types,  # pylint:disable=line-too-long
            )
        transcription: Optional[TranscriptionSubscription] = None
        if call_connection_properties_generated.transcription_subscription:
            transcription = TranscriptionSubscription(
                id=call_connection_properties_generated.transcription_subscription.id,
                state=call_connection_properties_generated.transcription_subscription.state,
                subscribed_result_types=call_connection_properties_generated.transcription_subscription.subscribed_result_types,  # pylint:disable=line-too-long
                locale=call_connection_properties_generated.transcription_subscription.locale,
            )
        dtmf_configuration_options: Optional[DtmfConfigurationOptions] = None
        if call_connection_properties_generated.dtmf_configuration_options:
            dtmf_configuration_options = DtmfConfigurationOptions(
                enable_dtmf_broadcast_in_group_calls = call_connection_properties_generated.dtmf_configuration_options.enable_dtmf_broadcast_in_group_calls
            )
        return cls(
            call_connection_id=call_connection_properties_generated.call_connection_id,
            server_call_id=call_connection_properties_generated.server_call_id,
            targets=target_models,
            call_connection_state=call_connection_properties_generated.call_connection_state,
            callback_url=call_connection_properties_generated.callback_uri,
            source_caller_id_number=(
                deserialize_phone_identifier(call_connection_properties_generated.source_caller_id_number)
                if call_connection_properties_generated.source_caller_id_number
                else None
            ),
            source_display_name=call_connection_properties_generated.source_display_name,
            source=(
                deserialize_identifier(call_connection_properties_generated.source)
                if call_connection_properties_generated.source
                else None
            ),
            correlation_id=call_connection_properties_generated.correlation_id,
            answered_by=(
                deserialize_comm_user_identifier(call_connection_properties_generated.answered_by)
                if call_connection_properties_generated.answered_by
                else None
            ),
            media_streaming_subscription=media_streaming,
            transcription_subscription=transcription,
            answered_for=(
                deserialize_phone_identifier(call_connection_properties_generated.answered_for)
                if call_connection_properties_generated.answered_for
                else None
            ),
            dtmf_configuration_options=dtmf_configuration_options,
        )


class RecordingProperties:
    """Detailed recording properties of the call.

    :keyword recording_id: Id of this recording operation.
    :paramtype recording_id: str
    :keyword recording_state: state of ongoing recording.
    :paramtype recording_state: str or ~azure.communication.callautomation.RecordingState
    :keyword recording_kind: kind of the recording.
    :paramtype recording_kind: str or ~azure.communication.callautomation.RecordingKind
    """

    recording_id: Optional[str]
    """Id of this recording operation."""
    recording_state: Optional[Union[str, "RecordingState"]]
    """state of ongoing recording."""
    recording_kind: Optional[Union[str, "RecordingKind"]]
    """kind of the recording."""

    def __init__(
        self,
        *,
        recording_id: Optional[str] = None,
        recording_state: Optional[Union[str, "RecordingState"]] = None,
        recording_kind: Optional[Union[str, "RecordingKind"]] = None,
    ):
        self.recording_id = recording_id
        self.recording_state = recording_state
        self.recording_kind = recording_kind

    @classmethod
    def _from_generated(cls, recording_state_result: "RecordingStateResultRest"):
        return cls(
            recording_id=recording_state_result.recording_id,
            recording_state=recording_state_result.recording_state,
            recording_kind=recording_state_result.recording_kind,
        )

class CallParticipant:
    """Details of an Azure Communication Service call participant.

    :keyword identifier: Communication identifier of the participant.
    :paramtype identifier: ~azure.communication.callautomation.CommunicationIdentifier
    :keyword is_muted: Is participant muted.
    :paramtype is_muted: bool
    :keyword is_on_hold: Is participant on hold.
    :paramtype is_on_hold: bool
    """

    identifier: Optional[CommunicationIdentifier]
    """Communication identifier of the participant."""
    is_muted: Optional[bool]
    """Is participant muted."""
    is_on_hold: Optional[bool]
    """Is participant on hold."""

    def __init__(
        self,
        *,
        identifier: Optional[CommunicationIdentifier] = None,
        is_muted: Optional[bool] = False,
        is_on_hold: Optional[bool] = False,
    ):
        self.identifier = identifier
        self.is_muted = is_muted
        self.is_on_hold = is_on_hold

    @classmethod
    def _from_generated(cls, call_participant_generated: "CallParticipantRest"):
        return cls(
            identifier=(
                deserialize_identifier(call_participant_generated.identifier)
                if call_participant_generated.identifier
                else None
            ),
            is_muted=call_participant_generated.is_muted,
            is_on_hold=call_participant_generated.is_on_hold,
        )


class AddParticipantResult:
    """The result payload for adding participants to the call.

    :keyword participant: Participant that was added with this request.
    :paramtype participant: ~azure.communication.callautomation.CallParticipant
    :keyword operation_context: The operation context provided by client.
    :paramtype operation_context: str
    :keyword invitation_id: Invitation ID used to add a participant.
    :paramtype invitation_id: str
    """

    invitation_id: Optional[str]
    """Invitation ID used to add participant."""
    participant: Optional[CallParticipant]
    """Participant that was added with this request."""
    operation_context: Optional[str]
    """The operation context provided by client."""

    def __init__(
        self,
        *,
        invitation_id: Optional[str] = None,
        participant: Optional[CallParticipant] = None,
        operation_context: Optional[str] = None,
    ):
        self.invitation_id = invitation_id
        self.participant = participant
        self.operation_context = operation_context

    @classmethod
    def _from_generated(cls, add_participant_result_generated: "AddParticipantResultRest"):
        return cls(
            invitation_id=add_participant_result_generated.invitation_id,
            participant=(
                CallParticipant._from_generated(  # pylint:disable=protected-access
                    add_participant_result_generated.participant
                )
                if add_participant_result_generated.participant
                else None
            ),
            operation_context=add_participant_result_generated.operation_context,
        )


class RemoveParticipantResult:
    """The response payload for removing participants of the call.

    :keyword operation_context: The operation context provided by client.
    :paramtype operation_context: str
    """

    operation_context: Optional[str]
    """The operation context provided by client."""

    def __init__(self, *, operation_context: Optional[str] = None) -> None:
        self.operation_context = operation_context

    @classmethod
    def _from_generated(cls, remove_participant_result_generated: "RemoveParticipantResultRest"):
        return cls(operation_context=remove_participant_result_generated.operation_context)


class MoveParticipantsResult:
    """The response payload for moving participants to the call.

    :keyword participants: List of current participants in the call.
    :paramtype participants: list[~azure.communication.callautomation.CallParticipant]
    :keyword operation_context: The operation context provided by client.
    :paramtype operation_context: str
    :keyword from_call: The CallConnectionId for the call you want to move the participant from.
    :paramtype from_call: str
    """

    participants: Optional[List[CallParticipant]]
    """List of current participants in the call."""
    operation_context: Optional[str]
    """The operation context provided by client."""
    from_call: Optional[str]
    """The CallConnectionId for the call you want to move the participant from."""

    def __init__(
        self,
        *,
        participants: Optional[List[CallParticipant]] = None,
        operation_context: Optional[str] = None,
        from_call: Optional[str] = None,
    ) -> None:
        self.participants = participants
        self.operation_context = operation_context
        self.from_call = from_call

    @classmethod
    def _from_generated(cls, move_participants_result_generated: "MoveParticipantsResponseRest"):
        participants = None
        if move_participants_result_generated.participants:
            participants = [
                CallParticipant._from_generated(participant)  # pylint:disable=protected-access
                for participant in move_participants_result_generated.participants
            ]
        return cls(
            participants=participants,
            operation_context=move_participants_result_generated.operation_context,
            from_call=move_participants_result_generated.from_call,
        )

class TransferCallResult:
    """The response payload for transferring the call.

    :keyword operation_context: The operation context provided by client.
    :paramtype operation_context: str
    """

    operation_context: Optional[str]
    """The operation context provided by client."""

    def __init__(self, *, operation_context: Optional[str] = None) -> None:
        self.operation_context = operation_context

    @classmethod
    def _from_generated(cls, transfer_result_generated: "TransferParticipantResultRest"):
        return cls(operation_context=transfer_result_generated.operation_context)


class RecognitionChoice:
    """
    An IVR choice for the recognize operation.

    :keyword label: Identifier for a given choice. Required.
    :paramtype label: str
    :keyword phrases: List of phrases to recognize. Required.
    :paramtype phrases: list[str]
    :keyword tone: Known values are: "zero", "one", "two", "three", "four", "five", "six", "seven",
     "eight", "nine", "a", "b", "c", "d", "pound", and "asterisk".
    :paramtype tone: str or ~azure.communication.callautomation.DtmfTone
    """

    label: str
    """Identifier for a given choice."""
    phrases: List[str]
    """List of phrases to recognize."""
    tone: Optional[Union[str, "DtmfTone"]]
    """Known values are: "zero", "one", "two", "three", "four", "five", "six", "seven",
     "eight", "nine", "a", "b", "c", "d", "pound", and "asterisk"."""

    def __init__(self, *, label: str, phrases: List[str], tone: Optional[Union[str, "DtmfTone"]] = None):
        self.label = label
        self.phrases = phrases
        self.tone = tone

    def _to_generated(self):
        return ChoiceInternal(label=self.label, phrases=self.phrases, tone=self.tone)


class MuteParticipantResult:
    """The result payload for muting participant from the call.

    :keyword operation_context: The operation context provided by client.
    :paramtype operation_context: str
    """

    operation_context: Optional[str]
    """The operation context provided by client."""

    def __init__(self, *, operation_context: Optional[str] = None) -> None:
        self.operation_context = operation_context

    @classmethod
    def _from_generated(cls, mute_participant_result_generated: "MuteParticipantsResultRest"):
        return cls(operation_context=mute_participant_result_generated.operation_context)


class SendDtmfTonesResult:
    """The result payload for send Dtmf tones.
    :keyword operation_context: The operation context provided by client.
    :paramtype operation_context: str
    """

    operation_context: Optional[str]
    """The operation context provided by client."""

    def __init__(self, *, operation_context: Optional[str] = None) -> None:
        self.operation_context = operation_context

    @classmethod
    def _from_generated(cls, send_dtmf_tones_result_generated: "SendDtmfTonesResultRest"):
        return cls(operation_context=send_dtmf_tones_result_generated.operation_context)


class CancelAddParticipantOperationResult:
    """The result payload for cancelling add participant request for a participant.
    :keyword invitation_id: Invitation ID that was used to add the participant to the call.
    :paramtype participant: str
    :keyword operation_context: The operation context provided by client.
    :paramtype operation_context: str
    """

    invitation_id: Optional[str]
    """Invitation ID that was used to add the participant to the call."""
    operation_context: Optional[str]
    """The operation context provided by client."""

    def __init__(self, *, invitation_id: Optional[str] = None, operation_context: Optional[str] = None):
        self.invitation_id = invitation_id
        self.operation_context = operation_context

    @classmethod
    def _from_generated(cls, cancel_add_participant_operation_result_generated: "CancelAddParticipantResultRest"):
        return cls(
            invitation_id=cancel_add_participant_operation_result_generated.invitation_id,
            operation_context=cancel_add_participant_operation_result_generated.operation_context,
        )

class PiiRedactionOptions:
    """PII redaction configuration options.

    :keyword enable: Gets or sets a value indicating whether PII redaction is enabled.
    :paramtype enable: bool
    :keyword redaction_type: Gets or sets the type of PII redaction to be used. "maskWithCharacter"
    :paramtype redaction_type: str or ~azure.communication.callautomation.models.RedactionType
    """

    enable: Optional[bool] = False
    """Gets or sets a value indicating whether PII redaction is enabled."""
    redaction_type: Optional[Union[str, "RedactionType"]] = "maskWithCharacter"
    """Gets or sets the type of PII redaction to be used."""

    def __init__(self, *, enable: Optional[bool] = None, redaction_type: Optional[Union[str, "RedactionType"]] = None):
        self.enable = enable
        self.redaction_type = redaction_type

    def _to_generated(self):
        return PiiRedactionOptionsInternal(enable=self.enable, redaction_type=self.redaction_type)

class TeamsPhoneCallDetails:
    """The call details which will be sent to the target.

    :keyword teams_phone_caller: Container for details relating to the original caller of the
     call.
    :paramtype teams_phone_caller:
     ~azure.communication.callautomation.models.TeamsPhoneCallerDetails
    :keyword teams_phone_source: Container for details relating to the entity responsible for
     the creation of these call details.
    :paramtype teams_phone_source:
     ~azure.communication.callautomation.models.TeamsPhoneSourceDetails
    :keyword session_id: Id to exclusively identify this call session. IVR will use this for their
     telemetry/reporting.
    :paramtype session_id: str
    :keyword intent: The intent of the call.
    :paramtype intent: str
    :keyword call_topic: A very short description (max 48 chars) of the reason for the call. To be
     displayed in Teams CallNotification.
    :paramtype call_topic: str
    :keyword call_context: A summary of the call thus far. It will be displayed on a side panel in the
     Teams UI.
    :paramtype call_context: str
    :keyword transcript_url: Url for fetching the transcript of the call.
    :paramtype transcript_url: str
    :keyword call_sentiment: Sentiment of the call thus far.
    :paramtype call_sentiment: str
    :keyword suggested_actions: Recommendations for resolving the issue based on the customer's intent
     and interaction history.
    :paramtype suggested_actions: str
    """

    teams_phone_caller: Optional["TeamsPhoneCallerDetails"]
    """Gets or sets the caller details."""
    teams_phone_source: Optional["TeamsPhoneSourceDetails"]
    """Gets or sets the source details."""
    session_id: Optional[str]
    """Gets or sets the session id."""
    intent: Optional[str]
    """Gets or sets the intent."""
    call_topic: Optional[str]
    """Gets or sets the call topic."""
    call_context: Optional[str]
    """Gets or sets the call context."""
    transcript_url: Optional[str]
    """Gets or sets the transcript url."""
    call_sentiment: Optional[str]
    """Gets or sets the call sentiment."""
    suggested_actions: Optional[str]
    """Gets or sets the suggested actions."""

    def __init__(self, *,
                 teams_phone_caller: Optional["TeamsPhoneCallerDetails"] = None,
                 teams_phone_source: Optional["TeamsPhoneSourceDetails"] = None,
                 session_id: Optional[str] = None,
                 intent: Optional[str] = None,
                 call_topic: Optional[str] = None,
                 call_context: Optional[str] = None,
                 transcript_url: Optional[str] = None,
                 call_sentiment: Optional[str] = None,
                 suggested_actions: Optional[str] = None):
        self.teams_phone_caller = teams_phone_caller
        self.teams_phone_source = teams_phone_source
        self.session_id = session_id
        self.intent = intent
        self.call_topic = call_topic
        self.call_context = call_context
        self.transcript_url = transcript_url
        self.call_sentiment = call_sentiment
        self.suggested_actions = suggested_actions

    def _to_generated(self):
        return TeamsPhoneCallDetailsInternal(
            teams_phone_caller_details=self.teams_phone_caller._to_generated() if self.teams_phone_caller else None, # pylint:disable=protected-access
            teams_phone_source_details=self.teams_phone_source._to_generated() if self.teams_phone_source else None, # pylint:disable=protected-access
            session_id=self.session_id,
            intent=self.intent,
            call_topic=self.call_topic,
            call_context=self.call_context,
            transcript_url=self.transcript_url,
            call_sentiment=self.call_sentiment,
            suggested_actions=self.suggested_actions
        )

class TeamsPhoneCallerDetails:
    """Container for details relating to the original caller of the call.

    All required parameters must be populated in order to send to server.

    :keyword caller: Caller's ID. Required.
    :paramtype caller: ~azure.communication.callautomation.models.CommunicationIdentifierModel
    :keyword name: Caller's name. Required.
    :paramtype name: str
    :keyword phone_number: Caller's phone number. Required.
    :paramtype phone_number: str
    :keyword record_id: Caller's record ID (ex in CRM).
    :paramtype record_id: str
    :keyword screen_pop_url: Caller's screen pop URL.
    :paramtype screen_pop_url: str
    :keyword is_authenticated: Flag indicating whether the caller was authenticated.
    :paramtype is_authenticated: bool
    :keyword additional_caller_information: A set of key value pairs (max 10, any additional entries
     would be ignored) which a bot author wants to pass to the Teams Client for display to the
     agent.
    :paramtype additional_caller_information: dict[str, str]
    """

    caller: CommunicationIdentifier
    name: str
    phone_number: str
    record_id: Optional[str] = None
    screen_pop_url: Optional[str] = None
    is_authenticated: Optional[bool] = None
    additional_caller_information: Optional[Dict[str, str]] = None

    def __init__(
        self,
        *,
        caller: CommunicationIdentifier,
        name: str,
        phone_number: str,
        record_id: Optional[str] = None,
        screen_pop_url: Optional[str] = None,
        is_authenticated: Optional[bool] = None,
        additional_caller_information: Optional[Dict[str, str]] = None
    ) -> None:
        self.caller = caller
        self.name = name
        self.phone_number = phone_number
        self.record_id = record_id
        self.screen_pop_url = screen_pop_url
        self.is_authenticated = is_authenticated
        self.additional_caller_information = additional_caller_information

    def _to_generated(self):
        return TeamsPhoneCallerDetailsInternal(
            caller=serialize_identifier(self.caller),
            name=self.name,
            phone_number=self.phone_number,
            record_id=self.record_id,
            screen_pop_url=self.screen_pop_url,
            is_authenticated=self.is_authenticated,
            additional_caller_information=self.additional_caller_information
        )

class TeamsPhoneSourceDetails:
    """Container for details relating to the entity responsible for the creation of these call
    details.

    All required parameters must be populated in order to send to server.

    :keyword source: ID of the source entity passing along the call details (ex. Application Instance
     ID of - CQ/AA). Required.
    :paramtype source: ~azure.communication.callautomation.CommunicationIdentifier
    :keyword language: Language of the source entity passing along the call details, passed in the
     ISO-639 standard. Required.
    :paramtype language: str
    :keyword status: Status of the source entity passing along the call details. Required.
    :paramtype status: str
    :keyword intended_targets: Intended targets of the source entity passing along the call details.
    :paramtype intended_targets: dict[str,
     ~azure.communication.callautomation.CommunicationIdentifier]
    """

    def __init__(
        self,
        *,
        source: CommunicationIdentifier,
        language: str,
        status: str,
        intended_targets: Optional[Dict[str, CommunicationIdentifier]] = None
    ) -> None:
        self.source = source
        self.language = language
        self.status = status
        self.intended_targets = intended_targets

    def _to_generated(self):
        return TeamsPhoneSourceDetailsInternal(
            source=serialize_identifier(self.source),
            language=self.language,
            status=self.status,
            intended_targets={k: serialize_identifier(v) for k, v in self.intended_targets.items()} if self.intended_targets else None
        )

class SummarizationOptions:
    """Configuration options for call summarization.

    :keyword enable_end_call_summary: Indicating whether end call summary should be enabled.
    :paramtype enable_end_call_summary: bool
    :keyword locale: Locale for summarization (e.g., en-US).
    :paramtype locale: str
    """

    enable_end_call_summary: Optional[bool]
    """Indicating whether end call summary should be enabled."""
    locale: Optional[str]
    """Gets or sets the locale for summarization (e.g., en-US)."""

    def __init__(self, *, enable_end_call_summary: Optional[bool] = None, locale: Optional[str] = None):
        self.enable_end_call_summary = enable_end_call_summary
        self.locale = locale

    def _to_generated(self):
        return SummarizationOptionsInternal(enable_end_call_summary=self.enable_end_call_summary, locale=self.locale)

class DtmfConfigurationOptions:
    """Represents the configuration for DTMF functionality in calls..
    :keyword enable_dtmf_broadcast_in_group_calls: Enabling DTMF broadcast allows DTMF tones to be
     transmitted during group calls.
    :paramtype enable_dtmf_broadcast_in_group_calls: bool
    """
    enable_dtmf_broadcast_in_group_calls: Optional[bool]
    """Indicating whether DTMF broadcast in group calls should be enabled."""
    def __init__(self, *, enable_dtmf_broadcast_in_group_calls: Optional[bool] = None):
        self.enable_dtmf_broadcast_in_group_calls = enable_dtmf_broadcast_in_group_calls
    def _to_generated(self):
        return DtmfConfigurationOptionsInternal(enable_dtmf_broadcast_in_group_calls=self.enable_dtmf_broadcast_in_group_calls)
