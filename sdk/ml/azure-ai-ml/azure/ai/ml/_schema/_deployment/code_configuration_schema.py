# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

# pylint: disable=unused-argument

import logging
from typing import Any

from marshmallow import fields, post_load

from azure.ai.ml._schema.core.schema import PathAwareSchema
from azure.ai.ml._utils._path_containment import validate_local_path_in_spec_dir
from azure.ai.ml.constants._common import BASE_PATH_CONTEXT_KEY

module_logger = logging.getLogger(__name__)


class CodeConfigurationSchema(PathAwareSchema):
    code = fields.Str()
    scoring_script = fields.Str()

    @post_load
    def make(self, data: Any, **kwargs: Any) -> Any:
        from azure.ai.ml.entities import CodeConfiguration

        validate_local_path_in_spec_dir(data.get("code"), self.context[BASE_PATH_CONTEXT_KEY], "code")
        return CodeConfiguration(**data)
