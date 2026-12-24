# coding=utf-8
# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------
"""Customize generated code here.

Follow our quickstart for examples: https://aka.ms/azsdk/python/dpcodegen/python/customize
"""

from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Literal, Mapping, Optional, Union, overload
from azure.core import CaseInsensitiveEnumMeta
from ..._utils.model_base import rest_discriminator, rest_field
from ._models import ContentUnderstandingSkill as _ContentUnderstandingSkill
from ._models import SearchField as _SearchField
from ._models import SearchIndexerDataSourceConnection as _SearchIndexerDataSourceConnection
from ._models import KnowledgeBase as _KnowledgeBase
from ._models import SearchResourceEncryptionKey as _SearchResourceEncryptionKey
from ._models import ScoringFunction as _ScoringFunction
from ._models import (
    DistanceScoringFunction as _DistanceScoringFunction,
    FreshnessScoringFunction as _FreshnessScoringFunction,
    MagnitudeScoringFunction as _MagnitudeScoringFunction,
    RandomScoringFunction as _RandomScoringFunction,
    TagScoringFunction as _TagScoringFunction,
)
from ._enums import (
    LexicalAnalyzerName,
    SearchFieldDataType as _SearchFieldDataType,
)

if TYPE_CHECKING:
    from ._models import (
        AzureActiveDirectoryApplicationCredentials,
        ContentUnderstandingSkillChunkingProperties,
        DataChangeDetectionPolicy,
        DataDeletionDetectionPolicy,
        DataSourceCredentials,
        InputFieldMappingEntry,
        OutputFieldMappingEntry,
        SearchIndexerDataContainer,
        SearchIndexerDataIdentity,
    )
    from .. import types as _types
    from ._enums import (
        ContentUnderstandingSkillExtractionOptions,
        IndexerPermissionOption,
        ScoringFunctionInterpolation,
        SearchIndexerDataSourceType,
    )


class ScoringFunction(_ScoringFunction):
    """Base scoring function, preserving field and boost compatibility.

    Prefer a concrete scoring function when creating a scoring profile.

    :ivar field_name: Field to which this scoring function applies.
    :vartype field_name: str
    :ivar boost: Multiplier for the document score.
    :vartype boost: float
    """

    field_name: str = rest_field(name="fieldName")
    boost: float = rest_field()
    type: str = rest_discriminator(name="type")

    @overload
    def __init__(
        self,
        *,
        field_name: str,
        boost: float,
        type: str,
        interpolation: Optional[Union[str, "ScoringFunctionInterpolation"]] = None,
    ) -> None: ...

    @overload
    def __init__(self, mapping: Mapping[str, Any]) -> None: ...

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)


class DistanceScoringFunction(_DistanceScoringFunction, ScoringFunction, discriminator="distance"):
    """Boosts scores based on distance from a geographic location."""

    type: Literal["distance"] = rest_discriminator(name="type")


class FreshnessScoringFunction(_FreshnessScoringFunction, ScoringFunction, discriminator="freshness"):
    """Boosts scores based on the age of a document."""

    type: Literal["freshness"] = rest_discriminator(name="type")


class MagnitudeScoringFunction(_MagnitudeScoringFunction, ScoringFunction, discriminator="magnitude"):
    """Boosts scores based on the magnitude of a numeric field."""

    type: Literal["magnitude"] = rest_discriminator(name="type")


class RandomScoringFunction(_RandomScoringFunction, ScoringFunction, discriminator="random"):
    """Produces deterministic random scores using a query-time seed."""

    type: Literal["random"] = rest_discriminator(name="type")


class TagScoringFunction(_TagScoringFunction, ScoringFunction, discriminator="tag"):
    """Boosts scores based on document tags."""

    type: Literal["tag"] = rest_discriminator(name="type")


