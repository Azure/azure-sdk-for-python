# Use a test account with multiple write regions. Separate its region names with semicolons.
class Configurations(object):
    ENDPOINT = "ENDPOINT"
    ACCOUNT_KEY = "MASTER_KEY"
    REGIONS = "REGIONS"
    DATABASE_NAME = "multimaster_demo_db"
    BASIC_COLLECTION_NAME = "basic_coll"
    LWW_COLLECTION_NAME = "lww_coll"
