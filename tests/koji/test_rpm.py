import sys
from tempfile import NamedTemporaryFile

from mock import Mock, patch
import pytest

from pushsource._impl.backend.rpm import get_rpm_header, get_signing_key


def test_get_rpm_header_retries_without_rpm6_signature_verification():
    """RPM 6's OpenPGP-v6 verification must be disabled with old rpmdyn."""
    rpmlib = Mock()
    rpmlib.get_rpm_header.side_effect = AssertionError()

    header = object()
    transaction_set = Mock()
    transaction_set.hdrFromFdno.return_value = header
    rpm = Mock(
        _RPMVSF_NOSIGNATURES=0xC0C00,
        _RPMVSF_NODIGESTS=0x30300,
        TransactionSet=Mock(return_value=transaction_set),
    )

    with NamedTemporaryFile() as rpm_file:
        with patch.dict(sys.modules, {"rpm": rpm}):
            assert get_rpm_header(rpmlib, rpm_file.name) is header

    assert transaction_set.setVSFlags.call_args.args == (0xFFF00,)


def test_get_rpm_header_uses_kobo_reader_when_it_succeeds():
    rpmlib = Mock()
    header = object()
    rpmlib.get_rpm_header.return_value = header

    assert get_rpm_header(rpmlib, "test.rpm") is header


@patch("pushsource._impl.backend.rpm.koji.get_sigpacket_key_id")
def test_get_signing_key_reads_rpm6_openpgp_signatures(mock_get_key_id):
    rpmlib = Mock()
    rpmlib.get_keys_from_header.return_value = None
    mock_get_key_id.return_value = "fcd355b305707a62"

    key_id = get_signing_key(rpmlib, {278: ["c2lnbmF0dXJl"]})

    assert key_id == "FCD355B305707A62"
    mock_get_key_id.assert_called_once_with(b"signature")


def test_get_signing_key_preserves_legacy_behavior():
    rpmlib = Mock()
    rpmlib.get_keys_from_header.return_value = "FD431D51"
    header = object()

    assert get_signing_key(rpmlib, header) == "FD431D51"


def test_get_signing_key_returns_none_for_unsigned_rpm():
    rpmlib = Mock()
    rpmlib.get_keys_from_header.return_value = None

    assert get_signing_key(rpmlib, {278: []}) is None


@patch("pushsource._impl.backend.rpm.koji.get_sigpacket_key_id")
def test_get_signing_key_rejects_multiple_rpm6_keys(mock_get_key_id):
    rpmlib = Mock()
    rpmlib.get_keys_from_header.return_value = None
    mock_get_key_id.side_effect = ["fcd355b305707a62", "199e2f91fd431d51"]

    with pytest.raises(ValueError, match="More than one key found"):
        get_signing_key(rpmlib, {278: ["c2lnbmF0dXJlMQ==", "c2lnbmF0dXJlMg=="]})