class SearchField(_SearchField):
    """Represents a field in an index definition, which describes the name, data type, and search
    behavior of a field.

    This class adds backward compatibility support for the 'hidden' property, which is the inverse
    of 'retrievable'.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Handle 'hidden' kwarg for backward compatibility
        hidden = kwargs.pop("hidden", None)
        super().__init__(*args, **kwargs)
        # If hidden was explicitly provided, set retrievable to its inverse
        if hidden is not None:
            self.retrievable = not hidden

    @property
    def hidden(self) -> Optional[bool]:
        """A value indicating whether the field will be returned in a search result.
        This is the inverse of 'retrievable'. Kept for backward compatibility.

        :return: True if the field is hidden (not retrievable), False otherwise.
        :rtype: bool or None
        """
        if self.retrievable is None:
            return None
        return not self.retrievable

    @hidden.setter
    def hidden(self, value: Optional[bool]) -> None:
        """Set whether the field should be hidden (not retrievable).

        :param value: True to hide the field, False to make it retrievable.
        :type value: bool or None
        """
        if value is None:
            self.retrievable = None
        else:
            self.retrievable = not value


class SearchIndexerDataSourceConnection(_SearchIndexerDataSourceConnection):
    """Represents a datasource definition, which can be used to configure an indexer.

    This class adds an additional overload to support passing connection_string directly
    instead of credentials.
    """

    @overload
    def __init__(
        self,
        *,
        name: str,
        type: Union[str, "SearchIndexerDataSourceType"],
        credentials: Union["DataSourceCredentials", "_types.DataSourceCredentials"],
        container: Union["SearchIndexerDataContainer", "_types.SearchIndexerDataContainer"],
        description: Optional[str] = None,
        identity: Optional[Union["SearchIndexerDataIdentity", "_types.SearchIndexerDataIdentity"]] = None,
        indexer_permission_options: Optional[List[Union[str, "IndexerPermissionOption"]]] = None,
        data_change_detection_policy: Optional[
            Union["DataChangeDetectionPolicy", "_types.DataChangeDetectionPolicy"]
        ] = None,
        data_deletion_detection_policy: Optional[
            Union["DataDeletionDetectionPolicy", "_types.DataDeletionDetectionPolicy"]
        ] = None,
        e_tag: Optional[str] = None,
        encryption_key: Optional[Union["SearchResourceEncryptionKey", "_types.SearchResourceEncryptionKey"]] = None,
    ) -> None: ...

    @overload
    def __init__(
        self,
        *,
        name: str,
        type: Union[str, "SearchIndexerDataSourceType"],
        connection_string: str,
        container: Union["SearchIndexerDataContainer", "_types.SearchIndexerDataContainer"],
        description: Optional[str] = None,
        identity: Optional[Union["SearchIndexerDataIdentity", "_types.SearchIndexerDataIdentity"]] = None,
        indexer_permission_options: Optional[List[Union[str, "IndexerPermissionOption"]]] = None,
        data_change_detection_policy: Optional[
            Union["DataChangeDetectionPolicy", "_types.DataChangeDetectionPolicy"]
        ] = None,
        data_deletion_detection_policy: Optional[
            Union["DataDeletionDetectionPolicy", "_types.DataDeletionDetectionPolicy"]
        ] = None,
        e_tag: Optional[str] = None,
        encryption_key: Optional[Union["SearchResourceEncryptionKey", "_types.SearchResourceEncryptionKey"]] = None,
    ) -> None: ...

    @overload
    def __init__(self, mapping: Mapping[str, Any]) -> None:
        """
        :param mapping: raw JSON to initialize the model.
        :type mapping: Mapping[str, Any]
        """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)


class SearchResourceEncryptionKey(_SearchResourceEncryptionKey):
    """A customer-managed encryption key in Azure Key Vault."""

    @overload
    def __init__(
        self,
        *,
        key_name: Optional[str] = None,
        vault_uri: Optional[str] = None,
        key_version: Optional[str] = None,
        access_credentials: Optional[
            Union["AzureActiveDirectoryApplicationCredentials", "_types.AzureActiveDirectoryApplicationCredentials"]
        ] = None,
        identity: Optional[Union["SearchIndexerDataIdentity", "_types.SearchIndexerDataIdentity"]] = None,
        application_id: Optional[str] = None,
        application_secret: Optional[str] = None,
        is_service_level_key: Optional[bool] = None,
    ) -> None: ...

    @overload
    def __init__(self, mapping: Mapping[str, Any]) -> None:
        """
        :param mapping: raw JSON to initialize the model.
        :type mapping: Mapping[str, Any]
        """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)


class KnowledgeBase(_KnowledgeBase):
    """Represents a knowledge base definition."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)


