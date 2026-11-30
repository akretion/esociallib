# Source schema packages

Every binding package in this repository is generated from a package published
by the eSocial team (Receita Federal / MPS / MTE). This file records which
package each binding directory was generated from; `generate_bindings.py` reads
it to stamp a stable header into every generated module.

## esocial/bindings/v_s_01_03_00

- binding_dir: `esocial/bindings/v_s_01_03_00`
- version: `v_s_01_03_00`
- package: `Esquemas XSD eSocial - Leiautes v. S-1.3 (ate NT 08/2026)`
- nota_tecnica: `NT 08/2026`
- published_at: `2026-12-01`
- source_url: `https://www.gov.br/esocial/pt-br/documentacao-tecnica/manuais/2026-12-01_esquemas_xsd_v_s_01_03_00.zip`

Notes:

- 50 event XSDs + `tipos.xsd` + `xmldsig-core-schema.xsd`, exactly as published
  (CRLF line endings preserved).
- `tipos.xsd` is a *chameleon* schema: it has no `targetNamespace` and is
  `xs:include`d by every event schema, so its types belong to each event
  namespace separately. Bindings are therefore generated one event per xsdata
  run; see the module docstring of `generate_bindings.py`.
- Same XSD file set as the `NT 07/2026 rev.` package (production 26/10/2026):
  only `evtAdmissao.xsd`, `evtAltContratual.xsd` and `tipos.xsd` differ.
