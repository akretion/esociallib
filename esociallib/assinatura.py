# Copyright 2026 Akretion - Raphaël Valyi <raphael.valyi@akretion.com.br>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""XML digital signature for eSocial events.

eSocial is stricter than the fiscal documents: the ``Signature`` element is
**mandatory inside every event** (the XSDs make it a required child of the event
root, ``minOccurs=1``), and the parameters are fixed by the "Manual de Orientação
do Desenvolvedor" v1.16, §6.7 — which switched from SHA-1 to SHA-256 in v1.2
(14/02/2017):

* ``SignedInfo/CanonicalizationMethod``: ``http://www.w3.org/TR/2001/REC-xml-c14n-20010315``
  (inclusive C14N, no comments);
* ``SignatureMethod``: ``http://www.w3.org/2001/04/xmldsig-more#rsa-sha256``;
* ``Reference URI=""`` (the whole document) with the ``enveloped-signature``
  transform followed by C14N;
* ``DigestMethod``: ``http://www.w3.org/2001/04/xmlenc#sha256``;
* ``KeyInfo``: end-entity certificate only (``EndCertOnly``).

Note that the vendored ``xmldsig-core-schema.xsd`` only declares ``Algorithm`` as
``anyURI``: an XSD validation therefore accepts any algorithm, which is why a
SHA-1 signature could look "valid" for years. The manual is the authority here,
not the schema.

Usage::

    from esociallib.assinatura import sign, verify
    signed = sign(render(event), certificate_pem, private_key_pem)
    verify(signed, certificate_pem)  # True

``certificate_pem``/``private_key_pem`` are the PEM blobs of the e-CNPJ (ICP
Brasil) or an A1 test certificate.
"""

from __future__ import annotations

import base64
import hashlib
from typing import Final

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.x509 import load_pem_x509_certificate
from lxml import etree

DSIG: Final = "http://www.w3.org/2000/09/xmldsig#"
C14N: Final = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
RSA_SHA256: Final = "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"
SHA256: Final = "http://www.w3.org/2001/04/xmlenc#sha256"
ENVELOPED: Final = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"


def _q(tag: str) -> str:
    return f"{{{DSIG}}}{tag}"


def canonicalize(element: etree._Element) -> bytes:
    """Inclusive C14N without comments, the flavour eSocial signs."""
    return etree.tostring(element, method="c14n", exclusive=False, with_comments=False)


def _load_key(private_key: bytes | str, password: bytes | str | None = None):
    if isinstance(private_key, str):
        private_key = private_key.encode()
    if isinstance(password, str):
        password = password.encode()
    return serialization.load_pem_private_key(private_key, password=password)


def _digest_of_reference(root: etree._Element) -> bytes:
    """SHA-256 of the document with the signature element removed.

    That is what the ``enveloped-signature`` transform means: the signature is
    taken out of the node-set before the following C14N transform runs.
    """
    clone = etree.fromstring(etree.tostring(root))
    for sig in clone.findall(_q("Signature")):
        clone.remove(sig)
    return hashlib.sha256(canonicalize(clone)).digest()


def _build_signature(digest_b64: str, cert_b64: str) -> etree._Element:
    signature = etree.Element(_q("Signature"), nsmap={"ds": DSIG})
    signed_info = etree.SubElement(signature, _q("SignedInfo"))

    c14n_method = etree.SubElement(signed_info, _q("CanonicalizationMethod"))
    c14n_method.set("Algorithm", C14N)
    signature_method = etree.SubElement(signed_info, _q("SignatureMethod"))
    signature_method.set("Algorithm", RSA_SHA256)

    reference = etree.SubElement(signed_info, _q("Reference"))
    reference.set("URI", "")
    transforms = etree.SubElement(reference, _q("Transforms"))
    for algorithm in (ENVELOPED, C14N):
        transform = etree.SubElement(transforms, _q("Transform"))
        transform.set("Algorithm", algorithm)
    digest_method = etree.SubElement(reference, _q("DigestMethod"))
    digest_method.set("Algorithm", SHA256)
    digest_value = etree.SubElement(reference, _q("DigestValue"))
    digest_value.text = digest_b64

    etree.SubElement(signature, _q("SignatureValue"))
    key_info = etree.SubElement(signature, _q("KeyInfo"))
    x509_data = etree.SubElement(key_info, _q("X509Data"))
    x509_certificate = etree.SubElement(x509_data, _q("X509Certificate"))
    x509_certificate.text = cert_b64
    return signature


def sign(
    xml: bytes | str,
    certificate: bytes | str,
    private_key: bytes | str | None = None,
    password: bytes | str | None = None,
) -> bytes:
    """Return the event serialized with its C14N/RSA-SHA256 ``Signature``.

    ``certificate`` is the PEM certificate; ``private_key`` defaults to
    ``certificate`` itself when the caller passes a single PEM file holding both
    (the usual ICP-Brasil ``.pem``).
    """
    if isinstance(xml, str):
        xml = xml.encode()
    if isinstance(certificate, str):
        certificate = certificate.encode()
    cert = load_pem_x509_certificate(certificate)
    key = _load_key(private_key if private_key is not None else certificate, password)

    root = etree.fromstring(xml)
    for existing in root.findall(_q("Signature")):
        root.remove(existing)

    digest_b64 = base64.b64encode(_digest_of_reference(root)).decode()
    cert_b64 = base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode()
    signature = _build_signature(digest_b64, cert_b64)
    # the signature is the last child of the event (after the payload)
    root.append(signature)

    signed_info = signature.find(_q("SignedInfo"))
    value = key.sign(canonicalize(signed_info), padding.PKCS1v15(), hashes.SHA256())
    signature.find(_q("SignatureValue")).text = base64.b64encode(value).decode()
    return etree.tostring(root, xml_declaration=False)


def verify(xml: bytes | str, certificate: bytes | str | None = None) -> bool:
    """Check the reference digest and the RSA-SHA256 signature.

    ``certificate`` may be omitted: the embedded ``X509Certificate`` is then
    used, which proves the signature is *internally consistent* but not that the
    signer is trusted — pass the expected certificate to check the signer.
    """
    if isinstance(xml, str):
        xml = xml.encode()
    root = etree.fromstring(xml)
    signature = root.find(_q("Signature"))
    if signature is None:
        return False

    reference = signature.find(f"{_q('SignedInfo')}/{_q('Reference')}")
    digest_b64 = reference.find(_q("DigestValue")).text
    if base64.b64encode(_digest_of_reference(root)).decode() != digest_b64:
        return False

    if certificate is None:
        cert_b64 = signature.findall(f"{_q('KeyInfo')}/{_q('X509Data')}/{_q('X509Certificate')}")[-1].text
        certificate = (
            b"-----BEGIN CERTIFICATE-----\n"
            + cert_b64.encode()
            + b"\n-----END CERTIFICATE-----\n"
        )
    elif isinstance(certificate, str):
        certificate = certificate.encode()
    cert = load_pem_x509_certificate(certificate)

    signed_info = signature.find(_q("SignedInfo"))
    value = base64.b64decode(signature.find(_q("SignatureValue")).text)
    try:
        cert.public_key().verify(
            value, canonicalize(signed_info), padding.PKCS1v15(), hashes.SHA256()
        )
    except Exception:  # noqa: BLE001 - any verification failure means "not valid"
        return False
    return True
