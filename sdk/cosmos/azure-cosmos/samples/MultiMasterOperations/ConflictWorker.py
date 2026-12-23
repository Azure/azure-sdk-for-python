import uuid
import time
from typing import Optional, Dict, Any
from multiprocessing.pool import ThreadPool
from azure.core import MatchConditions
from azure.cosmos import exceptions, PartitionKey
from azure.cosmos.http_constants import SubStatusCodes

class ConflictWorker(object):
    def __init__(self, database_name, basic_collection_name, lww_collection_name):
        self.clients = []
        self.basic_collection_link = "dbs/" + database_name + "/colls/" + basic_collection_name
        self.lww_collection_link = "dbs/" + database_name + "/colls/" + lww_collection_name

        self.database_name = database_name
        self.basic_collection_name = basic_collection_name
        self.lww_collection_name = lww_collection_name

    def add_client(self, client, preferred_region):
        self.clients.append((client, preferred_region))

    def initialize_async(self):
        create_client, _ = self.clients[0]
        try:
            database = create_client.create_database(self.database_name)
        except exceptions.CosmosResourceExistsError:
            database = create_client.get_database_client(self.database_name)

        self.create_document_collection(database, self.basic_collection_name, None)

        lww_conflict_resolution_policy = {'mode': 'LastWriterWins', 'conflictResolutionPath': '/regionId'}

        self.create_document_collection(database, self.lww_collection_name, lww_conflict_resolution_policy)


    def create_document_collection (self, database, collection_id, conflict_resolution_policy):
        try:
            return database.create_container(
                id=collection_id, partition_key=PartitionKey(path="/id"),
                conflict_resolution_policy=conflict_resolution_policy,
            )
        except exceptions.CosmosResourceExistsError:
            container = database.get_container_client(collection_id)
            for attempt in range(10):
                try:
                    properties = container.read()
                    break
                except exceptions.CosmosResourceNotFoundError as error:
                    if error.sub_status != SubStatusCodes.CONTAINER_CREATE_IN_PROGRESS or attempt == 9:
                        raise
                    time.sleep(min(0.1 * 2**attempt, 1))
            if properties["partitionKey"]["paths"] != ["/id"]:
                raise ValueError(f"Unexpected partition key for {collection_id}")
            return container

    def run_LWW_conflict_async(self):
        print("\r\nInsert Conflict\r\n")
        self.run_insert_conflict_on_LWW_async()

        print("\r\nUpdate Conflict\r\n")
        self.run_update_conflict_on_LWW_async()

        print("\r\nDelete Conflict\r\n")
        self.run_delete_conflict_on_LWW_async()

    def run_insert_conflict_on_LWW_async(self):
        while True:
            print("1) Performing conflicting insert across %d regions on %s" % (len(self.clients), self.lww_collection_link))

            id = str(uuid.uuid4())
            i = 0
            pool = ThreadPool(processes = len(self.clients))
            insert_document_futures = []
            for client, region in self.clients:
                conflict_document = {'id': id, 'regionId': i, 'preferredRegion': region}
                insert_document_future = pool.apply_async(self.try_insert_document, (client, self.lww_collection_name, conflict_document))
                insert_document_futures.append(insert_document_future)
                i += 1

            inserted_documents = []
            for insert_document_future in insert_document_futures:
                inserted_document = insert_document_future.get()
                if inserted_document:
                    inserted_documents.append(inserted_document)

            if len(inserted_documents) > 1:
                print("2) Caused %d insert conflicts, verifying conflict resolution" % len(inserted_documents))
                time.sleep(2) #allow conflicts resolution to propagate
                self.validate_LWW_async(self.clients, inserted_documents, False)
                break
            else:
                print("Retrying insert to induce conflicts")

    def run_update_conflict_on_LWW_async(self):
        while True:
            id = str(uuid.uuid4())
            first_client, region = self.clients[0]
            conflict_document_for_insertion = {'id': id, 'regionId': 0, 'preferredRegion': region}
            conflict_document_for_insertion = self.try_insert_document(first_client, self.lww_collection_name, conflict_document_for_insertion)
            time.sleep(1) #1 Second for write to sync.

            print("1) Performing conflicting update across %d regions on %s" % (len(self.clients), self.lww_collection_link))

            i = 0
            etag = conflict_document_for_insertion['_etag']
            pool = ThreadPool(processes = len(self.clients))
            update_document_futures = []
            for client, region in self.clients:
                database = client.get_database_client(self.database_name)
                container = database.get_container_client(self.lww_collection_name)
                conflict_document = {'id': id, 'regionId': i, 'preferredRegion': region}
                update_document_future = pool.apply_async(self.try_update_document, (container, conflict_document, etag))
                update_document_futures.append(update_document_future)
                i += 1

            update_documents = []
            for update_document_future in update_document_futures:
                update_document = update_document_future.get()
                if update_document:
                    update_documents.append(update_document)

            if len(update_documents) > 1:
                print("2) Caused %d update conflicts, verifying conflict resolution" % len(update_documents))
                time.sleep(2) #allow conflicts resolution to propagate
                self.validate_LWW_async(self.clients, update_documents, False)
                break
            else:
                print("Retrying update to induce conflicts")

    def run_delete_conflict_on_LWW_async(self):
        while True:
            id = str(uuid.uuid4())
            first_client, region = self.clients[0]
            conflict_document_for_insertion = {'id': id, 'regionId': 0, 'preferredRegion': region}
            conflict_document_for_insertion = self.try_insert_document(first_client, self.lww_collection_name, conflict_document_for_insertion)
            time.sleep(1) #1 Second for write to sync.

            print("1) Performing conflicting update/delete across %d regions on %s" % (len(self.clients), self.lww_collection_link))

            i = 0
            etag = conflict_document_for_insertion['_etag']
            pool = ThreadPool(processes = len(self.clients))
            delete_document_futures = []
            for client, region in self.clients:
                database = client.get_database_client(self.database_name)
                container = database.get_container_client(self.lww_collection_name)
                conflict_document = {'id': id, 'regionId': i, 'preferredRegion': region}
                delete_document_future = pool.apply_async(self.try_update_or_delete_document, (container, conflict_document, etag))
                delete_document_futures.append(delete_document_future)
                i += 1

            delete_documents = []
            for delete_document_future in delete_document_futures:
                delete_document = delete_document_future.get()
                if delete_document:
                    delete_documents.append(delete_document)

            delete_succeeded = any(doc['regionId'] % 2 == 1 for doc in delete_documents)
            update_succeeded = any(doc['regionId'] % 2 == 0 for doc in delete_documents)
            if delete_succeeded and update_succeeded:
                print("2) An update and a delete succeeded; verifying that the delete won")
                time.sleep(2) #allow conflicts resolution to propagate
                # Delete should always win.
                self.validate_LWW_async(self.clients, delete_documents, True)
                break
            else:
                print("Retrying update/delete to induce conflicts")

    def try_insert_document(self, client, collection_name, document):
        try:
            database = client.get_database_client(self.database_name)
            container = database.get_container_client(collection_name)
            return container.create_item(document, no_response=False)
        except exceptions.CosmosResourceExistsError:
            print("Error found trying to insert document.")
            return None

    def try_update_document(self, container, document, etag):
        try:
            return container.replace_item(document['id'], document, etag=etag,
                                          match_condition=MatchConditions.IfNotModified, no_response=False)
        except (exceptions.CosmosResourceNotFoundError, exceptions.CosmosAccessConditionFailedError):
            # Lost synchronously or no document yet. No conflict is induced.
            return None

    def try_delete_document(self, container, document, etag):
        try:
            container.delete_item(document['id'], document['id'], etag=etag, match_condition=MatchConditions.IfNotModified)
            return document
        except (exceptions.CosmosResourceNotFoundError, exceptions.CosmosAccessConditionFailedError):
            #Lost synchronously. No conflict is induced.
            return None

    def try_update_or_delete_document(self, container, conflict_document, etag):
        if int(conflict_document['regionId']) % 2 == 1:
            #We delete from region 1, even though region 2 always win.
            return self.try_delete_document(container, conflict_document, etag)
        else:
            return self.try_update_document(container, conflict_document, etag)

    def validate_LWW_async(self, clients, conflict_document, has_delete_conflict):
        for client, region in clients:
            self.validate_LWW_async_internal(client, region, conflict_document, has_delete_conflict)

    def validate_LWW_async_internal(self, client, region, conflict_document, has_delete_conflict):
        database = client.get_database_client(self.database_name)
        container = database.get_container_client(self.lww_collection_name)

        if has_delete_conflict:
            while True:
                try:
                    container.read_item(conflict_document[0]['id'], conflict_document[0]['id'])
                    self.trace_error("Document %s is still visible (preferred region: %s)" %
                                     (conflict_document[0]['id'], region))

                    time.sleep(0.5)
                except exceptions.CosmosResourceNotFoundError:
                    print("Delete conflict won (preferred region: %s)" % region)
                    return

        winner_document: Optional[Dict[str, Any]] = None

        for document in conflict_document:
            if winner_document is None or int(winner_document['regionId']) <= int(document['regionId']):
                winner_document = document
        if winner_document is None:
            raise RuntimeError("No candidate document was returned for the conflict.")

        print("Document from region %d should be the winner" % int(winner_document['regionId']))

        while True:
            try:
                existing_document = container.read_item(winner_document['id'], winner_document['id'])

                if int(existing_document['regionId']) == int(winner_document['regionId']):
                    print("Found winner from region %d (preferred region: %s)" %
                          (int(existing_document['regionId']), region))
                    break
                else:
                    self.trace_error("Winner from region %d not yet visible (preferred region: %s); retrying" %
                                     (int(winner_document["regionId"]), region))

                    time.sleep(0.5)
            except exceptions.CosmosResourceNotFoundError:
                self.trace_error("Winner from region %d not yet visible (preferred region: %s); retrying" %
                                (int(winner_document["regionId"]), region))

                time.sleep(0.5)

    def trace_error(self, message):
        print('\n' + message + '\n')
