# Copyright (c) Openchip and Software Technologies, S.L.
# SPDX-License-Identifier: BSD-3-Clause-Clear

"""Layout recipes of the ime overlay.

The recipes render the Zvvm type extensions, the supported-lambda and
floating-point disclosure parameters, and the encoding-map IDL functions from
the extension table below. The layout templates and their outputs are in this
directory.

Regenerate the files, or report drift with --check:

    uv run python spec/custom/isa/ime/layouts.py [--check]
"""

from __future__ import annotations

import argparse
import sys
from itertools import product
from pathlib import Path, PurePosixPath

from riscv_udb.generators.layout_collections import LayoutCollection, LayoutJob
from riscv_udb.generators.layouts import generate_layouts

ROOT = PurePosixPath("spec/custom/isa/ime")

# Zvvm (Integrated Matrix) element types, by the token used in extension names
IME_TYPES: dict[str, dict[str, object]] = {
    "i4": {"kind": "int", "width": 4, "name": "[U]Int4", "mx_name": "MXINT4"},
    "i8": {"kind": "int", "width": 8, "name": "[U]Int8", "mx_name": "MXINT8", "acc_name": "Int8"},
    "i16": {"kind": "int", "width": 16, "name": "[U]Int16", "acc_name": "Int16"},
    "i32": {"kind": "int", "width": 32, "name": "[U]Int32", "acc_name": "Int32"},
    "i64": {"kind": "int", "width": 64, "name": "[U]Int64", "acc_name": "Int64"},
    "ofp4": {"kind": "fp", "width": 4, "name": "OFP4 (E2M1)", "mx_name": "MXFP4"},
    "ofp8": {
        "kind": "fp",
        "width": 8,
        "name": "OFP8 (E4M3 or E5M2)",
        "mx_name": "MXFP8",
        "acc_name": "OFP8",
    },
    "fp16": {"kind": "fp", "width": 16, "name": "IEEE binary16", "acc_name": "IEEE binary16"},
    "bf16": {"kind": "fp", "width": 16, "name": "BFloat16", "acc_name": "BFloat16"},
    "fp32": {"kind": "fp", "width": 32, "name": "IEEE binary32", "acc_name": "IEEE binary32"},
    "fp64": {"kind": "fp", "width": 64, "name": "IEEE binary64", "acc_name": "IEEE binary64"},
}

# Zvvm individual extensions, as "input:accumulator" pairs.
# Source: "Computational extensions" and "Microscaling subextensions" tables of
# https://github.com/riscv/integrated-matrix-extension (commit 324c62b7: tag v0.9.0-on-main + "Apply E8M0 block scales exactly")
IME_UNSCALED_PAIRS = """
  i4:i8 i4:i16 i4:i32 i8:i8 i8:i16 i8:i32 i8:i64 i16:i16 i16:i32 i16:i64 i32:i32 i32:i64 i64:i64
  ofp4:ofp8 ofp4:fp16 ofp4:bf16 ofp4:fp32 ofp8:ofp8 ofp8:fp16 ofp8:bf16 ofp8:fp32 ofp8:fp64
  fp16:fp16 fp16:fp32 fp16:fp64 bf16:bf16 bf16:fp32 bf16:fp64 fp32:fp32 fp32:fp64 fp64:fp64
""".split()  # noqa: SIM905
IME_MX_PAIRS = """
  ofp4:ofp8 ofp4:fp16 ofp4:bf16 ofp4:fp32 ofp8:fp16 ofp8:bf16 ofp8:fp32 ofp8:fp64
  i8:fp16 i8:bf16 i8:fp32 i8:fp64 i4:fp16 i4:bf16 i4:fp32
""".split()  # noqa: SIM905


def ime_extension_name(a: str, c: str, bs: int | None = None) -> str:
    """Name of the extension with input type +a+, accumulator +c+ and block size +bs+."""

    prefix = {None: "", 32: "x", 16: "xn"}[bs]
    return f"Zvv{prefix}{a}{'' if a == c else c}mm"


def ime_zve_dependency(c: str) -> str:
    wide = c.endswith("64")
    if IME_TYPES[c]["kind"] == "int":
        return "Zve64x" if wide else "Zve32x"
    return "Zve64d" if wide else "Zve32f"


