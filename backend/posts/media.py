"""Règles sur les fichiers envoyés vers Cloudflare R2 (carte #42, bug B07)."""
import boto3
from botocore.config import Config
from django.conf import settings as django_settings
from config.exceptions import ApiError

MB = 1024 * 1024

# Types acceptés → (extension du fichier sur R2, genre de média)
ALLOWED_TYPES = {
    'image/jpeg': ('jpg', 'photo'),
    'image/png': ('png', 'photo'),
    'image/heic': ('heic', 'photo'),
    'video/mp4': ('mp4', 'video'),
    'video/quicktime': ('mov', 'video'),
}

MAX_SIZE = {'photo': 10 * MB, 'video': 100 * MB}

TOO_LARGE_MESSAGES = {
    'photo': 'La photo ne doit pas dépasser 10 Mo.',
    'video': 'La vidéo ne doit pas dépasser 100 Mo.',
}


def check_content_type(content_type):
    """Renvoie (extension, genre) si le type est accepté, sinon lève UNSUPPORTED_TYPE."""
    if content_type not in ALLOWED_TYPES:
        raise ApiError(
            'UNSUPPORTED_TYPE',
            'Seules les photos (JPEG, PNG, HEIC) et vidéos (MP4, MOV) sont acceptées.',
        )
    return ALLOWED_TYPES[content_type]


def check_file_size(raw_size, kind):
    """Renvoie la taille en octets, ou None si elle est absente et que l'interrupteur est éteint."""
    if raw_size is None:
        if django_settings.MEDIA_REQUIRE_FILE_SIZE:
            raise ApiError('VALIDATION_ERROR', 'La taille du fichier est requise.')
        return None
    # bool est un sous-type de int en Python : True vaudrait 1, on l'écarte
    if isinstance(raw_size, bool) or not isinstance(raw_size, int) or raw_size <= 0:
        raise ApiError('VALIDATION_ERROR', 'La taille du fichier est invalide.')
    if raw_size > MAX_SIZE[kind]:
        raise ApiError('FILE_TOO_LARGE', TOO_LARGE_MESSAGES[kind])
    return raw_size


def r2_client():
    """Client S3 pointé sur Cloudflare R2."""
    return boto3.client(
        's3',
        endpoint_url=f'https://{django_settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com',
        aws_access_key_id=django_settings.R2_ACCESS_KEY_ID,
        aws_secret_access_key=django_settings.R2_SECRET_ACCESS_KEY,
        config=Config(signature_version='s3v4'),
        region_name='auto',
    )