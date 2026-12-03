"""Media storage (Cloudflare R2 via the S3 API). Swappable: any S3-compatible store works.
Env: R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET. If unset, storage is disabled (local only)."""
import os, mimetypes


def _client():
    acct = os.environ.get('R2_ACCOUNT_ID'); key = os.environ.get('R2_ACCESS_KEY_ID'); sec = os.environ.get('R2_SECRET_ACCESS_KEY')
    if not (acct and key and sec and os.environ.get('R2_BUCKET')):
        return None
    import boto3
    return boto3.client('s3', endpoint_url=f'https://{acct}.r2.cloudflarestorage.com', aws_access_key_id=key,
                        aws_secret_access_key=sec, region_name='auto')


def enabled():
    return _client() is not None


def exists(key):
    c = _client()
    if not c: return False
    try:
        c.head_object(Bucket=os.environ['R2_BUCKET'], Key=key); return True
    except Exception:
        return False


def upload(local_path, key):
    c = _client()
    if not c: return None
    ct = mimetypes.guess_type(local_path)[0] or 'application/octet-stream'
    c.upload_file(local_path, os.environ['R2_BUCKET'], key, ExtraArgs={'ContentType': ct})
    if not exists(key):
        raise RuntimeError(f'upload verification failed for {key}')
    return key


def presign(key, seconds=3600):
    c = _client()
    if not c or not key: return None
    return c.generate_presigned_url('get_object', Params={'Bucket': os.environ['R2_BUCKET'], 'Key': key}, ExpiresIn=seconds)