class ContentUnderstandingSkill(
    _ContentUnderstandingSkill, discriminator="#Microsoft.Skills.Util.ContentUnderstandingSkill"
):  # pylint: disable=docstring-keyword-should-match-keyword-only
    """A skill that leverages Azure AI Content Understanding to process and extract structured
    insights from documents, enabling enriched, searchable content for enhanced document indexing
    and retrieval.

    This subclass adds the ``model_name`` and ``model_deployment`` properties, which the generated
    model does not expose yet. They map to the REST ``modelName`` and ``modelDeployment``
    properties and enable AI-generated descriptions for document-embedded images, charts, and
    diagrams. The service requires both properties to be supplied together.

    :ivar model_name: The name of the chat-completion model used for image description. Must be
     provided together with model_deployment.
    :vartype model_name: str
    :ivar model_deployment: The deployment name of the chat-completion model used for image
     description. Must be provided together with model_name.
    :vartype model_deployment: str
    """

    model_name: Optional[str] = rest_field(name="modelName", visibility=["read", "create", "update", "delete", "query"])
    """The name of the chat-completion model used for image description. Must be provided together
     with model_deployment."""
    model_deployment: Optional[str] = rest_field(
        name="modelDeployment", visibility=["read", "create", "update", "delete", "query"]
    )
    """The deployment name of the chat-completion model used for image description. Must be provided
     together with model_name."""

    @overload
    def __init__(
        self,
        *,
        inputs: List["InputFieldMappingEntry"],
        outputs: List["OutputFieldMappingEntry"],
        name: Optional[str] = None,
        description: Optional[str] = None,
        context: Optional[str] = None,
        extraction_options: Optional[List[Union[str, "ContentUnderstandingSkillExtractionOptions"]]] = None,
        chunking_properties: Optional["ContentUnderstandingSkillChunkingProperties"] = None,
        model_name: Optional[str] = None,
        model_deployment: Optional[str] = None,
    ) -> None: ...

    @overload
    def __init__(self, mapping: Mapping[str, Any]) -> None:
        """
        :param mapping: raw JSON to initialize the model.
        :type mapping: Mapping[str, Any]
        """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)


def _collection_helper(typ: Any) -> str:
    """Helper function to create a collection type string.

    :param typ: The type to wrap in a collection. Can be a string or an enum value.
    :type typ: str or ~azure.search.documents.indexes.models.SearchFieldDataType
    :return: A collection type string.
    :rtype: str
    """
    # If typ is an enum, get its value; otherwise use it as-is
    if hasattr(typ, "value"):
        typ = typ.value
    return "Collection({})".format(typ)


# Re-export SearchFieldDataType with Collection method
# The Collection method is added at runtime via monkey-patching
if TYPE_CHECKING:

    # pylint: disable=enum-must-inherit-case-insensitive-enum-meta,enum-must-be-uppercase
    class SearchFieldDataType(str, Enum):
        STRING = "Edm.String"
        INT32 = "Edm.Int32"
        INT64 = "Edm.Int64"
        DOUBLE = "Edm.Double"
        BOOLEAN = "Edm.Boolean"
        DATE_TIME_OFFSET = "Edm.DateTimeOffset"
        GEOGRAPHY_POINT = "Edm.GeographyPoint"
        COMPLEX = "Edm.ComplexType"
        SINGLE = "Edm.Single"
        HALF = "Edm.Half"
        INT16 = "Edm.Int16"
        S_BYTE = "Edm.SByte"
        BYTE = "Edm.Byte"
        String = "Edm.String"
        Int32 = "Edm.Int32"
        Int64 = "Edm.Int64"
        Single = "Edm.Single"
        Double = "Edm.Double"
        Boolean = "Edm.Boolean"
        DateTimeOffset = "Edm.DateTimeOffset"
        GeographyPoint = "Edm.GeographyPoint"
        ComplexType = "Edm.ComplexType"

        @staticmethod
        def Collection(typ: Union[str, "SearchFieldDataType"]) -> str:
            return _collection_helper(typ)

    # pylint: enable=enum-must-inherit-case-insensitive-enum-meta,enum-must-be-uppercase

