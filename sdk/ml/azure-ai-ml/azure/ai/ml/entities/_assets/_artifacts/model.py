# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
from collections.abc import Mapping
from os import PathLike
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from azure.ai.ml._restclient.arm_ml_service.models import (
    FlavorData,
    ModelContainer,
    ModelVersion,
    ModelVersionProperties,
)
from azure.ai.ml._schema import ModelSchema
from azure.ai.ml._utils._arm_id_utils import AMLNamedArmId, AMLVersionedArmId
from azure.ai.ml._utils._asset_utils import get_ignore_file, get_object_hash
from azure.ai.ml.constants._common import (
    BASE_PATH_CONTEXT_KEY,
    LONG_URI_FORMAT,
    PARAMS_OVERRIDE_KEY,
    ArmConstants,
    AssetTypes,
)
from azure.ai.ml.entities._assets import Artifact
from azure.ai.ml.entities._assets.default_deployment_template import DeploymentTemplateReference
from azure.ai.ml.entities._assets.intellectual_property import IntellectualProperty
from azure.ai.ml.entities._system_data import SystemData
from azure.ai.ml.entities._util import get_sha256_string, load_from_dict

from .artifact import ArtifactStorageInfo


class Model(Artifact):  # pylint: disable=too-many-instance-attributes
    """Model for training and scoring.

    :keyword name: The name of the model. Defaults to a random GUID.
    :paramtype name: Optional[str]
    :keyword version: The version of the model. Defaults to "1" if either no name or an unregistered name is provided.
        Otherwise, defaults to autoincrement from the last registered version of the model with that name.
    :paramtype version: Optional[str]
    :keyword type: The storage format for this entity, used for NCD (Novel Class Discovery). Accepted values are
        "custom_model", "mlflow_model", or "triton_model". Defaults to "custom_model".
    :paramtype type: Optional[str]
    :keyword utc_time_created: The date and time when the model was created, in
        UTC ISO 8601 format. (e.g. '2020-10-19 17:44:02.096572').
    :paramtype utc_time_created: Optional[str]
    :keyword flavors: The flavors in which the model can be interpreted. Defaults to None.
    :paramtype flavors: Optional[dict[str, Any]]
    :keyword path: A remote uri or a local path pointing to a model. Defaults to None.
    :paramtype path: Optional[str]
    :keyword description: The description of the resource. Defaults to None
    :paramtype description: Optional[str]
    :keyword tags: Tag dictionary. Tags can be added, removed, and updated. Defaults to None.
    :paramtype tags: Optional[dict[str, str]]
    :keyword properties: The asset property dictionary. Defaults to None.
    :paramtype properties: Optional[dict[str, str]]
    :keyword stage: The stage of the resource. Defaults to None.
    :paramtype stage: Optional[str]
    :keyword default_deployment_template: The default deployment template reference for the model. Defaults to None.
    :paramtype default_deployment_template: Optional[DeploymentTemplateReference]
    :keyword allowed_deployment_templates: List of allowed deployment template references for the model.
    :paramtype allowed_deployment_templates: Optional[list[DeploymentTemplateReference]]
    :param kwargs: A dictionary of additional configuration parameters.
    :type kwargs: Optional[dict]

    .. admonition:: Example:

        .. literalinclude:: ../samples/ml_samples_misc.py
            :start-after: [START model_entity_create]
            :end-before: [END model_entity_create]
            :language: python
            :dedent: 8
            :caption: Creating a Model object.
    """

    def __init__(
        self,
        *,
        name: Optional[str] = None,
        version: Optional[str] = None,
        type: Optional[str] = None,  # pylint: disable=redefined-builtin
        path: Optional[Union[str, PathLike]] = None,
        utc_time_created: Optional[str] = None,
        flavors: Optional[Dict[str, Dict[str, Any]]] = None,
        description: Optional[str] = None,
        tags: Optional[Dict] = None,
        properties: Optional[Dict] = None,
        stage: Optional[str] = None,
        default_deployment_template: Optional[DeploymentTemplateReference] = None,
        allowed_deployment_templates: Optional[List[DeploymentTemplateReference]] = None,
        **kwargs: Any,
    ) -> None:
        self.job_name = kwargs.pop("job_name", None)
        self._intellectual_property = kwargs.pop("intellectual_property", None)
        self._system_metadata = kwargs.pop("system_metadata", None)
        super().__init__(
            name=name,
            version=version,
            path=path,
            description=description,
            tags=tags,
            properties=properties,
            **kwargs,
        )
        self.utc_time_created = utc_time_created
        self.flavors = dict(flavors) if flavors else None
        self._arm_type = ArmConstants.MODEL_VERSION_TYPE
        self.type = type or AssetTypes.CUSTOM_MODEL
        self.stage = stage
        # Handle default_deployment_template - can be passed as dict or DeploymentTemplateReference object
        self.default_deployment_template: Optional[DeploymentTemplateReference]
        if isinstance(default_deployment_template, dict):
            self.default_deployment_template = DeploymentTemplateReference(**default_deployment_template)
        else:
            self.default_deployment_template = default_deployment_template
        # Handle allowed_deployment_templates - can be list of dicts or DeploymentTemplateReference objects
        self.allowed_deployment_templates: Optional[List[DeploymentTemplateReference]] = None
        if allowed_deployment_templates:
            self.allowed_deployment_templates = [
                DeploymentTemplateReference(**item) if isinstance(item, dict) else item
                for item in allowed_deployment_templates
            ]
        if self._is_anonymous and self.path:
            _ignore_file = get_ignore_file(self.path)
            _upload_hash = get_object_hash(self.path, _ignore_file, spec_root=getattr(self, "_spec_root", None))
            self.name = get_sha256_string(_upload_hash)

    @classmethod
    def _load(
        cls,
        data: Optional[Dict] = None,
        yaml_path: Optional[Union[PathLike, str]] = None,
        params_override: Optional[list] = None,
        **kwargs: Any,
    ) -> "Model":
        params_override = params_override or []
        data = data or {}
        context = {
            BASE_PATH_CONTEXT_KEY: Path(yaml_path).parent if yaml_path else Path("./"),
            PARAMS_OVERRIDE_KEY: params_override,
        }
        res: Model = load_from_dict(ModelSchema, data, context, **kwargs)
        return res

    def _to_dict(self) -> Dict:
        return dict(ModelSchema(context={BASE_PATH_CONTEXT_KEY: "./"}).dump(self))

    @classmethod
    def _from_rest_object(cls, model_rest_object: ModelVersion) -> "Model":
        rest_model_version: ModelVersionProperties = model_rest_object.properties
        arm_id = AMLVersionedArmId(arm_id=model_rest_object.id)
        model_stage = rest_model_version.stage if hasattr(rest_model_version, "stage") else None
        # system_metadata is an attribute on msrest models. On arm hybrid models it is only present as a raw mapping
        # key: the registry data-plane api-version returns it snake_case, newer api-versions return it camelCase.
        model_system_metadata = getattr(rest_model_version, "system_metadata", None)
        if model_system_metadata is None and isinstance(rest_model_version, Mapping):
            # Compare against None rather than truthiness so an explicitly empty mapping is preserved.
            model_system_metadata = rest_model_version.get("system_metadata")
            if model_system_metadata is None:
                model_system_metadata = rest_model_version.get("systemMetadata")
        if hasattr(rest_model_version, "flavors"):
            flavors = {key: flavor.data for key, flavor in rest_model_version.flavors.items()}

        # Handle default_deployment_template from REST object (attribute for msrest models, camelCase mapping key for
        # arm hybrid models returned by the registry data-plane).
        default_deployment_template = None
        _ddt = getattr(rest_model_version, "default_deployment_template", None)
        if _ddt is None and isinstance(rest_model_version, Mapping):
            _ddt = rest_model_version.get("defaultDeploymentTemplate")
        if _ddt:
            if isinstance(_ddt, dict):
                default_deployment_template = DeploymentTemplateReference(
                    asset_id=_ddt.get("asset_id") or _ddt.get("assetId")
                )
            else:
                # Handle case where it's already an object with asset_id attribute
                default_deployment_template = DeploymentTemplateReference(asset_id=getattr(_ddt, "asset_id", None))

        # Handle allowed_deployment_templates from REST object
        allowed_deployment_templates = None
        _adt = getattr(rest_model_version, "allowed_deployment_templates", None)
        if _adt is None and isinstance(rest_model_version, Mapping):
            _adt = rest_model_version.get("allowedDeploymentTemplates")
        if _adt and isinstance(_adt, list):
            allowed_deployment_templates = []
            for item in _adt:
                if isinstance(item, dict):
                    allowed_deployment_templates.append(
                        DeploymentTemplateReference(asset_id=item.get("asset_id") or item.get("assetId"))
                    )
                else:
                    allowed_deployment_templates.append(
                        DeploymentTemplateReference(asset_id=getattr(item, "asset_id", None))
                    )

        # Handle intellectual_property (attribute for msrest models, camelCase mapping key for arm hybrid
        # models returned by the shared arm_ml_service client).
        _ip_rest = getattr(rest_model_version, "intellectual_property", None)
        if _ip_rest is None and isinstance(rest_model_version, Mapping):
            _ip_rest = rest_model_version.get("intellectualProperty")

        model = Model(
            id=model_rest_object.id,
            name=arm_id.asset_name,
            version=arm_id.asset_version,
            path=rest_model_version.model_uri,
            description=rest_model_version.description,
            tags=rest_model_version.tags,
            flavors=flavors,  # pylint: disable=possibly-used-before-assignment
            properties=rest_model_version.properties,
            stage=model_stage,
            # pylint: disable=protected-access
            creation_context=SystemData._from_rest_object(model_rest_object.system_data),
            type=rest_model_version.model_type,
            job_name=rest_model_version.job_name,
            intellectual_property=(IntellectualProperty._from_rest_object(_ip_rest) if _ip_rest else None),
            system_metadata=model_system_metadata,
            default_deployment_template=default_deployment_template,
            allowed_deployment_templates=allowed_deployment_templates,
        )
        return model

    @classmethod
    def _from_container_rest_object(cls, model_container_rest_object: ModelContainer) -> "Model":
        model = Model(
            name=model_container_rest_object.name,
            version="1",
            id=model_container_rest_object.id,
            # pylint: disable=protected-access
            creation_context=SystemData._from_rest_object(model_container_rest_object.system_data),
        )
        model.latest_version = model_container_rest_object.properties.latest_version

        # Setting version to None since if version is not provided it is defaulted to "1".
        # This should go away once container concept is finalized.
        model.version = None
        return model

    def _to_rest_object(self) -> ModelVersion:
        # arm ModelVersion for all cases. arm lacks the registry deployment-template fields, so carry them as camelCase
        # wire keys (byte-identical to the legacy v2021_10 ``ModelVersionData``). NOTE: the legacy v2021_10
        # ``ModelVersionDetails`` had NO ``stage`` field, so models WITH deployment templates dropped ``stage`` on the
        # wire; that quirk is preserved by omitting ``stage`` when a deployment template is present.
        has_deployment_template = bool(self.default_deployment_template or self.allowed_deployment_templates)
        # The legacy v2021_10 ``ModelVersionDetails`` typed tags/properties as ``{str}``; msrest coerced every value to
        # a string on the wire (e.g. YAML ``abc: 123`` -> ``"123"``). The arm hybrid model keeps the native type, so
        # coerce here to stay byte-identical.
        tags = {k: str(v) for k, v in self.tags.items() if v is not None} if self.tags else self.tags
        properties = (
            {k: str(v) for k, v in self.properties.items() if v is not None} if self.properties else self.properties
        )
        model_version = ModelVersionProperties(
            description=self.description,
            tags=tags,
            properties=properties,
            flavors=(
                {key: FlavorData(data=dict(value)) for key, value in self.flavors.items()} if self.flavors else None
            ),  # flatten OrderedDict to dict
            model_type=self.type,
            model_uri=self.path,
            stage=None if has_deployment_template else self.stage,
            is_anonymous=self._is_anonymous or False,
            is_archived=False,
        )
        model_version.system_metadata = self._system_metadata if hasattr(self, "_system_metadata") else None

        if self.default_deployment_template:
            model_version["defaultDeploymentTemplate"] = {"assetId": self.default_deployment_template.asset_id}
        if self.allowed_deployment_templates:
            model_version["allowedDeploymentTemplates"] = [
                {"assetId": adt.asset_id} for adt in self.allowed_deployment_templates
            ]

        model_version_resource = ModelVersion(properties=model_version)

        return model_version_resource

    def _update_path(self, asset_artifact: ArtifactStorageInfo) -> None:
        # datastore_arm_id is null for registry scenario, so capture the full_storage_path
        if not asset_artifact.datastore_arm_id and asset_artifact.full_storage_path:
            self.path = asset_artifact.full_storage_path
        else:
            aml_datastore_id = AMLNamedArmId(asset_artifact.datastore_arm_id)
            self.path = LONG_URI_FORMAT.format(
                aml_datastore_id.subscription_id,
                aml_datastore_id.resource_group_name,
                aml_datastore_id.workspace_name,
                aml_datastore_id.asset_name,
                asset_artifact.relative_path,
            )

    def _to_arm_resource_param(self, **kwargs: Any) -> Dict:  # pylint: disable=unused-argument
        properties = self._to_rest_object().properties

        return {
            self._arm_type: {
                ArmConstants.NAME: self.name,
                ArmConstants.VERSION: self.version,
                ArmConstants.PROPERTIES_PARAMETER_NAME: properties.as_dict(),
            }
        }
