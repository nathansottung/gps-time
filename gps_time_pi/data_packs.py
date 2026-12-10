"""Offline installation of single-payload reference packs."""

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

KINDS = {"geoid", "terrain-horizon", "faa-airband"}
COMPONENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}")
DIGEST = re.compile(r"[a-f0-9]{64}")


def install(source, destination):
    """Verify source contents and atomically publish a new version directory.

    A pack contains manifest.json, LICENSE and payload. Consumers choose an
    installed version explicitly. The checksum validates payload integrity.
    """
    source, destination = Path(source), Path(destination)
    with (source / "manifest.json").open("rb") as stream:
        raw_manifest = stream.read(8193)
    if len(raw_manifest) > 8192:
        raise ValueError("manifest exceeds 8192 bytes")
    manifest = json.loads(raw_manifest)
    if not isinstance(manifest, dict) or set(manifest) != {"kind", "version", "license", "sha256"}:
        raise ValueError("invalid manifest fields")
    if any(not isinstance(value, str) for value in manifest.values()):
        raise ValueError("manifest values must be strings")
    if manifest["kind"] not in KINDS or not COMPONENT.fullmatch(manifest["version"]):
        raise ValueError("invalid pack kind or version")
    if not manifest["license"].strip() or not DIGEST.fullmatch(manifest["sha256"]):
        raise ValueError("license and SHA-256 are required")
    with (source / "LICENSE").open("rb") as stream:
        license_text = stream.read(65537)
    if not license_text.strip() or len(license_text) > 65536:
        raise ValueError("license text must contain between 1 and 65536 bytes")

    parent = destination / manifest["kind"]
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / manifest["version"]
    if target.exists():
        raise FileExistsError(target)
    stage = Path(tempfile.mkdtemp(prefix=".install-", dir=parent))
    try:
        digest = hashlib.sha256()
        with (source / "payload").open("rb") as input_file, (stage / "payload").open("wb") as output:
            while chunk := input_file.read(1024 * 1024):
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != manifest["sha256"]:
            raise ValueError("payload checksum mismatch")
        (stage / "manifest.json").write_bytes(raw_manifest)
        (stage / "LICENSE").write_bytes(license_text)
        os.rename(stage, target)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return target
