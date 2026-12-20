# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import platform
import unittest

import pytest

import azure.cosmos
import azure.cosmos._utils as _utils
import test_config
from azure.cosmos import CosmosClient



@pytest.mark.cosmosEmulator
class TestsUtils(unittest.TestCase):
    """Utils Tests
    """

    def test_user_agent(self):
        user_agent = _utils.get_user_agent()

        expected_user_agent = "azsdk-python-cosmos/{} Python/{} ({})".format(
            azure.cosmos.__version__,
            platform.python_version(),
            platform.platform()
        )
        self.assertEqual(user_agent, expected_user_agent)

    def test_connection_string(self):
        client: CosmosClient = (azure.cosmos.CosmosClient
                                .from_connection_string(test_config.TestConfig.connection_str,
                                                        read_consistency_strategy="Session"))
        database_id = test_config.unique_database_id("connection-string")
        db = client.create_database(database_id)
        self.assertTrue(db is not None)
        client.delete_database(db.id)

    def test_add_args_to_kwargs(self):
        arg_names = ["arg1", "arg2", "arg3", "arg4"]
        args = ("arg1_val", "arg2_val", "arg3_val", "arg4_val")
        kwargs = {}

        # Test any number of positional arguments less than or equals to the number of argument names
        for num_args in range(len(arg_names)):
            args = tuple(f"arg{i+1}_val" for i in range(num_args))
            kwargs = {}
            _utils.add_args_to_kwargs(arg_names, args, kwargs)

            assert len(kwargs.keys()) == len(args)
            for arg_name, arg in zip(arg_names, args):
                assert arg_name in kwargs
                assert kwargs[arg_name] == arg

        # test if arg_name already in kwargs
        with pytest.raises(ValueError) as e:
            _utils.add_args_to_kwargs(arg_names, args, kwargs)
        assert str(e.value) == f"{arg_names[0]} cannot be used as positional and keyword argument at the same time."

        # Test if number of positional argument greater than expected argument names
        args = ("arg1_val", "arg2_val", "arg3_val", "arg4_val", "arg5_val")
        with pytest.raises(ValueError) as e:
            _utils.add_args_to_kwargs(arg_names, args, kwargs)
        assert str(e.value) == (f"Positional argument is out of range. Expected {len(arg_names)} arguments, "
                         f"but got {len(args)} instead. Please review argument list in API documentation.")
