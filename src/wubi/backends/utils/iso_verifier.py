"""
ISO verifier for Ubuntu images.
"""

import os
import hashlib
import logging
from pathlib import Path
import httpx
import pgpy

log = logging.getLogger("iso_verifier")


# --------------------------------------------------
# Networking
# --------------------------------------------------

def fetch_text(url, proxy=None):
    with httpx.Client(proxy=proxy, follow_redirects=True, timeout=30) as client:
        r = client.get(url)
        r.raise_for_status()
        return r.text


def fetch_binary(url, proxy=None):
    with httpx.Client(proxy=proxy, follow_redirects=True, timeout=30) as client:
        r = client.get(url)
        r.raise_for_status()
        return r.content


# --------------------------------------------------
# Hashing
# --------------------------------------------------

def sha256_file(path, associated_task=None):

    h = hashlib.sha256()
    size = os.path.getsize(path)
    done = 0

    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break

            h.update(chunk)
            done += len(chunk)

            if associated_task:
                if associated_task.set_progress(done // (1024 * 1024)):
                    return None

    return h.hexdigest()


# --------------------------------------------------
# OpenPGP helpers
# --------------------------------------------------

def verify_gpg(sig_file, data_file, trusted_keys_file):
    if not trusted_keys_file:
        log.error("Trusted OpenPGP keys are not configured")
        return False

    try:
        signature = pgpy.PGPSignature.from_blob(Path(sig_file).read_bytes())
        key, other_keys = pgpy.PGPKey.from_blob(Path(trusted_keys_file).read_bytes())
        trusted_keys = {
            str(candidate.fingerprint): candidate
            for candidate in (key, *other_keys.values())
        }
        signer = str(signature.signer).upper()
        message = Path(data_file).read_bytes()
        matching_keys = []

        for candidate in trusted_keys.values():
            key_ids = {str(candidate.fingerprint.keyid).upper()}
            key_ids.update(
                str(subkey.fingerprint.keyid).upper()
                for subkey in candidate.subkeys.values()
            )
            if signer in key_ids:
                matching_keys.append(candidate)

        if not matching_keys:
            log.warning("OpenPGP signature signer %s is not in the trusted keyring", signer)
            return False

        for candidate in matching_keys:
            if bool(candidate.verify(message, signature)):
                log.info("OpenPGP signature OK")
                return True

        log.warning("OpenPGP signature verification failed for trusted signer %s", signer)
        return False
    except Exception as e:
        log.warning("OpenPGP verification error: %s", e)
        return False


# --------------------------------------------------
# SHA256SUMS parsing
# --------------------------------------------------

def parse_sha256sums(text, iso_name):

    for line in text.splitlines():

        line = line.strip()

        if not line:
            continue

        parts = line.split()

        if len(parts) < 2:
            continue

        hash_val = parts[0]
        name = parts[-1].replace("*", "")

        if os.path.basename(name) == iso_name:
            return hash_val.lower()

    return None


# --------------------------------------------------
# Main verification
# --------------------------------------------------

def verify_iso(base_url, iso_path, install_dir,
               proxy=None,
               skip_gpg=False,
               associated_task=None,
               trusted_keys_file=None):

    iso_name = os.path.basename(iso_path)

    log.info("Verifying ISO %s", iso_name)

    sha_url = base_url.rstrip("/") + "/SHA256SUMS"
    gpg_url = base_url.rstrip("/") + "/SHA256SUMS.gpg"

    sha_file = str(Path(install_dir) / "SHA256SUMS")
    sig_file = str(Path(install_dir) / "SHA256SUMS.gpg")

    # -----------------------------
    # Download SHA256SUMS
    # -----------------------------

    try:

        text = fetch_text(sha_url, proxy)

        with open(sha_file, "w", encoding="utf-8") as f:
            f.write(text)

        log.info("Downloaded SHA256SUMS")

    except Exception as e:

        log.error("Failed to download SHA256SUMS: %s", e)
        return False

    # -----------------------------
    # Download signature
    # -----------------------------

    if not skip_gpg:

        try:

            sig = fetch_binary(gpg_url, proxy)

            with open(sig_file, "wb") as f:
                f.write(sig)

            if verify_gpg(sig_file, sha_file, trusted_keys_file) is not True:
                log.error("OpenPGP signature verification failed for SHA256SUMS")
                return False

        except Exception as e:
            log.error("OpenPGP verification failed: %s", e)
            return False

    # -----------------------------
    # Find expected hash
    # -----------------------------

    expected_hash = parse_sha256sums(text, iso_name)

    if not expected_hash:

        log.error("ISO %s not found in SHA256SUMS", iso_name)
        return False

    log.info("Expected SHA256: %s", expected_hash)

    # -----------------------------
    # Compute actual hash
    # -----------------------------

    if associated_task:

        associated_task.description = f"Verifying {iso_name}"
        associated_task.unit = "MB"
        associated_task.size = os.path.getsize(
            iso_path) // (1024 * 1024)

    actual_hash = sha256_file(iso_path, associated_task)

    if actual_hash is None:
        return False

    log.info("Actual SHA256: %s", actual_hash)

    # -----------------------------
    # Compare
    # -----------------------------

    if actual_hash != expected_hash:

        log.error(
            "SHA256 mismatch\nExpected: %s\nActual:   %s",
            expected_hash,
            actual_hash,
        )

        return False

    log.info("ISO verified successfully")

    return True