else:
    SearchFieldDataType = _SearchFieldDataType
    SearchFieldDataType.Collection = staticmethod(_collection_helper)  # type: ignore[attr-defined]
    # Backward-compatible aliases (old camelCase names -> new UPPER_CASE names)
    SearchFieldDataType.String = SearchFieldDataType.STRING  # type: ignore[attr-defined]
    SearchFieldDataType.Int32 = SearchFieldDataType.INT32  # type: ignore[attr-defined]
    SearchFieldDataType.Int64 = SearchFieldDataType.INT64  # type: ignore[attr-defined]
    SearchFieldDataType.Single = SearchFieldDataType.SINGLE  # type: ignore[attr-defined]
    SearchFieldDataType.Double = SearchFieldDataType.DOUBLE  # type: ignore[attr-defined]
    SearchFieldDataType.Boolean = SearchFieldDataType.BOOLEAN  # type: ignore[attr-defined]
    SearchFieldDataType.DateTimeOffset = SearchFieldDataType.DATE_TIME_OFFSET  # type: ignore[attr-defined]
    SearchFieldDataType.GeographyPoint = SearchFieldDataType.GEOGRAPHY_POINT  # type: ignore[attr-defined]
    SearchFieldDataType.ComplexType = SearchFieldDataType.COMPLEX  # type: ignore[attr-defined]


# AzureOpenAIModelName with backward-compatible GPT_5* aliases
# pylint: disable=enum-must-be-uppercase
class AzureOpenAIModelName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
    """The Azure Open AI model name that will be called."""

    TEXT_EMBEDDING_ADA002 = "text-embedding-ada-002"
    TEXT_EMBEDDING3_LARGE = "text-embedding-3-large"
    TEXT_EMBEDDING3_SMALL = "text-embedding-3-small"
    GPT4_O = "gpt-4o"
    GPT4_O_MINI = "gpt-4o-mini"
    GPT41 = "gpt-4.1"
    GPT41_MINI = "gpt-4.1-mini"
    GPT41_NANO = "gpt-4.1-nano"
    GPT5 = "gpt-5"
    GPT5_MINI = "gpt-5-mini"
    GPT5_NANO = "gpt-5-nano"
    GPT51 = "gpt-5.1"
    GPT52 = "gpt-5.2"
    GPT54 = "gpt-5.4"
    GPT5_4_MINI = "gpt-5.4-mini"
    GPT5_4_NANO = "gpt-5.4-nano"
    GPT55 = "gpt-5.5"
    GPT56_SOL = "gpt-5.6-sol"
    GPT56_TERRA = "gpt-5.6-terra"
    GPT56_LUNA = "gpt-5.6-luna"
    GPT6_ASTRA = "gpt-6-astra"
    GPT6_SOL = "gpt-6-sol"
    GPT6_LUNA = "gpt-6-luna"
    GPT61_SOL = "gpt-6.1-sol"
    GPT_5_MINI = GPT5_MINI
    GPT_5_NANO = GPT5_NANO
    GPT_5_4_MINI = GPT5_4_MINI
    GPT_5_4_NANO = GPT5_4_NANO


# pylint: enable=enum-must-be-uppercase


def Collection(typ: Any) -> str:
    """Helper function to create a collection type string.

    :param typ: The type to wrap in a collection. Can be a string or an enum value.
    :type typ: str or ~azure.search.documents.indexes.models.SearchFieldDataType
    :return: A collection type string.
    :rtype: str
    """
    # If typ is an enum, get its value; otherwise use it as-is
    if hasattr(typ, "value"):
        typ = typ.value
    return "Collection({})".format(typ)


