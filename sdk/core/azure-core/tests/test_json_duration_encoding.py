# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import json
from datetime import timedelta

from azure.core.serialization import AzureJSONEncoder


def encode_duration(value):
    return json.loads(json.dumps(value, cls=AzureJSONEncoder))


def test_negative_duration_sign():
    assert encode_duration(timedelta(seconds=-1)) == "-PT01S"
    assert encode_duration(timedelta(microseconds=-1)) == "-PT00.000001S"
    assert encode_duration(timedelta(days=-1)) == "-P1DT00H00M00S"


def test_long_duration_precision():
    assert encode_duration(timedelta(days=300000, microseconds=1)) == "P300000DT00H00M00.000001S"
    assert encode_duration(timedelta.max) == "P999999999DT23H59M59.999999S"
    assert encode_duration(timedelta.min) == "-P999999999DT00H00M00S"


def test_existing_duration_formats():
    assert encode_duration(timedelta()) == "PT00S"
    assert encode_duration(timedelta(minutes=1, milliseconds=250)) == "PT01M00.25S"
    assert encode_duration(timedelta(days=4, hours=12, minutes=30, seconds=5)) == "P4DT12H30M05S"
