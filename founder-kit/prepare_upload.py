#!/usr/bin/env python3
"""PREPARE FILES FOR UPLOAD TO TRACK 1 (runs on the Founder's own computer; Python 3.8+, no extra packages).

    python3 prepare_upload.py LION-BRAND-STUDIOS-MASTER-ARCHIVE-2026-09-25.zip
    python3 prepare_upload.py some-folder/                  (a folder is zipped first)
    python3 prepare_upload.py big.zip --part-mb 200          (choose a smaller size if an upload is refused)

For every input it writes, into ./ready-to-upload/:
    <name>.sha256          the checksum of the whole file (upload this with it, always)
    <name>                 the file itself, if it is not larger than --part-mb
    <name>.part-0001-of-N  ... parts, if it is larger, plus <name>.parts.json listing every part's checksum

Upload everything in ready-to-upload/. Track 1 finds parts by their checksums, verifies each, rebuilds the file and
checks the whole against <name>.sha256 before anything else happens. Renaming files does no harm.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile

FORMAT = "track1-parts/1"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def zip_folder(folder, out_dir):
    base = os.path.basename(os.path.normpath(folder))
    target = os.path.join(out_dir, base + ".zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        for dp, dns, fns in os.walk(folder):
            dns.sort()
            for fn in sorted(fns):
                p = os.path.join(dp, fn)
                z.write(p, os.path.relpath(p, os.path.dirname(os.path.normpath(folder))))
    return target


def prepare(path, out_dir, part_bytes):
    name = os.path.basename(path)
    whole = sha256(path)
    size = os.path.getsize(path)
    with open(os.path.join(out_dir, name + ".sha256"), "w", encoding="utf-8") as f:
        f.write("%s  %s\n" % (whole, name))
    if size <= part_bytes:
        if os.path.abspath(os.path.dirname(path)) != os.path.abspath(out_dir):
            shutil.copyfile(path, os.path.join(out_dir, name))
        return [name, name + ".sha256"]
    count = (size + part_bytes - 1) // part_bytes
    parts, files = [], []
    with open(path, "rb") as src:
        for i in range(count):
            pname = "%s.part-%04d-of-%04d" % (name, i + 1, count)
            h, n = hashlib.sha256(), 0
            with open(os.path.join(out_dir, pname), "wb") as dst:
                while n < part_bytes:
                    chunk = src.read(min(1 << 20, part_bytes - n))
                    if not chunk:
                        break
                    dst.write(chunk)
                    h.update(chunk)
                    n += len(chunk)
            parts.append({"file": pname, "size": n, "sha256": h.hexdigest()})
            files.append(pname)
    manifest = {"format": FORMAT, "name": name, "size": size, "sha256": whole, "parts": parts}
    with open(os.path.join(out_dir, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)
    if os.path.abspath(os.path.dirname(path)) == os.path.abspath(out_dir):
        os.remove(path)                                   # a zipped folder: keep only its parts
    return files + [name + ".parts.json", name + ".sha256"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--part-mb", type=int, default=400)
    ap.add_argument("--out", default="ready-to-upload")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    listed = []
    for p in a.paths:
        if os.path.isdir(p):
            p = zip_folder(p, a.out)
        listed += prepare(p, a.out, a.part_mb * 1024 * 1024)
    print("Upload these %d files from %s/:" % (len(listed), a.out))
    for n in listed:
        print("  " + n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