def SimpleField(
    *,
    name: str,
    type: Union[str, SearchFieldDataType],
    key: bool = False,
    hidden: bool = False,
    filterable: bool = False,
    sortable: bool = False,
    facetable: bool = False,
    **kw,
) -> SearchField:
    """Configure a simple field for an Azure Search Index

    :keyword name: Required. The name of the field, which must be unique within the fields collection
        of the index or parent field.
    :paramtype name: str
    :keyword type: Required. The data type of the field. Possible values include: SearchFieldDataType.STRING,
        SearchFieldDataType.INT32, SearchFieldDataType.INT64, SearchFieldDataType.DOUBLE, SearchFieldDataType.BOOLEAN,
        SearchFieldDataType.DATETIMEOFFSET, SearchFieldDataType.GEOGRAPHY_POINT, SearchFieldDataType.COMPLEXTYPE,
        from `azure.search.documents.SearchFieldDataType`.
    :paramtype type: str or ~azure.search.documents.indexes.models.SearchFieldDataType
    :keyword key: A value indicating whether the field uniquely identifies documents in the index.
        Exactly one top-level field in each index must be chosen as the key field and it must be of
        type SearchFieldDataType.STRING. Key fields can be used to look up documents directly and
        update or delete specific documents. Default is False
    :paramtype key: bool
    :keyword hidden: A value indicating whether the field will be returned in a search result.
        Setting this to True is equivalent to setting retrievable to False. You can enable this option
        if you want to use a field (for example, margin) as a filter, sorting, or scoring mechanism
        but do not want the field to be visible to the end user. This property must be False for key
        fields. Default is False.
    :paramtype hidden: bool
    :keyword filterable: A value indicating whether to enable the field to be referenced in $filter
        queries. filterable differs from searchable in how strings are handled. Fields of type
        SearchFieldDataType.STRING or Collection(SearchFieldDataType.STRING) that are filterable do
        not undergo word-breaking, so comparisons are for exact matches only. For example, if you
        set such a field f to "sunny day", $filter=f eq 'sunny' will find no matches, but
        $filter=f eq 'sunny day' will. This property must be null for complex fields. Default is False
    :paramtype filterable: bool
    :keyword sortable: A value indicating whether to enable the field to be referenced in $orderby
        expressions. By default Azure Cognitive Search sorts results by score, but in many experiences
        users will want to sort by fields in the documents. A simple field can be sortable only if it
        is single-valued (it has a single value in the scope of the parent document). Simple collection
        fields cannot be sortable, since they are multi-valued. Simple sub-fields of complex
        collections are also multi-valued, and therefore cannot be sortable. This is true whether it's
        an immediate parent field, or an ancestor field, that's the complex collection. The default is
        False.
    :paramtype sortable: bool
    :keyword facetable: A value indicating whether to enable the field to be referenced in facet
        queries. Typically used in a presentation of search results that includes hit count by category
        (for example, search for digital cameras and see hits by brand, by megapixels, by price, and so
        on). Fields of type SearchFieldDataType.GEOGRAPHY_POINT or
        Collection(SearchFieldDataType.GEOGRAPHY_POINT) cannot be facetable. Default is False.
    :paramtype facetable: bool
    :return: The search field object.
    :rtype:  SearchField
    """
    # If type is an enum, get its value; otherwise use it as-is
    field_type = type.value if isinstance(type, SearchFieldDataType) else type
    result: Dict[str, Any] = {
        **kw,
        "name": name,
        "type": field_type,
        "key": key,
        "searchable": False,
        "filterable": filterable,
        "facetable": facetable,
        "sortable": sortable,
        "hidden": hidden,
    }
    return SearchField(**result)


