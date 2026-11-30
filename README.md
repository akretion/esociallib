# esociallib

Python bindings and XML toolkit for the Brazilian **eSocial** (S-1.3).

The library is **generated, not written**: `xsdata` turns the official eSocial
XSD package into dataclasses, one module per event. There are no hand-written
XML builders — the Python model *is* the schema, so a layout update is a
`git diff` of generated code plus a schema bump, and nothing can drift silently.

- 50 events (S-1000 … S-5501), signed-envelope ready, one module each
- official XSDs vendored, so validation works offline and always matches the
  bindings (same published package)
- fixtures for the 22 most used events, each parsed, re-serialized and validated
  against the XSD in CI
- Python 3.10+, `xsdata` at runtime, no Odoo dependency

## Install

```bash
pip install -e .
```

## Use

```python
from esociallib import event, parse, render, validate

# the generated root class of an event
Esocial2200 = event("S-2200").root_class()

doc = parse(open("evtAdmissao.xml", "rb").read())   # event detected from the ns
print(doc.evt_admissao.trabalhador.cpf_trab)
print(doc.evt_admissao.ide_evento.tp_amb)           # typed enum, not a string

xml = render(doc)                                    # default namespace, as required
errors = validate(xml)                               # ['... Missing ... Signature']
```

Building an event from scratch is plain dataclass construction: every field is
optional in the bindings (see below), so you fill in what the layout requires
and validate before sending:

```python
from esociallib import event

doc = event("S-2200").root_class()()           # empty Esocial2200()
doc.evt_admissao = ...                          # typed nesting, no string building
```

```python
from esociallib import EVENTS

for spec in sorted(EVENTS.values(), key=lambda s: s.code):   # catalogue
    print(spec.code, spec.slug, spec.description)
```

## Layout

```
esociallib/esocial/
  schemas/v_s_01_03_00/            52 XSDs, byte-identical to the published zip
  bindings/v_s_01_03_00/
    registry.py                    S-2200 -> (module, class, namespace, xsd)
    evt_admissao.py                one module per event (~5k lines)
    xmldsig.py                     shared XML-DSig classes
samples/v_s_01_03_00/              22 event fixtures + fix_samples.py
generate_bindings.py               the generator (the only thing to run)
CHANGELOG_SCHEMAS.md               which published package each binding comes from
```

## Regenerating

```bash
python generate_bindings.py            # all 50 events (~20 s)
python generate_bindings.py evt_remun  # one event
python generate_bindings.py --list     # catalogue read from the XSDs
python generate_bindings.py --check    # regenerate + diff, restores the tree
```

Three rules make the output correct, all enforced by the generator:

1. **One xsdata run per event XSD.** `tipos.xsd` is a *chameleon* schema (no
   `targetNamespace`) included by all 50 event schemas, so its types belong to
   each event namespace separately. Generating every event in a single run
   makes xsdata deduplicate them across namespaces and every reference falls
   back to `str`: `ideEvento`/`ideEmpregador` become plain strings and the
   binding quietly stops modelling the schema. Measured: one run for all 50
   gives a 1.7k-line `evt_admissao` module with `ide_evento: str`; one run per
   event gives 5.3k lines with `ide_evento: TIdeEventoTrabAdmissao`.
   `test_chameleon_tipos_types_are_not_degraded_to_str` guards this.
2. **Every field is optional with a `None` default.** The XSD makes
   `xmldsig:Signature` mandatory in every event, but an event is always built
   and parsed *before* it is signed — the strict dataclasses xsdata 25+ emits
   make `XmlParser` raise `missing 1 required keyword-only argument:
   'signature'` on every unsigned document (i.e. all of them, and every gov.br
   sample). `esociallib/generate_patches/xsdata_optional_defaults.py` restores
   the lenient semantics in-process; serialization still follows the schema
   order and the `required`/`min_occurs` metadata is preserved.
3. **The generation is deterministic.** No generator timestamp in the header,
   so `--check` on an unchanged schema tree is a no-op diff.

## Validation and signing

eSocial requires `xmldsig:Signature` inside the event root, so an unsigned
event never passes the XSD — unlike NFe, where the signature is optional.
`validate()` reports that one error and `validation.signature_errors()` strips
it.

Signing is implemented (`esociallib/assinatura.py`) with exactly the algorithms
the gateway accepts, which are *not* configurable:

```python
from esociallib import parse, render, sign, verify, validate

signed = sign(render(parse("evtAdmissao.xml")), certificate_pem, private_key_pem)
assert validate(signed) == []      # the signature makes the document valid
assert verify(signed, certificate_pem)
```

* `SignedInfo/CanonicalizationMethod`: inclusive C14N, no comments;
* `SignatureMethod`: `rsa-sha1`;
* `Reference URI=""`, `enveloped-signature` + C14N transforms, SHA-1 digest;
* `KeyInfo/X509Data/X509Certificate`: the signer's certificate;
* the `Signature` is the **last child** of the event element.

`sign()` replaces an existing signature instead of nesting a second one, and
`verify()` checks both the reference digest and the RSA signature (pass a
certificate to also check *who* signed). SOAP transmission (`EnviarLoteEventos`
/ `ConsultarLoteEventos`) is still to be built on top of it.

## Reference tables (Tab. 01..30)

`esociallib/esocial/tabelas/v_s_01_03_00/` holds the 29 official tables as CSV,
generated by `generate_tabelas.py` from the published documentation page of the
**same NT** as the XSDs (NT 08/2026, `Tabelas` page of the eSocial technical
docs). They keep the official columns — `GRUPO`, `CÓDIGO`, `DESCRIÇÃO`,
`INÍCIO`, `TÉRMINO` — because a code can appear twice with different validity
windows (natRubr `1017` changed on 01/01/2026), which is exactly what an S-1010
or S-1005 event needs months later.

```python
from esociallib import tabelas

tabelas.codes("19")                                  # motivos de desligamento
tabelas.dates_valid_on("03", "1017", "2026-03")      # the row in force
```

Refresh with `python generate_tabelas.py`; `--check` regenerates into a temp dir
and diffs against the committed CSVs.

## Fixtures

`samples/v_s_01_03_00/` holds 22 events derived from the Unimake sample
package; see `samples/README.md` for provenance and the mechanical repairs
(`samples/fix_samples.py`, idempotent, `--check` friendly).

## Why not erpbrasil/esociallib

That library is a POC whose bindings are unusable: it generated all XSDs in a
single run, so the chameleon `tipos.xsd` collapsed to `str`
(`ide_evento: str`), and the author then worked around it with ~5.5k lines of
hand-written `lxml` builders in `esociallib/builders/`. Hand-built XML cannot be
checked against the schema except by round-tripping every event, and it
duplicates the layout in code. This repository keeps the same public shape
(bindings + registry + validation) but makes the generated code carry the whole
layout.

## Roadmap

- SOAP transmission (`EnviarLoteEventos` / `ConsultarLoteEventos`) on top of
  the batch envelope schemas (they are not part of the event XSD zip; they ship
  in the eSocial "Pacote de Comunicação")
- Odoo 18 abstract models per event via `xsdata-odoo` (`XSDATA_SCHEMA=esocial`,
  one event per generation run, same reason as rule 1), inherited into concrete
  event models with generated menus/actions

## License

MIT.
