# Fixtures

22 event samples (44% of the 50 events, the ones every payroll integration
needs first): S-1000, S-1005, S-1010, S-1020, S-1070, S-1200, S-1210, S-1260,
S-1270, S-1280, S-1299, S-2190, S-2200, S-2205, S-2206, S-2210, S-2220, S-2230,
S-2299, S-2300, S-2400, S-3000.

## Provenance

Derived from the sample package published by **Unimake** for the eSocial
(`https://www.unimake.com.br/uninfe/modelos.php?p=eSocial`, folder
`S_01_03_00`). The element structure, element order and attributes are theirs.
They are *not* byte-identical: the vendor samples were generated against an
earlier layout, so two kinds of values were normalised by `fix_samples.py`:

1. the vendor generator leaked type names into the values
   (`<cpfTrab>cpfTrab1</cpfTrab>`, `<cep>cep1</cep>`, `<codMunic>1</codMunic>`);
   those leaves are replaced with values that satisfy the current facets;
2. a handful of context-dependent fields are pinned literally in
   `LITERAL_FIXES` (e.g. `nrInsc` is a CPF in `ideProdutor` but a CNPJ in
   `ideEmpregador`, and `nrRecibo` must be `1.d.ddddddddddddddddddd`).

`fix_samples.py` is idempotent: `python samples/fix_samples.py --check` must
report `0 fixture(s) would change`. Do not hand-edit a fixture; add the rule
there so the adaptation stays reproducible.

## What is tested

For every fixture:

- `parse()` → dataclass (event detected from the root namespace)
- `render()` → C14N-identical to the source (indentation-insensitive)
- `validate()` → no error other than the mandatory `xmldsig:Signature`, which
  an unsigned document cannot have (see `tests/test_signature.py` for a
  document that does validate fully).

## Not included

The `consulta` / `lote` / `download` envelopes (the seven non-event files in the
same Unimake folder) belong to a different binding package: their schemas ship
in the eSocial "Pacote de Comunicação", not in the event XSD zip.