def SearchableField(
    *,
    name: str,
    collection: bool = False,
    key: bool = False,
    hidden: bool = False,
    searchable: bool = True,
    filterable: bool = False,
    sortable: bool = False,
    facetable: bool = False,
    analyzer_name: Optional[Union[str, LexicalAnalyzerName]] = None,
    search_analyzer_name: Optional[Union[str, LexicalAnalyzerName]] = None,
    index_analyzer_name: Optional[Union[str, LexicalAnalyzerName]] = None,
    synonym_map_names: Optional[List[str]] = None,
    **kw,
) -> SearchField:
    """Configure a searchable text field for an Azure Search Index

    :keyword name: Required. The name of the field, which must be unique within the fields collection
        of the index or parent field.
    :paramtype name: str
    :keyword collection: Whether this search field is a collection (default False)
    :paramtype collection: bool
    :keyword key: A value indicating whether the field uniquely identifies documents in the index.
        Exactly one top-level field in each index must be chosen as the key field and it must be of
        type SearchFieldDataType.STRING. Key fields can be used to look up documents directly and update or delete
        specific documents. Default is False
    :paramtype key: bool
    :keyword hidden: A value indicating whether the field will be returned in a search result.
        Setting this to True is equivalent to setting retrievable to False. You can enable this option
        if you want to use a field (for example, margin) as a filter, sorting, or scoring mechanism
        but do not want the field to be visible to the end user. This property must be False for key
        fields. Default is False.
    :paramtype hidden: bool
    :keyword searchable: A value indicating whether the field is full-text searchable. This means it
        will undergo analysis such as word-breaking during indexing. If you set a searchable field to a
        value like "sunny day", internally it will be split into the individual tokens "sunny" and
        "day". This enables full-text searches for these terms. Note: searchable fields
        consume extra space in your index since Azure Cognitive Search will store an additional
        tokenized version of the field value for full-text searches. If you want to save space in your
        index and you don't need a field to be included in searches, set searchable to false. Default
        is True.
    :paramtype searchable: bool
    :keyword filterable: A value indicating whether to enable the field to be referenced in $filter
        queries. filterable differs from searchable in how strings are handled. Fields that are
        filterable do not undergo word-breaking, so comparisons are for exact matches only. For example,
        if you set such a field f to "sunny day", $filter=f eq 'sunny' will find no matches, but
        $filter=f eq 'sunny day' will. Default is False.
    :paramtype filterable: bool
    :keyword sortable: A value indicating whether to enable the field to be referenced in $orderby
        expressions. By default Azure Cognitive Search sorts results by score, but in many experiences
        users will want to sort by fields in the documents.  The default is False.
    :paramtype sortable: bool
    :keyword facetable: A value indicating whether to enable the field to be referenced in facet
        queries. Typically used in a presentation of search results that includes hit count by category
        (for example, search for digital cameras and see hits by brand, by megapixels, by price, and so
        on). Default is False.
    :paramtype facetable: bool
    :keyword analyzer_name: The name of the analyzer to use for the field. This option can't be set together
        with either searchAnalyzer or indexAnalyzer. Once the analyzer is chosen, it cannot be changed
        for the field. Possible values include: 'ar.microsoft', 'ar.lucene', 'hy.lucene',
        'bn.microsoft', 'eu.lucene', 'bg.microsoft', 'bg.lucene', 'ca.microsoft', 'ca.lucene', 'zh-
        Hans.microsoft', 'zh-Hans.lucene', 'zh-Hant.microsoft', 'zh-Hant.lucene', 'hr.microsoft',
        'cs.microsoft', 'cs.lucene', 'da.microsoft', 'da.lucene', 'nl.microsoft', 'nl.lucene',
        'en.microsoft', 'en.lucene', 'et.microsoft', 'fi.microsoft', 'fi.lucene', 'fr.microsoft',
        'fr.lucene', 'gl.lucene', 'de.microsoft', 'de.lucene', 'el.microsoft', 'el.lucene',
        'gu.microsoft', 'he.microsoft', 'hi.microsoft', 'hi.lucene', 'hu.microsoft', 'hu.lucene',
        'is.microsoft', 'id.microsoft', 'id.lucene', 'ga.lucene', 'it.microsoft', 'it.lucene',
        'ja.microsoft', 'ja.lucene', 'kn.microsoft', 'ko.microsoft', 'ko.lucene', 'lv.microsoft',
        'lv.lucene', 'lt.microsoft', 'ml.microsoft', 'ms.microsoft', 'mr.microsoft', 'nb.microsoft',
        'no.lucene', 'fa.lucene', 'pl.microsoft', 'pl.lucene', 'pt-BR.microsoft', 'pt-BR.lucene', 'pt-
        PT.microsoft', 'pt-PT.lucene', 'pa.microsoft', 'ro.microsoft', 'ro.lucene', 'ru.microsoft',
        'ru.lucene', 'sr-cyrillic.microsoft', 'sr-latin.microsoft', 'sk.microsoft', 'sl.microsoft',
        'es.microsoft', 'es.lucene', 'sv.microsoft', 'sv.lucene', 'ta.microsoft', 'te.microsoft',
        'th.microsoft', 'th.lucene', 'tr.microsoft', 'tr.lucene', 'uk.microsoft', 'ur.microsoft',
        'vi.microsoft', 'standard.lucene', 'standardasciifolding.lucene', 'keyword', 'pattern',
        'simple', 'stop', 'whitespace'.
    :paramtype analyzer_name: str or ~azure.search.documents.indexes.models.LexicalAnalyzerName
    :keyword search_analyzer_name: The name of the analyzer used at search time for the field. It must be
        set together with indexAnalyzer and it cannot be set together with the analyzer option. This
        property cannot be set to the name of a language analyzer; use the analyzer property instead
        if you need a language analyzer. This analyzer can be updated on an existing field. Possible
        values include:
        'ar.microsoft', 'ar.lucene', 'hy.lucene', 'bn.microsoft', 'eu.lucene', 'bg.microsoft',
        'bg.lucene', 'ca.microsoft', 'ca.lucene', 'zh-Hans.microsoft', 'zh-Hans.lucene', 'zh-
        Hant.microsoft', 'zh-Hant.lucene', 'hr.microsoft', 'cs.microsoft', 'cs.lucene', 'da.microsoft',
        'da.lucene', 'nl.microsoft', 'nl.lucene', 'en.microsoft', 'en.lucene', 'et.microsoft',
        'fi.microsoft', 'fi.lucene', 'fr.microsoft', 'fr.lucene', 'gl.lucene', 'de.microsoft',
        'de.lucene', 'el.microsoft', 'el.lucene', 'gu.microsoft', 'he.microsoft', 'hi.microsoft',
        'hi.lucene', 'hu.microsoft', 'hu.lucene', 'is.microsoft', 'id.microsoft', 'id.lucene',
        'ga.lucene', 'it.microsoft', 'it.lucene', 'ja.microsoft', 'ja.lucene', 'kn.microsoft',
        'ko.microsoft', 'ko.lucene', 'lv.microsoft', 'lv.lucene', 'lt.microsoft', 'ml.microsoft',
        'ms.microsoft', 'mr.microsoft', 'nb.microsoft', 'no.lucene', 'fa.lucene', 'pl.microsoft',
        'pl.lucene', 'pt-BR.microsoft', 'pt-BR.lucene', 'pt-PT.microsoft', 'pt-PT.lucene',
        'pa.microsoft', 'ro.microsoft', 'ro.lucene', 'ru.microsoft', 'ru.lucene', 'sr-
        cyrillic.microsoft', 'sr-latin.microsoft', 'sk.microsoft', 'sl.microsoft', 'es.microsoft',
        'es.lucene', 'sv.microsoft', 'sv.lucene', 'ta.microsoft', 'te.microsoft', 'th.microsoft',
        'th.lucene', 'tr.microsoft', 'tr.lucene', 'uk.microsoft', 'ur.microsoft', 'vi.microsoft',
        'standard.lucene', 'standardasciifolding.lucene', 'keyword', 'pattern', 'simple', 'stop',
        'whitespace'.
    :paramtype search_analyzer_name: str or ~azure.search.documents.indexes.models.LexicalAnalyzerName
    :keyword index_analyzer_name: The name of the analyzer used at indexing time for the field.
        It must be set together with searchAnalyzer and it cannot be set together with the analyzer
        option.  This property cannot be set to the name of a language analyzer; use the analyzer
        property instead if you need a language analyzer. Once the analyzer is chosen, it cannot be
        changed for the field. Possible values include:
        'ar.microsoft', 'ar.lucene', 'hy.lucene', 'bn.microsoft', 'eu.lucene',
        'bg.microsoft', 'bg.lucene', 'ca.microsoft', 'ca.lucene', 'zh-Hans.microsoft', 'zh-
        Hans.lucene', 'zh-Hant.microsoft', 'zh-Hant.lucene', 'hr.microsoft', 'cs.microsoft',
        'cs.lucene', 'da.microsoft', 'da.lucene', 'nl.microsoft', 'nl.lucene', 'en.microsoft',
        'en.lucene', 'et.microsoft', 'fi.microsoft', 'fi.lucene', 'fr.microsoft', 'fr.lucene',
        'gl.lucene', 'de.microsoft', 'de.lucene', 'el.microsoft', 'el.lucene', 'gu.microsoft',
        'he.microsoft', 'hi.microsoft', 'hi.lucene', 'hu.microsoft', 'hu.lucene', 'is.microsoft',
        'id.microsoft', 'id.lucene', 'ga.lucene', 'it.microsoft', 'it.lucene', 'ja.microsoft',
        'ja.lucene', 'kn.microsoft', 'ko.microsoft', 'ko.lucene', 'lv.microsoft', 'lv.lucene',
        'lt.microsoft', 'ml.microsoft', 'ms.microsoft', 'mr.microsoft', 'nb.microsoft', 'no.lucene',
        'fa.lucene', 'pl.microsoft', 'pl.lucene', 'pt-BR.microsoft', 'pt-BR.lucene', 'pt-PT.microsoft',
        'pt-PT.lucene', 'pa.microsoft', 'ro.microsoft', 'ro.lucene', 'ru.microsoft', 'ru.lucene', 'sr-
        cyrillic.microsoft', 'sr-latin.microsoft', 'sk.microsoft', 'sl.microsoft', 'es.microsoft',
        'es.lucene', 'sv.microsoft', 'sv.lucene', 'ta.microsoft', 'te.microsoft', 'th.microsoft',
        'th.lucene', 'tr.microsoft', 'tr.lucene', 'uk.microsoft', 'ur.microsoft', 'vi.microsoft',
        'standard.lucene', 'standardasciifolding.lucene', 'keyword', 'pattern', 'simple', 'stop',
        'whitespace'.
    :paramtype index_analyzer_name: str or ~azure.search.documents.indexes.models.LexicalAnalyzerName
    :keyword synonym_map_names: A list of the names of synonym maps to associate with this field. Currently
        only one synonym map per field is supported. Assigning a synonym map to a field ensures that
        query terms targeting that field are expanded at query-time using the rules in the synonym map.
        This attribute can be changed on existing fields.
    :paramtype synonym_map_names: list[str]
    :return: The search field object.
    :rtype:  SearchField
    """
    typ = Collection(SearchFieldDataType.STRING) if collection else SearchFieldDataType.STRING
    result: Dict[str, Any] = {
        **kw,
        "name": name,
        "type": typ,
        "key": key,
        "searchable": searchable,
        "filterable": filterable,
        "facetable": facetable,
        "sortable": sortable,
        "hidden": hidden,
    }
    if analyzer_name:
        result["analyzer_name"] = analyzer_name
    if search_analyzer_name:
        result["search_analyzer_name"] = search_analyzer_name
    if index_analyzer_name:
        result["index_analyzer_name"] = index_analyzer_name
    if synonym_map_names:
        result["synonym_map_names"] = synonym_map_names
    return SearchField(**result)