def _type_extensions() -> tuple[dict[str, object], ...]:
    extensions: list[dict[str, object]] = []
    for pair in IME_UNSCALED_PAIRS:
        a, c = pair.split(":")
        extensions.append({"a": a, "c": c, "bs": None, "implies": None})
    for bs in (32, 16):
        for pair in IME_MX_PAIRS:
            a, c = pair.split(":")
            # BS=32 FP MX implies the unscaled extension; BS=16 implies the BS=32 extension.
            # BS=32 integer MX implies nothing, because there is no unscaled integer-input FP form.
            if bs == 32 and IME_TYPES[a]["kind"] == "int":
                implies = None
            else:
                implies = ime_extension_name(a, c, {32: None, 16: 32}[bs])
            extensions.append({"a": a, "c": c, "bs": bs, "implies": implies})
    return tuple(extensions)


IME_TYPE_EXTENSIONS = _type_extensions()


def _fp_geometries() -> dict[tuple[int, int], tuple[str, ...]]:
    """(SEW, W) of each unscaled floating-point extension, with the extensions."""

    geometries: dict[tuple[int, int], list[str]] = {}
    for ext in IME_TYPE_EXTENSIONS:
        a, c = str(ext["a"]), str(ext["c"])
        if ext["bs"] is not None or IME_TYPES[c]["kind"] != "fp":
            continue
        sew = int(IME_TYPES[c]["width"])
        w = sew // int(IME_TYPES[a]["width"])
        geometries.setdefault((sew, w), []).append(ime_extension_name(a, c))
    return {key: tuple(geometries[key]) for key in sorted(geometries)}


IME_FP_GEOMETRIES = _fp_geometries()


def _extension_values(ext: dict[str, object]) -> dict[str, object]:
    a, c, bs = IME_TYPES[str(ext["a"])], IME_TYPES[str(ext["c"])], ext["bs"]
    w = int(c["width"]) // int(a["width"])
    mx = bs is not None
    if c["kind"] == "int":
        insn = {1: "vmmacc.vv", 2: "vwmmacc.vv", 4: "vqmmacc.vv", 8: "v8wmmacc.vv"}[w]
    elif a["kind"] == "int":
        insn = {2: "vfwimmacc.vv", 4: "vfqimmacc.vv", 8: "vf8wimmacc.vv"}[w]
    else:
        insn = {1: "vfmmacc.vv", 2: "vfwmmacc.vv", 4: "vfqmmacc.vv", 8: "vf8wmmacc.vv"}[w]
    return {
        "name": ime_extension_name(str(ext["a"]), str(ext["c"]), bs),  # type: ignore[arg-type]
        "mx": mx,
        "bs": bs or 0,
        "bs_encoding": 0 if bs == 32 else 1,
        "insn": insn,
        "w": w,
        "sew": c["width"],
        "input_name": a["mx_name"] if mx else a["name"],
        "acc_name": c["acc_name"],
        "input_is_int": a["kind"] == "int",
        "acc_is_int": c["kind"] == "int",
        "implies": ext["implies"] or "",
        "family": "Zvvmm" if c["kind"] == "int" else "Zvvfmm",
        "zve": ime_zve_dependency(str(ext["c"])),
    }


def _supported_lambda_values(sew: int) -> dict[str, object]:
    name = f"SUPPORTED_LAMBDA_SEW{sew}"
    return {
        "sew": sew,
        "name": name,
        "constraints": tuple(
            f"$array_includes?({name}, {lam}) -> "
            f"(VLEN >= {sew * lam * lam}) && (VLEN <= {16 * sew * lam * lam});"
            for lam in (1, 2, 4, 8, 16, 32, 64)
        ),
    }


