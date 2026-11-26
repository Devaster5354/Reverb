"""
split_package.py

Unpacks the single-file codebase (reverb_codebase.txt) into a project
folder. Every file in the txt is introduced by a line

    --- FILE: relative/path/name.ext ---

Usage:
    python split_package.py reverb_codebase.txt [output_dir]

Existing files are overwritten; nothing outside output_dir is touched.
"""

import os
import re
import sys

MARK = re.compile(r"^--- FILE: (.+) ---$")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = sys.argv[1]
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "reverb"
    out_root = os.path.abspath(out_dir)

    files, name, buf = [], None, []
    for line in open(src, encoding="utf-8").read().split("\n"):
        m = MARK.match(line)
        if m:
            if name is not None:
                files.append((name, buf))
            name, buf = m.group(1).strip(), []
        elif name is not None:
            buf.append(line)
    if name is not None:
        files.append((name, buf))

    if not files:
        sys.exit("no '--- FILE: ... ---' markers found -- is this the right file?")

    for name, lines in files:
        path = os.path.abspath(os.path.join(out_root, name))
        if not path.startswith(out_root + os.sep):
            sys.exit(f"refusing to write outside {out_root}: {name}")
        while lines and lines[0] == "":
            lines.pop(0)
        while lines and lines[-1] == "":
            lines.pop()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
    print(f"wrote {len(files)} files under {out_root}")


if __name__ == "__main__":
    main()
