import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import settings


class ObjectStorage:
    """S3-compatible storage client supporting both local MinIO and Cloudflare R2."""

    def __init__(self) -> None:
        self.bucket = settings.storage_bucket_name
        common = dict(
            service_name="s3",
            aws_access_key_id=settings.storage_access_key_id,
            aws_secret_access_key=settings.storage_secret_access_key,
            region_name=settings.storage_region,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
            ),
        )
        # Internal client for server-to-storage HEAD/DELETE calls
        self.internal_client = boto3.client(
            endpoint_url=settings.storage_endpoint_url,
            **common,
        )
        # Public-endpoint client so presigned URLs work from browser/desktop clients
        self.public_client = boto3.client(
            endpoint_url=settings.storage_public_endpoint_url,
            **common,
        )

    def create_presigned_put(
        self,
        object_key: str,
        content_type: str = "image/webp",
        expires_in: int = 300,
    ) -> str:
        return self.public_client.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": self.bucket,
                "Key": object_key,
                "ContentType": content_type,
            },
            ExpiresIn=expires_in,
        )

    def create_presigned_get(self, object_key: str, expires_in: int = 3600) -> str:
        return self.public_client.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )

    def object_exists(self, object_key: str) -> bool:
        try:
            self.internal_client.head_object(Bucket=self.bucket, Key=object_key)
            return True
        except ClientError:
            return False


_storage_singleton: ObjectStorage | None = None


def get_storage() -> ObjectStorage:
    global _storage_singleton
    if _storage_singleton is None:
        _storage_singleton = ObjectStorage()
    return _storage_singleton
