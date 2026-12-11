# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

# pylint: disable=protected-access

from base64 import b64encode
from pathlib import Path
from typing import Any, Dict, Optional, Union

from azure.ai.ml._schema._datastore._on_prem import HdfsSchema
from azure.ai.ml._utils._experimental import experimental
from azure.ai.ml.constants._common import BASE_PATH_CONTEXT_KEY, TYPE
from azure.ai.ml.entities._datastore.datastore import Datastore
from azure.ai.ml.entities._datastore.utils import _from_rest_datastore_credentials_preview
from azure.ai.ml.entities._util import load_from_dict

from ._constants import HTTP
from ._on_prem_credentials import KerberosKeytabCredentials, KerberosPasswordCredentials

# ``HdfsDatastore`` is absent from the arm_ml_service (2025-12) model set, so this entity serializes
# JSON-direct to the 2023-04 camelCase wire contract. ``datastoreType`` discriminator value is preserved.
_HDFS_DATASTORE_TYPE = "Hdfs"


@experimental
class HdfsDatastore(Datastore):
    """HDFS datastore that is linked to an Azure ML workspace.

    :keyword name: Name of the datastore.
    :paramtype name: str
    :keyword name_node_address: IP Address or DNS HostName.
    :paramtype name_node_address: str
    :keyword hdfs_server_certificate: The TLS cert of the HDFS server (optional).
        Needs to be a local path on create and will be a base64 encoded string on get.
    :paramtype hdfs_server_certificate: str
    :keyword protocol: http or https
    :paramtype protocol: str
    :keyword description: Description of the resource.
    :paramtype description: str
    :keyword tags: Tag dictionary. Tags can be added, removed, and updated.
    :paramtype tags: dict[str, str]
    :keyword properties: The asset property dictionary.
    :paramtype properties: dict[str, str]
    :keyword credentials: Credentials to use for Azure ML workspace to connect to the storage.
    :paramtype credentials: Union[KerberosKeytabCredentials, KerberosPasswordCredentials]
    :param kwargs: A dictionary of additional configuration parameters.
    :type kwargs: dict
    """

    def __init__(
        self,
        *,
        name: str,
        name_node_address: str,
        hdfs_server_certificate: Optional[str] = None,
        protocol: str = HTTP,
        description: Optional[str] = None,
        tags: Optional[Dict] = None,
        properties: Optional[Dict] = None,
        credentials: Optional[Union[KerberosKeytabCredentials, KerberosPasswordCredentials]],
        **kwargs: Any
    ):
        kwargs[TYPE] = _HDFS_DATASTORE_TYPE
        super().__init__(
            name=name, description=description, tags=tags, properties=properties, credentials=credentials, **kwargs
        )

        self.hdfs_server_certificate = hdfs_server_certificate
        self.name_node_address = name_node_address
        self.protocol = protocol

    def _to_rest_object(self) -> Dict[str, Any]:
        use_this_cert = None
        if self.hdfs_server_certificate:
            # deliberately exempt from the spec root containment of local paths: credential files legitimately
            # live outside of the repository, and the value is only returned via listSecrets.
            with open(self.hdfs_server_certificate, "rb") as f:
                use_this_cert = b64encode(f.read()).decode("utf-8")
        properties: Dict[str, Any] = {
            "credentials": self.credentials._to_rest_object(),
            "datastoreType": _HDFS_DATASTORE_TYPE,
            "nameNodeAddress": self.name_node_address,
            "protocol": self.protocol,
        }
        if use_this_cert is not None:
            properties["hdfsServerCertificate"] = use_this_cert
        if self.description is not None:
            properties["description"] = self.description
        if self.tags is not None:
            properties["tags"] = self.tags
        return {"properties": properties}

    @classmethod
    def _load_from_dict(cls, data: Dict, context: Dict, additional_message: str, **kwargs: Any) -> "HdfsDatastore":
        res: HdfsDatastore = load_from_dict(HdfsSchema, data, context, additional_message)
        return res

    @classmethod
    def _from_rest_object(cls, datastore_resource: Any) -> "HdfsDatastore":
        # ``HdfsDatastore`` is absent from arm_ml_service; the operation client returns the base
        # datastore envelope, so read the Hdfs-specific fields via mapping access.
        properties = datastore_resource.properties
        return HdfsDatastore(
            name=datastore_resource.name,
            id=datastore_resource.id,
            credentials=_from_rest_datastore_credentials_preview(properties.get("credentials")),
            hdfs_server_certificate=properties.get("hdfsServerCertificate"),
            name_node_address=properties.get("nameNodeAddress"),
            protocol=properties.get("protocol"),
            description=properties.get("description"),
            tags=properties.get("tags"),
        )

    def __eq__(self, other: Any) -> bool:
        res: bool = (
            super().__eq__(other)
            and self.hdfs_server_certificate == other.hdfs_server_certificate
            and self.name_node_address == other.name_node_address
            and self.protocol == other.protocol
        )
        return res

    def __ne__(self, other: Any) -> bool:
        return not self.__eq__(other)

    def _to_dict(self) -> Dict:
        context = {BASE_PATH_CONTEXT_KEY: Path(".").parent}
        res: dict = HdfsSchema(context=context).dump(self)
        return res
