#!/usr/bin/env python3
"""Strip standalone text boxes (chemical shift annotations, titles, formulas) from a
binary ChemDraw .cdx file, preserving exact chemical structure nodes, bonds, and atom labels."""
import argparse
import os
import struct


def strip_cdx_annotations(in_path, out_path):
    data = open(in_path, "rb").read()
    if not data.startswith(b"VjCD0100"):
        raise ValueError(f"Not a valid binary CDX file: {in_path}")
    header = data[:22]

    def parse_children(p):
        items = []
        while p < len(data):
            tag = struct.unpack_from("<H", data, p)[0]
            if tag == 0:
                return items, p + 2
            elif tag & 0x8000:
                start = p
                obj_id = struct.unpack_from("<I", data, p + 2)[0]
                children, next_p = parse_children(p + 6)
                items.append(("obj", tag, obj_id, data[start:next_p], children))
                p = next_p
            else:
                start = p
                length = struct.unpack_from("<H", data, p + 2)[0]
                hdr_len = 4
                if length == 0xFFFF:
                    length = struct.unpack_from("<I", data, p + 4)[0]
                    hdr_len = 8
                end = p + hdr_len + length
                items.append(("prop", tag, None, data[start:end], []))
                p = end
        return items, p

    tree, _ = parse_children(22)
    stripped = 0

    def rebuild(items, parent_tag):
        nonlocal stripped
        out = bytearray()
        for kind, tag, obj_id, raw, children in items:
            if kind == "prop":
                out.extend(raw)
            else:
                # Drop standalone Text objects (0x8006) not inside a Node (0x8004)
                if tag == 0x8006 and parent_tag != 0x8004:
                    stripped += 1
                    continue
                out.extend(struct.pack("<HI", tag, obj_id))
                out.extend(rebuild(children, tag))
                out.extend(struct.pack("<H", 0))
        return bytes(out)

    new_body = rebuild(tree, 0x0000)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(header + new_body)
    print(f"Stripped {stripped} standalone text boxes -> {out_path} ({len(header)+len(new_body)} bytes)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Input annotated .cdx path")
    ap.add_argument("--output", required=True, help="Output clean structure-only .cdx path")
    args = ap.parse_args()
    strip_cdx_annotations(args.input, args.output)


if __name__ == "__main__":
    main()