def ComplexField(
    *,
    name: str,
    collection: bool = False,
    fields: Optional[List[SearchField]] = None,
    **kw,
) -> SearchField:
    """Configure a Complex or Complex collection field for an Azure Search Index

    :keyword name: Required. The name of the field, which must be unique within the fields collection
        of the index or parent field.
    :paramtype name: str
    :keyword collection: Whether this complex field is a collection (default False)
    :paramtype collection: bool
    :keyword fields: A list of sub-fields
    :paramtype fields: list[~azure.search.documents.indexes.models.SearchField]
    :return: The search field object.
    :rtype:  SearchField
    """
    typ = Collection(SearchFieldDataType.COMPLEX) if collection else SearchFieldDataType.COMPLEX
    result: Dict[str, Any] = {**kw, "name": name, "type": typ, "fields": fields}
    return SearchField(**result)


__all__: list[str] = [
    "ScoringFunction",
    "DistanceScoringFunction",
    "FreshnessScoringFunction",
    "MagnitudeScoringFunction",
    "RandomScoringFunction",
    "TagScoringFunction",
    "ContentUnderstandingSkill",
    "KnowledgeBase",
    "AzureOpenAIModelName",
    "SearchField",
    "SearchFieldDataType",
    "SearchIndexerDataSourceConnection",
    "SearchResourceEncryptionKey",
    "SimpleField",
    "SearchableField",
    "ComplexField",
]  # Add all objects you want publicly available to users at this package level


def patch_sdk():
    """Do not remove from this file.

    `patch_sdk` is a last resort escape hatch that allows you to do customizations
    you can't accomplish using the techniques described in
    https://aka.ms/azsdk/python/dpcodegen/python/customize
    """