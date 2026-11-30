#!/usr/bin/env python3
"""Static verification of the generated Odoo spec module.

Odoo cannot always be started where the models are generated (a Termux device
with a broken stdlib extension, a CI image without PostgreSQL, ...). This
checker imports every generated module against a *stub* ``odoo`` package and
validates the invariants that a bad generation breaks, so a broken output is
caught without a database:

* every model ``_name`` is unique and lower case;
* every generated model inherits ``spec.mixin.<schema>``, which the module's
  ``spec_mixin.py`` must declare;
* every relational field points to a model that exists (generated, or in the
  small whitelist of Odoo models the generator may reference);
* every field name carries the event field prefix (``esocial2200_``), which is
  what keeps 50 events from colliding on one concrete model.

Usage:
    python generate_odoo.py --module ... --verify
"""

from __future__ import annotations

import re
import sys
import types
from pathlib import Path

# Odoo models the generated code may reference without generating them.
ALLOWED_COMODELS = {
    "res.currency",
}

RELATION_CALL = re.compile(r'comodel_name="([^"]+)"')
RELATION_POSITIONAL = re.compile(r'Many2[oO]ne\(\s*"([^"]+)"')


RELATIONAL = {"Many2one", "One2many", "Many2many"}


class _Field:
    """Minimal stand-in for an Odoo field, keeping only what we check."""

    _type_name = "Field"

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        positional = args[0] if args and isinstance(args[0], str) else None
        if self._type_name in RELATIONAL:
            self.comodel_name = kwargs.get("comodel_name") or positional
        else:
            # Selection takes its choices as the first positional argument, and
            # a plain Char has no comodel at all.
            self.comodel_name = kwargs.get("comodel_name")


class _Model:
    """Stand-in base class recording the declared fields."""

    _name = None
    _inherit = None
    _fields_declared: dict = {}

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        declared = {}
        for key, value in list(vars(cls).items()):
            if isinstance(value, _Field):
                declared[key] = value
        cls._fields_declared = declared


def _install_stub(schema: str) -> None:
    """Install a fake ``odoo`` package with fields/models."""
    odoo = types.ModuleType("odoo")
    fields = types.ModuleType("odoo.fields")
    models = types.ModuleType("odoo.models")

    class AbstractModel(_Model):
        pass

    models.AbstractModel = AbstractModel
    models.Model = _Model

    def _fields_getattr(name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        # One subclass per Odoo field type, so Many2one is distinguishable
        # from Selection/Char when reading comodel_name.
        return type(name, (_Field,), {"_type_name": name})

    fields.__getattr__ = _fields_getattr
    odoo.fields = fields
    odoo.models = models
    sys.modules["odoo"] = odoo
    sys.modules["odoo.fields"] = fields
    sys.modules["odoo.models"] = models


def verify(module_dir: Path, schema: str = "esocial") -> list[str]:
    """Return the list of problems found in the generated module."""
    sys.path.insert(0, str(module_dir))
    _install_stub(schema)
    version_dir = module_dir / "models" / "v_s_01_03_00"
    problems: list[str] = []

    mixin_path = module_dir / "models" / "spec_mixin.py"
    mixin_text = mixin_path.read_text(encoding="utf-8") if mixin_path.exists() else ""
    if f'_name = "spec.mixin.{schema}"' not in mixin_text:
        problems.append(f"{mixin_path}: does not declare spec.mixin.{schema}")

    names: dict[str, str] = {}
    comodels: list[tuple[str, str, str]] = []
    import importlib

    importlib.invalidate_caches()
    for module_name in list(sys.modules):
        if module_name.startswith("models."):
            del sys.modules[module_name]
    for path in sorted(version_dir.glob("*.py")):
        if path.name == "__init__.py":
            continue
        module_name = f"models.v_s_01_03_00.{path.stem}"
        try:
            module = __import__(module_name, fromlist=["*"])
        except Exception as exc:  # noqa: BLE001 - report, don't crash
            problems.append(f"{path.name}: import failed: {exc}")
            continue
        for obj in vars(module).values():
            if not isinstance(obj, type) or obj.__module__ != module_name:
                continue
            name = getattr(obj, "_name", None)
            if not name:
                continue
            if name in names:
                problems.append(f"{path.name}: duplicate model {name}")
            names[name] = path.name
            if name != name.lower():
                problems.append(f"{path.name}: model {name} is not lower case")
            if getattr(obj, "_inherit", None) != f"spec.mixin.{schema}":
                problems.append(
                    f"{path.name}: {name} does not inherit spec.mixin.{schema}"
                )
            for field_name, field in obj._fields_declared.items():
                if not re.match(rf"^{schema}\d{{4}}_", field_name):
                    problems.append(f"{name}.{field_name}: bad field prefix")
                if field.comodel_name:
                    comodel = field.comodel_name
                    if isinstance(comodel, (list, tuple)):
                        comodel = comodel[0] if comodel else None
                    if not isinstance(comodel, str):
                        problems.append(
                            f"{name}.{field_name}: weird comodel {comodel!r}"
                        )
                    else:
                        comodels.append((name, field_name, comodel))

    for model, field_name, comodel in comodels:
        if comodel not in names and comodel not in ALLOWED_COMODELS:
            problems.append(f"{model}.{field_name}: unknown comodel {comodel}")
    return problems
