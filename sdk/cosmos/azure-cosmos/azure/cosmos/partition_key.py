# The MIT License (MIT)
# Copyright (c) 2014 Microsoft Corporation

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Create partition keys in the Azure Cosmos DB SQL API service.
"""
from typing import Sequence, Type, Union, overload
from typing_extensions import Literal


class _PartitionKeyKind:
    HASH: str = "Hash"
    MULTI_HASH: str = "MultiHash"


class _PartitionKeyVersion:
    V2: int = 2


class NonePartitionKeyValue:
    """Represents partition key missing from the document.
    """


class NullPartitionKeyValue:
    """Represents null value for a partition key.
    """


class _Empty:
    """Represents empty value for partitionKey when it's missing in an item belonging
    to a migrated container.
    """


class _Undefined:
    """Represents undefined value for partitionKey when it's missing in an item belonging
    to a multi-partition container.
    """


_SingularPartitionKeyType = Union[None, bool, float, int, str, Type[NonePartitionKeyValue], Type[NullPartitionKeyValue], _Empty, _Undefined] # pylint: disable=line-too-long
_SequentialPartitionKeyType = Sequence[_SingularPartitionKeyType]
PartitionKeyType = Union[_SingularPartitionKeyType, _SequentialPartitionKeyType]


class PartitionKey(dict):
    """Key used to partition a container into logical partitions.

    See https://learn.microsoft.com/azure/cosmos-db/partitioning-overview#choose-partitionkey
    for information on how to choose partition keys.

    This constructor supports multiple overloads:

    1. **Single Partition Key**:

       **Parameters**:
        - `path` (str): The path of the partition key.
        - `kind` (Literal["Hash"], optional): The kind of partition key. Defaults to "Hash".
        - `version` (int, optional): The version of the partition key. Defaults to 2.

       **Example**:
         >>> pk = PartitionKey(path="/id")

    2. **Hierarchical Partition Key**:

       **Parameters**:
        - `path` (list[str]): A list of paths representing the partition key, supports up to three hierarchical levels.
        - `kind` (Literal["MultiHash"], optional): The kind of partition key. Defaults to "MultiHash".
        - `version` (int, optional): The version of the partition key. Defaults to 2.

       **Example**:
         >>> pk = PartitionKey(path=["/id", "/category"], kind="MultiHash")

    :ivar str path: The path(s) of the partition key.
    :ivar str kind: The kind of partition key ("Hash" or "MultiHash") (default: "Hash").
    :ivar int version: The version of the partition key (default: 2).
    """

    @overload
    def __init__(self, path: list[str], *, kind: Literal["MultiHash"] = "MultiHash",
                 version: int = _PartitionKeyVersion.V2
    ) -> None:
        ...

    @overload
    def __init__(self, path: str, *, kind: Literal["Hash"] = "Hash",
                 version:int = _PartitionKeyVersion.V2
    ) -> None:
        ...

    def __init__(
        self,
        path: Union[str, list[str]],
        kind: Union[Literal["Hash", "MultiHash"], None] = None,
        version: int = _PartitionKeyVersion.V2,
    ) -> None:
        default_kind = _PartitionKeyKind.HASH if isinstance(path, str) else _PartitionKeyKind.MULTI_HASH
        super().__init__(paths=[path] if isinstance(path, str) else path,
                         kind=default_kind if kind is None else kind, version=version)

    def __repr__(self) -> str:
        return "<PartitionKey [{}]>".format(self.path)[:1024]

    @property
    def kind(self) -> Literal["MultiHash", "Hash"]:
        return self["kind"]

    @kind.setter
    def kind(self, value: Literal["MultiHash", "Hash"]) -> None:
        self["kind"] = value

    @property
    def path(self) -> str:
        if self.kind == _PartitionKeyKind.MULTI_HASH:
            return ''.join(self["paths"])
        return self["paths"][0]

    @path.setter
    def path(self, value: Union[str, list[str]]) -> None:
        if isinstance(value, str):
            self["paths"] = [value]
        else:
            self["paths"] = value

    @property
    def version(self) -> int:
        return self["version"]

    @version.setter
    def version(self, value: int) -> None:
        self["version"] = value


def _return_undefined_or_empty_partition_key(is_system_key: bool) -> Union[_Empty, _Undefined]:
    if is_system_key:
        return _Empty()
    return _Undefined()
