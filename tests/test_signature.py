"""Signing is out of scope for the bindings, but the schema requires it.

eSocial makes ``xmldsig:Signature`` a mandatory child of the event root, so a
document can only be *fully* schema-valid after signing.  These tests prove
that the validation pipeline accepts a structurally complete signature (i.e.
the only reason the unsigned fixtures fail is the missing signature), and that
the signature travels through the bindings untouched.
"""

from __future__ import annotations

from pathlib import Path

from lxml import etree

from esociallib import parse, render, validate

SAMPLES = Path(__file__).parents[1] / "samples" / "v_s_01_03_00"
DSIG = "http://www.w3.org/2000/09/xmldsig#"

# A structurally complete but cryptographically meaningless signature: enough
# to satisfy the XSD (base64 facets, required children and order).
DUMMY_SIGNATURE = f"""\
<Signature xmlns="{DSIG}">
  <SignedInfo>
    <CanonicalizationMethod Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315"/>
    <SignatureMethod Algorithm="http://www.w3.org/2000/09/xmldsig#rsa-sha1"/>
    <Reference URI="">
      <Transforms>
        <Transform Algorithm="http://www.w3.org/2000/09/xmldsig#enveloped-signature"/>
        <Transform Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315"/>
      </Transforms>
      <DigestMethod Algorithm="http://www.w3.org/2000/09/xmldsig#sha1"/>
      <DigestValue>AAAAAAAAAAAAAAAAAAAAAAAAAAA=</DigestValue>
    </Reference>
  </SignedInfo>
  <SignatureValue>AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA</SignatureValue>
  <KeyInfo>
    <X509Data>
      <X509Certificate>MIIB</X509Certificate>
    </X509Data>
  </KeyInfo>
</Signature>
"""


def _sign(path: Path) -> bytes:
    root = etree.fromstring(path.read_bytes())
    root.append(etree.fromstring(DUMMY_SIGNATURE))
    return etree.tostring(root)


def test_signed_event_is_fully_valid() -> None:
    signed = _sign(SAMPLES / "s2200_evtAdmissao.xml")
    assert validate(signed) == []


def test_signature_round_trips_through_the_bindings() -> None:
    signed = _sign(SAMPLES / "s2200_evtAdmissao.xml")
    document = parse(signed)
    assert document.signature is not None
    assert document.signature.signed_info.signature_method.algorithm.endswith("rsa-sha1")
    rendered = render(document)
    assert validate(rendered) == []


def test_missing_signature_is_the_only_error_on_unsigned_documents() -> None:
    unsigned = (SAMPLES / "s2200_evtAdmissao.xml").read_bytes()
    errors = validate(unsigned)
    assert len(errors) == 1
    assert "Signature" in errors[0]
