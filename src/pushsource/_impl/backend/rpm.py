"""Compatibility helpers for reading RPM headers."""

import base64
from importlib import import_module

import koji

# RPM 6 added verification bits which are not present in rpmdyn 2025.8.
# Passing unknown bits to an older librpm is harmless, while omitting them
# causes rpmReadPackageFile() to verify OpenPGP v6 signatures and return
# RPMRC_NOKEY instead of a header.
_RPMVSF_NOOPENPGP = 1 << 12
_RPMVSF_NOSHA3_256HEADER = 1 << 13
_RPMVSF_NOSHA512PAYLOAD = 1 << 14
_RPMVSF_NOSHA3_256PAYLOAD = 1 << 15
_RPMVSF_NOSHA256PAYLOAD = 1 << 16
_RPM6_NOVERIFY_FLAGS = (
    _RPMVSF_NOOPENPGP
    | _RPMVSF_NOSHA3_256HEADER
    | _RPMVSF_NOSHA512PAYLOAD
    | _RPMVSF_NOSHA3_256PAYLOAD
    | _RPMVSF_NOSHA256PAYLOAD
)
_RPMTAG_OPENPGP = 278


def get_rpm_header(rpmlib, path):
    """Read an RPM header, falling back to a non-verifying RPM 6 reader.

    Kobo's helper creates a transaction set with its default verification
    flags.  rpmdyn 2025.8 does not know RPM 6's OpenPGP-v6 verification flag,
    and raises AssertionError when an untrusted v6 signature is encountered.
    We only need header metadata to obtain the signing key, not verification.
    """
    try:
        return rpmlib.get_rpm_header(path)
    except AssertionError:
        rpm = import_module("rpm")

        ts = rpm.TransactionSet()
        flags = (
            getattr(rpm, "_RPMVSF_NOSIGNATURES", 0)
            | getattr(rpm, "_RPMVSF_NODIGESTS", 0)
            | _RPM6_NOVERIFY_FLAGS
        )
        ts.setVSFlags(flags)
        with open(path, "rb") as rpm_file:
            return ts.hdrFromFdno(rpm_file.fileno())


def get_signing_key(rpmlib, header):
    """Extract a signing key from legacy or RPM 6 OpenPGP signatures."""
    key_id = rpmlib.get_keys_from_header(header)
    if key_id:
        return key_id

    signatures = header[_RPMTAG_OPENPGP] or []
    key_ids = {
        koji.get_sigpacket_key_id(base64.b64decode(signature)).upper()
        for signature in signatures
    }
    if len(key_ids) > 1:
        raise ValueError("More than one key found: %s" % key_ids)
    return key_ids.pop() if key_ids else None
