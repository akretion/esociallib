# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Signing must produce a document the eSocial XSD accepts AND that verifies.

The XSD makes ``Signature`` a required child of the event, so until now every
fixture was "valid except for the missing signature". Signing is therefore
provable by construction: signed sample == zero validation errors.
"""

from __future__ import annotations

import datetime
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree

from esociallib.api import parse, render
from esociallib.assinatura import canonicalize, sign, verify
from esociallib.validation import validate

SAMPLES = Path(__file__).parent.parent / "samples" / "v_s_01_03_00"


@pytest.fixture(scope="module")
def pkcs12(tmp_path_factory):
    """A throw-away self-signed certificate (ICP-Brasil A1 shape)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "BR"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Akretion Test"),
            x509.NameAttribute(NameOID.COMMON_NAME, "esocial test"),
        ]
    )
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return cert_pem, key_pem


def _sample(name: str) -> bytes:
    return (SAMPLES / name).read_bytes()


def test_sign_is_valid_against_the_xsd(pkcs12):
    """The whole point: an unsigned document is invalid, a signed one is not."""
    cert_pem, key_pem = pkcs12
    xml = _sample("s2200_evtAdmissao.xml")
    errors = validate(xml)
    assert errors and "Signature" in " ".join(errors)  # mandatory, missing

    signed = sign(xml, cert_pem, key_pem)
    assert validate(signed) == []


def test_signature_verifies_and_detects_tampering(pkcs12):
    cert_pem, key_pem = pkcs12
    signed = sign(_sample("s2200_evtAdmissao.xml"), cert_pem, key_pem)

    assert verify(signed, cert_pem)
    assert verify(signed)  # embedded certificate is self-consistent

    tampered = signed.replace(b"<nmTrab>", b"<nmTrab>x")
    assert not verify(tampered)


def test_signature_shape_follows_the_manual(pkcs12):
    """C14N + rsa-sha256 + enveloped reference: MOD v1.16 §6.7."""
    cert_pem, key_pem = pkcs12
    signed = sign(_sample("s2200_evtAdmissao.xml"), cert_pem, key_pem)
    root = etree.fromstring(signed)
    ns = {"ds": "http://www.w3.org/2000/09/xmldsig#"}

    signature = root.find("ds:Signature", ns)
    assert signature is not None
    # the signature is the last child of the event, after the payload
    assert root[-1] is signature

    info = signature.find("ds:SignedInfo", ns)
    assert (
        info.find("ds:CanonicalizationMethod", ns).get("Algorithm")
        == "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
    )
    # SHA-256, not SHA-1: the manual switched in v1.2 (14/02/2017) and the XSD
    # cannot catch a regression because Algorithm is a plain anyURI.
    assert (
        info.find("ds:SignatureMethod", ns).get("Algorithm")
        == "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"
    )
    transforms = [
        t.get("Algorithm")
        for t in info.findall("ds:Reference/ds:Transforms/ds:Transform", ns)
    ]
    assert transforms == [
        "http://www.w3.org/2000/09/xmldsig#enveloped-signature",
        "http://www.w3.org/TR/2001/REC-xml-c14n-20010315",
    ]
    assert info.find("ds:Reference/ds:DigestMethod", ns).get("Algorithm") == (
        "http://www.w3.org/2001/04/xmlenc#sha256"
    )
    assert signature.find("ds:KeyInfo/ds:X509Data/ds:X509Certificate", ns) is not None


def test_sign_is_idempotent(pkcs12):
    """Signing twice replaces the signature instead of nesting a second one."""
    cert_pem, key_pem = pkcs12
    once = sign(_sample("s3000_evtExclusao.xml"), cert_pem, key_pem)
    twice = sign(once, cert_pem, key_pem)
    ns = {"ds": "http://www.w3.org/2000/09/xmldsig#"}
    assert len(etree.fromstring(twice).findall("ds:Signature", ns)) == 1
    assert verify(twice, cert_pem)


@pytest.mark.parametrize(
    "sample",
    [
        "s1000_evtInfoEmpregador.xml",
        "s1210_evtPgtos.xml",
        "s1299_evtFechaEvPer.xml",
        "s2299_evtDeslig.xml",
    ],
)
def test_sign_common_events_then_round_trip(sample, pkcs12):
    """Signing must not change the payload: signed document still parses."""
    cert_pem, key_pem = pkcs12
    signed = sign(_sample(sample), cert_pem, key_pem)
    assert validate(signed) == [], sample
    event = parse(signed)
    assert render(event)
    # the payload is unchanged by the signature: same C14N without it
    unsigned_root = etree.fromstring(signed)
    for sig in unsigned_root.findall("{http://www.w3.org/2000/09/xmldsig#}Signature"):
        unsigned_root.remove(sig)
    assert canonicalize(unsigned_root) == canonicalize(etree.fromstring(_sample(sample)))


def test_digest_is_sha256_not_sha1(pkcs12):
    """A regression to SHA-1 would still pass the XSD, so pin the digest itself."""
    import base64
    import hashlib

    from esociallib.assinatura import canonicalize

    cert_pem, key_pem = pkcs12
    signed = sign(_sample("s3000_evtExclusao.xml"), cert_pem, key_pem)
    root = etree.fromstring(signed)
    ns = {"ds": "http://www.w3.org/2000/09/xmldsig#"}
    claimed = root.find("ds:Signature/ds:SignedInfo/ds:Reference/ds:DigestValue", ns).text

    clone = etree.fromstring(signed)
    for sig in clone.findall("{http://www.w3.org/2000/09/xmldsig#}Signature"):
        clone.remove(sig)
    body = canonicalize(clone)
    assert claimed == base64.b64encode(hashlib.sha256(body).digest()).decode()
    assert claimed != base64.b64encode(hashlib.sha1(body).digest()).decode()
