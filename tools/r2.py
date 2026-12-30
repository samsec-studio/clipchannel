"""Cloudflare R2 (S3-compatible) storage for the pipeline vault.

Private bucket. Nothing here makes anything public: when another service (LimeSocial, Meta) needs
to fetch a file, it is handed a short-lived PRESIGNED link (presign()), so the bucket stays private.

Reads its settings from the environment first (GitHub secrets), else the matching NAME=value line in .env:
  R2_ENDPOINT_URL        https://<accountid>.r2.cloudflarestorage.com
  R2_ACCESS_KEY_ID       the S3 access key id   (generate in the Cloudflare dashboard: R2 > Manage API Tokens)
  R2_SECRET_ACCESS_KEY   the S3 secret key       (shown once, in the dashboard)
  R2_BUCKET_NAME         clipchannel-vault        (the default if unset)

Needs boto3 (pip install boto3). If boto3 or the settings are missing, every call degrades to a no-op
with a clear message, so the rest of the pipeline keeps running. No key or address is ever printed."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "tools"))
import notify                                                   # notify.setting(): env, then .env

BUCKET = notify.setting("R2_BUCKET_NAME") or "clipchannel-vault"
_CLIENT = None


def configured():
    """True only when an endpoint and both keys are present."""
    return bool(notify.setting("R2_ENDPOINT_URL") and notify.setting("R2_ACCESS_KEY_ID") and notify.setting("R2_SECRET_ACCESS_KEY"))


def client():
    """A cached boto3 S3 client pointed at R2, or None when it cannot be built (missing boto3 or settings)."""
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    if not configured():
        print("R2 is not set up (R2_ENDPOINT_URL / R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY). Skipping R2.")
        return None
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        print("R2 needs boto3 (pip install boto3). Skipping R2.")
        return None
    _CLIENT = boto3.client(
        "s3",
        endpoint_url=notify.setting("R2_ENDPOINT_URL"),
        aws_access_key_id=notify.setting("R2_ACCESS_KEY_ID"),
        aws_secret_access_key=notify.setting("R2_SECRET_ACCESS_KEY"),
        region_name="auto",
        config=Config(signature_version="s3v4", retries={"max_attempts": 4, "mode": "standard"}),
    )
    return _CLIENT


def upload(local_path, key, content_type="video/mp4"):
    """Put a local file at <key> in the bucket. Returns the key on success, else None."""
    c = client()
    if not c:
        return None
    try:
        c.upload_file(str(local_path), BUCKET, key, ExtraArgs={"ContentType": content_type})
        return key
    except Exception as x:                                       # noqa: BLE001 - boto3 raises many types; never let it crash the run
        print(f"R2 upload failed ({type(x).__name__}).")
        return None


def download(key, local_path):
    """Fetch <key> to a local path. Returns the path on success, else None."""
    c = client()
    if not c:
        return None
    try:
        Path(local_path).parent.mkdir(parents=True, exist_ok=True)
        c.download_file(BUCKET, key, str(local_path))
        return local_path
    except Exception as x:                                       # noqa: BLE001
        print(f"R2 download failed ({type(x).__name__}).")
        return None


def list_keys(prefix=""):
    """Every object key under <prefix>, oldest first. Empty list when R2 is off or nothing matches."""
    c = client()
    if not c:
        return []
    out = []
    try:
        token = None
        while True:
            kw = {"Bucket": BUCKET, "Prefix": prefix}
            if token:
                kw["ContinuationToken"] = token
            r = c.list_objects_v2(**kw)
            out += [o["Key"] for o in r.get("Contents", [])]
            if not r.get("IsTruncated"):
                break
            token = r.get("NextContinuationToken")
    except Exception as x:                                       # noqa: BLE001
        print(f"R2 list failed ({type(x).__name__}).")
    return out


def delete(key):
    """Remove one object. True on success."""
    c = client()
    if not c:
        return False
    try:
        c.delete_object(Bucket=BUCKET, Key=key)
        return True
    except Exception as x:                                       # noqa: BLE001
        print(f"R2 delete failed ({type(x).__name__}).")
        return False


def presign(key, expires=86400, method="get_object"):
    """A short-lived signed HTTPS link to one object, so an outside service can fetch it without the bucket being public.
    Default life is 24 hours. Returns the URL or None. The URL itself is a temporary credential: do not print or commit it."""
    c = client()
    if not c:
        return None
    try:
        return c.generate_presigned_url(method, Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=int(expires))
    except Exception as x:                                       # noqa: BLE001
        print(f"R2 presign failed ({type(x).__name__}).")
        return None


if __name__ == "__main__":                                      # a quick self-check: python tools/r2.py
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"bucket: {BUCKET}")
    print(f"configured: {configured()}")
    if configured():
        print(f"objects under raw/: {len(list_keys('raw/'))}")
