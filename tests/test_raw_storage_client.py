import pytest
from botocore.exceptions import ClientError

from raw_storage import client_settings, ensure_bucket, upload_response


class FakeClient:
    """Records calls instead of talking to a server."""

    def __init__(self, head_error_code=None):
        self.head_error_code = head_error_code
        self.created = []
        self.puts = []

    def head_bucket(self, Bucket):
        if self.head_error_code:
            raise ClientError({"Error": {"Code": self.head_error_code}}, "HeadBucket")

    def create_bucket(self, **kwargs):
        self.created.append(kwargs)

    def put_object(self, **kwargs):
        self.puts.append(kwargs)


# --- client_settings ---

def test_local_settings_use_endpoint_path_style_and_keys():
    settings = client_settings({
        "S3_ENDPOINT_URL": "http://s3:8333",
        "S3_ACCESS_KEY": "ak",
        "S3_SECRET_KEY": "sk",
        "S3_REGION": "eu-west-1",
    })
    assert settings["endpoint_url"] == "http://s3:8333"
    assert settings["config"].s3 == {"addressing_style": "path"}
    assert settings["aws_access_key_id"] == "ak"
    assert settings["aws_secret_access_key"] == "sk"
    assert settings["region_name"] == "eu-west-1"


def test_aws_settings_have_no_endpoint_and_no_keys():
    settings = client_settings({"S3_REGION": "af-south-1"})
    assert "endpoint_url" not in settings
    assert "config" not in settings
    assert "aws_access_key_id" not in settings
    assert "aws_secret_access_key" not in settings


def test_region_defaults_to_us_east_1():
    assert client_settings({})["region_name"] == "us-east-1"


@pytest.mark.parametrize("env", [{"S3_ACCESS_KEY": "ak"}, {"S3_SECRET_KEY": "sk"}])
def test_only_one_key_is_rejected(env):
    with pytest.raises(ValueError):
        client_settings(env)


# --- ensure_bucket ---

def test_existing_bucket_is_not_created():
    client = FakeClient()
    assert ensure_bucket(client, "sarb-raw", "us-east-1") is False
    assert client.created == []


@pytest.mark.parametrize("code", ["404", "NoSuchBucket", "NotFound"])
def test_missing_bucket_is_created(code):
    client = FakeClient(head_error_code=code)
    assert ensure_bucket(client, "sarb-raw", "us-east-1") is True
    assert client.created == [{"Bucket": "sarb-raw"}]


def test_forbidden_is_raised_and_nothing_is_created():
    client = FakeClient(head_error_code="403")
    with pytest.raises(ClientError):
        ensure_bucket(client, "sarb-raw", "us-east-1")
    assert client.created == []


def test_region_outside_us_east_1_adds_location_constraint():
    client = FakeClient(head_error_code="404")
    ensure_bucket(client, "sarb-raw", "af-south-1")
    assert client.created == [{
        "Bucket": "sarb-raw",
        "CreateBucketConfiguration": {"LocationConstraint": "af-south-1"},
    }]


# --- upload_response ---

def test_upload_sends_utf8_bytes_with_json_content_type():
    client = FakeClient()
    upload_response(client, "sarb-raw", "raw/sarb/X/2026/12/21/id.json", '[{"Value": "5.4000"}]')
    assert client.puts == [{
        "Bucket": "sarb-raw",
        "Key": "raw/sarb/X/2026/12/21/id.json",
        "Body": b'[{"Value": "5.4000"}]',
        "ContentType": "application/json",
    }]
