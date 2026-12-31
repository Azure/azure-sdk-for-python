# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

"""Replace a container's full text policy and check the service keeps the new settings."""

import re
import uuid
import pytest
from azure.cosmos import PartitionKey, exceptions
from azure.cosmos import CosmosClient
from replace_container._container_setup import SyncReplacementCase

@pytest.mark.cosmosSearchQuery
class TestFullTextPolicy(SyncReplacementCase):
    def _create_key_client(self):
        return CosmosClient(self.host, self.key)

    def test_replace_full_text_container(self):
        """Replace can both add a full text policy and change an existing one.

        Two rounds. First a container with no full text settings is replaced so
        it gains a policy and matching full text indexes. Then a container
        created with them already in place is replaced with the path changed to
        ``/new_path``.

        Each round checks the new values arrived and also that the result
        differs from what was there before. That second check is what stops the
        test passing when a replace quietly ignores the request and leaves the
        old settings in place.

        As with vector search, the policy and the indexes live in different
        parts of the definition and have to move together.
        """
        # Replace a container without a full text policy and full text indexing policy

        created_container = self.test_db.create_container(
            id='full_text_container' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/id")
        )
        created_container_properties = created_container.read()
        full_text_policy = {
            "defaultLanguage": "en-US",
            "fullTextPaths": [
                {
                    "path": "/abstract",
                    "language": "en-US"
                }
            ]
        }
        indexing_policy = {
            "fullTextIndexes": [
                {"path": "/abstract"}
            ]
        }

        # Replace the container with new policies
        replaced_container = self.test_db.replace_container(
            container=created_container.id,
            partition_key=PartitionKey(path="/id"),
            full_text_policy=full_text_policy,
            indexing_policy=indexing_policy
        )
        properties = replaced_container.read()
        assert properties["fullTextPolicy"]["defaultLanguage"] == full_text_policy["defaultLanguage"]
        assert properties["fullTextPolicy"]["fullTextPaths"] == full_text_policy["fullTextPaths"]
        assert properties["indexingPolicy"]['fullTextIndexes'] == indexing_policy['fullTextIndexes']
        assert created_container_properties['indexingPolicy'] != properties['indexingPolicy']
        self.test_db.delete_container(created_container.id)

        # Replace a container with a valid full text policy and full text indexing policy
        created_container = self.test_db.create_container(
            id='full_text_container' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/id"),
            full_text_policy=full_text_policy,
            indexing_policy=indexing_policy
        )
        created_container_properties = created_container.read()
        assert created_container_properties["fullTextPolicy"]["defaultLanguage"] == full_text_policy["defaultLanguage"]
        assert created_container_properties["fullTextPolicy"]["fullTextPaths"] == full_text_policy["fullTextPaths"]
        assert created_container_properties["indexingPolicy"]['fullTextIndexes'] == indexing_policy['fullTextIndexes']

        # Replace the container with new policies
        full_text_policy['fullTextPaths'][0]['path'] = "/new_path"
        indexing_policy['fullTextIndexes'][0]['path'] = "/new_path"
        replaced_container = self.test_db.replace_container(
            container=created_container.id,
            partition_key=PartitionKey(path="/id"),
            full_text_policy=full_text_policy,
            indexing_policy=indexing_policy
        )
        properties = replaced_container.read()
        assert properties["fullTextPolicy"]["defaultLanguage"] == full_text_policy["defaultLanguage"]
        assert properties["fullTextPolicy"]["fullTextPaths"] == full_text_policy["fullTextPaths"]
        assert properties["indexingPolicy"]['fullTextIndexes'] == indexing_policy['fullTextIndexes']
        assert created_container_properties['fullTextPolicy'] != properties['fullTextPolicy']
        assert created_container_properties["indexingPolicy"] != properties["indexingPolicy"]
        self.test_db.delete_container(created_container.id)

    supported_languages = {
        "EnglishUS": "en-US",
        "FrenchFR": "fr-FR",
        "GermanDE": "de-DE",
        "ItalianIT": "it-IT",
        "PortugueseBR": "pt-BR",
        "PortuguesePT": "pt-PT",
        "SpanishES": "es-ES",
    }

    @pytest.mark.skip(reason="environment-gap: needs an account with full-text search in several languages; no test pipeline has one yet.")
    def test_supported_languages_in_full_text_policy(self):
        # Create the container with English as the default language
        full_text_policy = {
            "defaultLanguage": "en-US",
            "fullTextPaths": [
                {"path": "/abstract", "language": "en-US"}
            ]
        }
        container = self.test_db.create_container(
            id='full_text_container' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/id"),
            full_text_policy=full_text_policy
        )
        try:
            for lang in self.supported_languages.values():
                updated_policy = {
                    "defaultLanguage": lang,
                    "fullTextPaths": [
                        {"path": "/abstract", "language": lang}
                    ]
                }
                replaced_container = self.test_db.replace_container(
                    container=container.id,
                    partition_key=PartitionKey(path="/id"),
                    full_text_policy=updated_policy
                )
                properties = replaced_container.read()
                assert properties["fullTextPolicy"]["defaultLanguage"] == updated_policy["defaultLanguage"]
                assert properties["fullTextPolicy"]["fullTextPaths"] == updated_policy["fullTextPaths"]
        finally:
            self.test_db.delete_container(container.id)

    @pytest.mark.skip(reason="environment-gap: needs an account with full-text search in several languages; no test pipeline has one yet.")
    def test_mismatched_default_and_path_languages(self):
        # Create the initial container with English as the default language
        full_text_policy = {
            "defaultLanguage": "en-US",
            "fullTextPaths": [
                {
                    "path": "/abstract",
                    "language": "en-US"
                }
            ]
        }
        container = self.test_db.create_container(
            id='full_text_container' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/id"),
            full_text_policy=full_text_policy
        )

        try:
            # Update the full text policy with mismatched default and path languages
            updated_policy = {
                "defaultLanguage": "en-US",
                "fullTextPaths": [
                    {
                        "path": "/abstract",
                        "language": "fr-FR"
                    }
                ]
            }
            replaced_container = self.test_db.replace_container(
                container=container.id,
                partition_key=PartitionKey(path="/id"),
                full_text_policy=updated_policy
            )
            properties = replaced_container.read()
            assert properties["fullTextPolicy"]["defaultLanguage"] == updated_policy["defaultLanguage"]
            assert properties["fullTextPolicy"]["fullTextPaths"] == updated_policy["fullTextPaths"]

        finally:
            # Delete the container at the end of the test
            self.test_db.delete_container(container.id)

    @pytest.mark.skip(reason="environment-gap: needs an account with full-text search in several languages; no test pipeline has one yet.")
    def test_replace_full_text_policy_with_different_languages(self):
        # Create the initial container with English as the default language
        full_text_policy = {
            "defaultLanguage": "en-US",
            "fullTextPaths": [
                {
                    "path": "/abstract",
                    "language": "en-US"
                }
            ]
        }
        container = self.test_db.create_container(
            id='full_text_container' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/id"),
            full_text_policy=full_text_policy
        )

        try:
            # Replace the full text policy with each supported language
            for language in self.supported_languages.values():
                updated_policy = {
                    "defaultLanguage": language,
                    "fullTextPaths": [
                        {
                            "path": "/abstract",
                            "language": language
                        }
                    ]
                }
                replaced_container = self.test_db.replace_container(
                    container=container.id,
                    partition_key=PartitionKey(path="/id"),
                    full_text_policy=updated_policy
                )
                properties = replaced_container.read()
                assert properties["fullTextPolicy"]["defaultLanguage"] == updated_policy["defaultLanguage"]
                assert properties["fullTextPolicy"]["fullTextPaths"] == updated_policy["fullTextPaths"]

        finally:
            # Delete the container at the end of the test
            self.test_db.delete_container(container.id)

    @pytest.mark.skip(reason="environment-gap: needs an account with full-text search in several languages; no test pipeline has one yet.")
    def test_replace_full_text_policy_with_different_path_languages(self):
        # Create the initial container with English as the default language
        full_text_policy = {
            "defaultLanguage": "en-US",
            "fullTextPaths": [
                {
                    "path": "/abstract",
                    "language": "en-US"
                }
            ]
        }
        container = self.test_db.create_container(
            id='full_text_container' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/id"),
            full_text_policy=full_text_policy
        )

        try:
            # Replace the full text policy with each supported path language
            for language in self.supported_languages.values():
                updated_policy = {
                    "defaultLanguage": "en-US",  # Keep default language as English
                    "fullTextPaths": [
                        {
                            "path": "/abstract",
                            "language": language
                        }
                    ]
                }
                replaced_container = self.test_db.replace_container(
                    container=container.id,
                    partition_key=PartitionKey(path="/id"),
                    full_text_policy=updated_policy
                )
                properties = replaced_container.read()
                assert properties["fullTextPolicy"]["defaultLanguage"] == updated_policy["defaultLanguage"]
                assert properties["fullTextPolicy"]["fullTextPaths"] == updated_policy["fullTextPaths"]

        finally:
            # Delete the container at the end of the test
            self.test_db.delete_container(container.id)

    @pytest.mark.skip(reason="environment-gap: needs an account with full-text search in several languages; no test pipeline has one yet.")
    def test_unsupported_language_in_full_text_policy(self):
        # Create the container with English as the default language
        full_text_policy = {
            "defaultLanguage": "en-US",
            "fullTextPaths": [
                {
                    "path": "/abstract",
                    "language": "en-US"
                }
            ]
        }
        container = self.test_db.create_container(
            id='full_text_container' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/id"),
            full_text_policy=full_text_policy
        )
        try:
            # Replace the full-text policy with an unsupported language
            updated_policy = {
                "defaultLanguage": "en-US",
                "fullTextPaths": [
                    {
                        "path": "/abstract",
                        "language": "unsupported-LANG"
                    }
                ]
            }
            try:
                self.test_db.replace_container(
                    container=container.id,
                    partition_key=PartitionKey(path="/id"),
                    full_text_policy=updated_policy
                )
                pytest.fail("Container replacement should have failed for unsupported language.")
            except exceptions.CosmosHttpResponseError as e:
                assert e.status_code == 400
                assert re.search(
                        r"the full.text policy contains an unsupported language",
                        e.http_error_message, re.IGNORECASE)
        finally:
            self.test_db.delete_container(container.id)
