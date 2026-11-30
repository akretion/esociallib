"""Runtime patch: make every generated field optional with a ``None`` default.

xsdata >= 25 marks schema-mandatory elements as *required* dataclass fields
(``name: T = field(...)`` with no default).  That is schema-faithful but
unusable for eSocial:

* every event XSD requires ``xmldsig:Signature``, yet an event is always
  *built* and *parsed* before it is signed (all gov.br / vendor samples are
  unsigned), so ``XmlParser`` raises
  ``TypeError: __init__() missing 1 required keyword-only argument`` as soon
  as a document omits a mandatory element;
* Odoo abstract models are "all fields optional" by nature.

The patch restores the xsdata 24 semantics (every field optional, default
``None``) while keeping the ``required``/``min_occurs`` metadata untouched, so
nothing is silently lost from the schema.  It is applied in-process, before
the ``ResourceTransformer`` runs; a subprocess generation would miss it.

Keep this patch until Python 3.9 / Odoo 16 support is dropped and xsdata's
strict mode becomes acceptable.  Generated files must never be hand-edited.
"""

from __future__ import annotations

from typing import Any


def _patch_field_default_value() -> None:
    from xsdata.formats.dataclass.filters import Filters

    if getattr(Filters, "_esocial_optional_defaults", False):
        return

    original = Filters.field_default_value

    def field_default_value(
        self: Any, attr: Any, ns_map: dict | None = None
    ) -> Any:
        """Return a default for every non-collection field."""
        if attr.is_list or (attr.is_tokens and not attr.default):
            return "tuple" if self.format.frozen else "list"
        if attr.is_dict:
            return "dict"
        if attr.default is None:
            # Originally: ``None if attr.is_optional else False``.
            return None
        return original(self, attr, ns_map)

    Filters.field_default_value = field_default_value
    Filters._esocial_optional_defaults = True


def _patch_field_type() -> None:
    from xsdata.codegen.models import Tag
    from xsdata.formats.dataclass.filters import Filters

    if getattr(Filters, "_esocial_optional_types", False):
        return

    original = Filters.field_type

    def field_type(self: Any, obj: Any, attr: Any) -> str:
        """Allow ``None`` for single (non-collection) fields."""
        result = original(self, obj, attr)
        if (
            not attr.is_list
            and not attr.is_tokens
            and not attr.is_dict
            and not attr.is_prohibited
            and attr.tag != Tag.CHOICE
            and "None |" not in result
        ):
            return f"None | {result}"
        return result

    Filters.field_type = field_type
    Filters._esocial_optional_types = True


def apply_patch() -> None:
    """Apply both halves of the optional-defaults patch."""
    _patch_field_default_value()
    _patch_field_type()
