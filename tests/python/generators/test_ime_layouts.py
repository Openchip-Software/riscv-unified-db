# Copyright (c) Openchip and Software Technologies, S.L.
# SPDX-License-Identifier: BSD-3-Clause-Clear

"""The files generated from the ime overlay layouts match their recipes."""

from __future__ import annotations

import importlib.util
from pathlib import Path, PurePosixPath

from riscv_udb.generators.layouts import generate_layouts, layout_plan

from .layout_helpers import generated_files, layout_templates

ROOT = Path(__file__).parents[3]
IME = PurePosixPath("spec/custom/isa/ime")


def _collection():
    spec = importlib.util.spec_from_file_location(
        "ime_layouts", ROOT / IME.as_posix() / "layouts.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ime_layout_collection()


def test_ime_layouts_have_no_drift() -> None:
    assert generate_layouts(ROOT, check=True, collections=(_collection(),)) == ()


def test_ime_recipes_own_every_generated_file_and_template() -> None:
    collection = _collection()
    plan = layout_plan(ROOT, collections=(collection,))
    owned = {path for path in plan.owned_paths if path.suffix == ".yaml"}
    assert owned == generated_files(IME)
    sources = {collection.source_root / job.source for job in collection.jobs}
    assert sources == layout_templates(IME)