def _disclosure_values(quantity: str, sew: int, w: int, exts: tuple[str, ...]) -> dict:
    name = f"ZVVM_FP_{quantity}_SEW{sew}_W{w}"
    supported = f"SUPPORTED_LAMBDA_SEW{sew}"
    constraints: list[str] = []
    for i, lam in enumerate((1, 2, 4, 8, 16, 32, 64)):
        includes = f"$array_includes?({supported}, {lam})"
        entry = f"{name}[{i}]"
        if quantity == "GROUPING":
            constraints += [
                f"{includes} -> (({entry} != 0) && ({entry} <= {lam}));",
                f"!{includes} -> ({entry} == 0);",
            ]
        elif quantity == "PSM":
            constraints += [
                f"!{includes} -> !{entry};",
                f'{entry} -> (ZVVM_FP_PSM1_ALGORITHM != "none");',
            ]
        else:
            constraints += [
                f'{includes} -> ({entry} != "none");',
                f'!{includes} -> ({entry} == "none");',
            ]
    return {
        "quantity": quantity,
        "sew": sew,
        "w": w,
        "name": name,
        "supported": supported,
        "exts": exts,
        "single_ext": len(exts) == 1,
        "first_ext": exts[0],
        "constraints": tuple(constraints),
    }


def _tables_values() -> dict[str, object]:
    """Rows of the encoding-map and disclosure lookup functions in ime_tables.idl.

    The encoding maps of the Zvvm specification follow one rule: a row names
    the extension Zvv<input><accumulator>mm (with an x or xn prefix for
    microscaling), and the row is reserved when no such extension exists.
    Mixed FP16/BF16 inputs with W=1 name the two single-format extensions.
    """

    known = {ime_extension_name(str(e["a"]), str(e["c"]), e["bs"]) for e in IME_TYPE_EXTENSIONS}  # type: ignore[arg-type]

    def exists(exts: list[str]) -> list[str] | None:
        return exts if all(e in known for e in exts) else None

    def fp_input(eew: int, alt: int) -> str | None:
        return {
            4: "ofp4" if alt == 0 else None,
            8: "ofp8",
            16: "fp16" if alt == 0 else "bf16",
            32: "fp32",
            64: "fp64",
        }.get(eew)

    def fp_acc(sew: int, alt: int) -> str | None:
        return {
            8: "ofp8",
            16: "fp16" if alt == 0 else "bf16",
            32: "fp32" if alt == 0 else None,
            64: "fp64" if alt == 0 else None,
        }[sew]

    def fp_exts(w: int, sew: int, aa: int, ab: int, alt: int, bs: int | None = None):
        ins = [fp_input(sew // w, aa), fp_input(sew // w, ab)]
        c = fp_acc(sew, alt)
        if None in ins or c is None:
            return None
        inputs = sorted(set(ins))  # type: ignore[type-var]
        if w == 1 and len(inputs) == 2:
            unscaled = [ime_extension_name(f, f) for f in inputs]
        else:
            unscaled = [ime_extension_name(f, c) for f in inputs]
        if exists(unscaled) is None:
            return None
        if bs is None:
            return unscaled
        if w == 1 or not all(f in ("ofp4", "ofp8") for f in inputs):
            return None
        return exists([ime_extension_name(f, c, bs) for f in inputs])

    def int_mx_exts(w: int, sew: int, aa: int, ab: int, alt: int, bs: int):
        c = fp_acc(sew, alt)
        if aa != 0 or ab != 0 or c is None:
            return None
        return exists([ime_extension_name(f"i{sew // w}", c, bs)])

    def implemented(exts, joiner: str) -> str:
        return joiner.join(f"implemented?(ExtensionName::{e})" for e in exts)

    def row(condition: str, exts) -> str:
        return f"    if ({condition}) {{\n      return {implemented(exts, ' && ')};\n    }}\n"

    bits = (0, 1)
    geometries = [(w, sew) for w, sew in product((1, 2, 4, 8), (8, 16, 32, 64)) if sew // w >= 4]

    int_rows = []
    for w, sew in geometries:
        exts = exists([ime_extension_name(f"i{sew // w}", f"i{sew}")])
        if exts is not None:
            int_rows.append(row(f"(w == {w}) && (sew == {sew})", exts))

    fp_rows = []
    for (w, sew), aa, ab, alt in product(geometries, bits, bits, bits):
        exts = fp_exts(w, sew, aa, ab, alt)
        if exts is not None:
            fp_rows.append(
                row(
                    f"(w == {w}) && (sew == {sew}) && (alt_a == {aa}) && (alt_b == {ab})"
                    f" && (alt == {alt})",
                    exts,
                )
            )

    fp_mx_rows = []
    int_mx_rows = []
    for (w, sew), aa, ab, alt, bs in product(geometries, bits, bits, bits, bits):
        condition = (
            f"(w == {w}) && (sew == {sew}) && (alt_a == {aa}) && (alt_b == {ab})"
            f" && (alt == {alt}) && (bs == {bs})"
        )
        exts = fp_exts(w, sew, aa, ab, alt, 32 if bs == 0 else 16)
        if exts is not None:
            fp_mx_rows.append(row(condition, exts))
        exts = int_mx_exts(w, sew, aa, ab, alt, 32 if bs == 0 else 16)
        if exts is not None:
            int_mx_rows.append(row(condition, exts))

    disclosure_conditions = tuple(
        (f"(sew == {sew}) && (w == {w}) && ({implemented(exts, ' || ')})", f"SEW{sew}_W{w}")
        for (sew, w), exts in IME_FP_GEOMETRIES.items()
    )
    grouping_rows = tuple(
        f"    if ({cond}) {{\n      return ZVVM_FP_GROUPING_{suffix}[lambda_enc - 1];\n    }}\n"
        for cond, suffix in disclosure_conditions
    )
    psm_rows = tuple(
        f"    if ({cond}) {{\n      return ZVVM_FP_PSM_{suffix}[lambda_enc - 1];\n    }}\n"
        for cond, suffix in disclosure_conditions
    )
    rnd_rows = tuple(
        f"    if ({cond}) {{\n"
        f'      if (ZVVM_FP_RND_{suffix}[lambda_enc - 1] == "rto") {{\n'
        f"        return 1;\n"
        f'      }} else if (ZVVM_FP_RND_{suffix}[lambda_enc - 1] == "xct") {{\n'
        f"        return 2;\n"
        f"      }}\n"
        f"      return 0;\n"
        f"    }}\n"
        for cond, suffix in disclosure_conditions
    )
    tables = {
        "int_rows": int_rows,
        "fp_rows": fp_rows,
        "fp_mx_rows": fp_mx_rows,
        "int_mx_rows": int_mx_rows,
        "grouping_rows": grouping_rows,
        "psm_rows": psm_rows,
        "rnd_rows": rnd_rows,
    }
    # The template ends each row with a newline.
    return {key: tuple(item.removesuffix("\n") for item in rows) for key, rows in tables.items()}


def ime_layout_collection() -> LayoutCollection:
    """The recipes of every file generated from a layout in the ime overlay."""

    jobs: list[LayoutJob] = []

    def add(source: str, target: str, values: dict[str, object]) -> None:
        jobs.append(LayoutJob(PurePosixPath(source), PurePosixPath(target), values))

    for ext in IME_TYPE_EXTENSIONS:
        values = _extension_values(ext)
        add("ext/ZvvTYPEmm.layout", f"ext/{values['name']}.yaml", values)
    for sew in (8, 16, 32, 64):
        add(
            "param/SUPPORTED_LAMBDA_SEWN.layout",
            f"param/SUPPORTED_LAMBDA_SEW{sew}.yaml",
            _supported_lambda_values(sew),
        )
    for (sew, w), exts in IME_FP_GEOMETRIES.items():
        for quantity in ("GROUPING", "PSM", "RND"):
            add(
                "param/ZVVM_FP_DISCLOSURE.layout",
                f"param/ZVVM_FP_{quantity}_SEW{sew}_W{w}.yaml",
                _disclosure_values(quantity, sew, w, exts),
            )
    add("isa/ime_tables.layout", "isa/ime_tables.idl", _tables_values())
    return LayoutCollection(
        name="ime",
        source_root=ROOT,
        output_root=ROOT,
        jobs=tuple(jobs),
        dependencies=(
            *LayoutCollection.__dataclass_fields__["dependencies"].default,
            ROOT / "layouts.py",
        ),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the ime overlay files from layouts.")
    parser.add_argument("--root", type=Path, default=Path("."), help="repository root")
    parser.add_argument("--check", action="store_true", help="report drift without writing")
    args = parser.parse_args(argv)
    drift = generate_layouts(args.root, check=args.check, collections=(ime_layout_collection(),))
    if args.check:
        for path in drift:
            print(path)
    return 1 if args.check and drift else 0


if __name__ == "__main__":
    sys.exit(main())
