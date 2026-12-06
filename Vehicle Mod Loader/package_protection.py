"""Encrypt whole Groundwork runtime packages and open them without extracting."""

from contextlib import contextmanager
from hashlib import file_digest, sha256
from io import BytesIO
import os
from pathlib import Path
import secrets
from struct import Struct
import sys


MAGIC = b"GWSEAL01"
HEADER = Struct("<8s32s12sQ")
TAG_BYTES = 16
MAX_PACKAGE = 164 * 1024**2
PACKAGE_SUFFIXES = frozenset({".gwsmod", ".gwsvehicle"})


def key_directory():
    override = os.environ.get("GROUNDWORK_PACKAGE_KEYS")
    if override:
        return Path(override)
    return Path(os.environ["LOCALAPPDATA"]) / "GroundworkLauncher" / "Package Keys"


def read_key(path):
    try:
        with Path(path).open("rb") as file:
            key = file.read(33)
    except FileNotFoundError as error:
        raise ValueError(f"Package key is missing: {Path(path).name}") from error
    if len(key) != 32:
        raise ValueError("The package key must contain exactly 32 bytes.")
    return key


def find_package_key(key_id):
    name = key_id.hex() + ".key"
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle is not None:
        bundled_key = Path(bundle) / "Release Package Keys" / name
        if bundled_key.is_file():
            return read_key(bundled_key)
    return read_key(key_directory() / name)


def generate_key(directory=None):
    key = secrets.token_bytes(32)
    folder = key_directory() if directory is None else Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (sha256(key).hexdigest() + ".key")
    with path.open("xb") as file:
        file.write(key)
    return path


def is_protected(path):
    with Path(path).open("rb") as file:
        return file.read(len(MAGIC)) == MAGIC


@contextmanager
def open_package(path, limit=MAX_PACKAGE):
    """Yield the original ZIP stream, authenticating a protected package first."""
    path = Path(path)
    with path.open("rb") as file:
        if file.read(len(MAGIC)) != MAGIC:
            file.seek(0)
            yield file
            return
        if path.suffix.casefold() not in PACKAGE_SUFFIXES:
            raise ValueError("Unsupported protected package type.")
        file.seek(0)
        header = file.read(HEADER.size)
        if len(header) != HEADER.size:
            raise ValueError("The protected package header is truncated.")
        _, key_id, nonce, size = HEADER.unpack(header)
        expected = size + TAG_BYTES
        if not 0 < size <= limit or os.fstat(file.fileno()).st_size != HEADER.size + expected:
            raise ValueError("The protected package has an invalid payload length.")
        key = find_package_key(key_id)
        if sha256(key).digest() != key_id:
            raise ValueError("The installed key does not match this package.")
        data = file.read(expected + 1)
        if len(data) != expected:
            raise ValueError("The protected package changed during reading.")
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        try:
            plaintext = AESGCM(key).decrypt(nonce, data, header + path.suffix.casefold().encode("ascii"))
        except InvalidTag as error:
            raise ValueError("The protected package failed authentication.") from error
    with BytesIO(plaintext) as decoded:
        yield decoded


def package_digest(path):
    with open_package(path) as file:
        return file_digest(file, "sha256").hexdigest()


def seal_package(source, destination, key_path):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    source, destination = Path(source), Path(destination)
    suffix = source.suffix.casefold()
    if suffix not in PACKAGE_SUFFIXES or suffix != destination.suffix.casefold():
        raise ValueError("Keep the original .gwsmod or .gwsvehicle extension.")
    if is_protected(source):
        raise ValueError("Select the original package to encrypt.")
    with source.open("rb") as file:
        data = file.read(MAX_PACKAGE + 1)
    if not 0 < len(data) <= MAX_PACKAGE:
        raise ValueError("The package exceeds the encryption size limit.")
    key = read_key(key_path)
    nonce = secrets.token_bytes(12)
    header = HEADER.pack(MAGIC, sha256(key).digest(), nonce, len(data))
    ciphertext = AESGCM(key).encrypt(nonce, data, header + suffix.encode("ascii"))
    with destination.open("xb") as file:
        file.write(header)
        file.write(ciphertext)
