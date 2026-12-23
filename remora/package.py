#!/usr/bin/env python3
"""Packages the Remora build of Xenia Canary: notices, archive, fingerprint.

Usage (after a Release build of xenia-app):

    python remora/package.py <version> <output folder>

Writes <output folder>/xenia-for-remora-<version>.zip and prints the values
Remora pins (size, SHA-256, installed size). The archive holds the executable,
Xenia's licence unchanged, REMORA-BUILD.txt (what this build is and where its
source is) and THIRD-PARTY-NOTICES.txt.

It refuses to package an executable whose source is not the committed one: the
LGPL components linked in require the exact source to be available.
"""

import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THIRD_PARTY = ROOT / "third_party"
EXECUTABLE = ROOT / "build/bin/Windows/Release/xenia_canary.exe"

SOURCE_URL = "https://github.com/Royalguitou/xenia-for-remora"
UPSTREAM_URL = "https://github.com/xenia-canary/xenia-canary"
UPSTREAM_COMMIT = "79aee12b4ec2a41a67ab6da095f8b42dd66ccebe"

# A fixed timestamp, so that the same files always give the same archive.
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)

# What is compiled into xenia_canary.exe on Windows x64, read from the link line
# and the header dependencies of the Release build (ninja -t deps). Tools and
# tests (binutils, catch, clang-format, cpplint) and the ARM64 assembler are not
# in it. Component -> licence files, relative to third_party.
LICENCE_FILES = {
    "aes_128": ["aes_128/LICENSE"],
    "capstone": [
        "capstone/LICENSES/LICENSE.TXT",
        "capstone/LICENSES/LICENSE_LLVM.TXT",
    ],
    "cxxopts": ["cxxopts/LICENSE"],
    "date": ["date/LICENSE.txt"],
    "DES (crypto/des)": ["crypto/des/LICENSE"],
    "DirectX-Headers": ["DirectX-Headers/LICENSE"],
    "DirectXShaderCompiler (headers)": ["DirectXShaderCompiler/LICENSE.TXT"],
    "discord-rpc": ["discord-rpc/LICENSE"],
    "disruptorplus": ["disruptorplus/LICENSE.txt"],
    "FFmpeg (libavcodec, libavformat, libavutil; LGPL-2.1-or-later)": [
        "FFmpeg/COPYING.LGPLv2.1"
    ],
    "FidelityFX-CAS": ["FidelityFX-CAS/LICENSE.txt"],
    "FidelityFX-FSR": ["FidelityFX-FSR/license.txt"],
    "fmt": ["fmt/LICENSE"],
    "FXAA": ["fxaa/LICENSE"],
    "glslang": ["glslang/LICENSE.txt"],
    "half": ["half/LICENSE.txt"],
    "Dear ImGui": ["imgui/LICENSE.txt"],
    "libmspack (LGPL-2.1)": ["mspack/COPYING.LIB"],
    "libusb (LGPL-2.1-or-later)": ["libusb/COPYING"],
    "LLVM (headers)": ["llvm/LICENSE.txt"],
    "pugixml": ["pugixml/LICENSE.md"],
    "rapidcsv": ["rapidcsv/LICENSE"],
    "RapidJSON": ["rapidjson/license.txt"],
    "SDL3": ["SDL3/LICENSE.txt"],
    "snappy": ["snappy/COPYING"],
    "SPIRV-Tools (headers)": ["SPIRV-Tools/LICENSE"],
    "tabulate": [
        "tabulate/LICENSE",
        "tabulate/LICENSE.optional-lite",
        "tabulate/LICENSE.termcolor",
        "tabulate/LICENSE.variant-lite",
    ],
    "toml++": ["tomlplusplus/LICENSE"],
    "utfcpp": ["utfcpp/LICENSE"],
    "Vulkan-Headers": ["Vulkan-Headers/LICENSE.md"],
    "Vulkan Memory Allocator": ["VulkanMemoryAllocator/LICENSE.txt"],
    "xbyak": ["xbyak/COPYRIGHT"],
    "xxHash": ["xxhash/LICENSE"],
    "ZArchive": ["zarchive/LICENSE"],
    "zlib-ng": ["zlib-ng/LICENSE.md"],
    "Zstandard": ["zstd/LICENSE"],
}

# Components whose licence is only a comment in their source: the lines from the
# first marker to the last one, both included.
EMBEDDED_NOTICES = {
    "DXBCChecksum": (
        "dxbc/DXBCChecksum.cpp",
        "// Copyright 2008-2016 (c), Advanced Micro Devices",
        " ** documentation and/or software.",
    ),
    "MicroProfile": (
        "microprofile/microprofile.h",
        "// This is free and unencumbered software",
        "// For more information, please refer to",
    ),
    "RenderDoc in-application API": (
        "renderdoc/renderdoc_app.h",
        " * The MIT License (MIT)",
        " * THE SOFTWARE.",
    ),
    "Rijndael (crypto/rijndael-alg-fst.c)": (
        "crypto/rijndael-alg-fst.c",
        " * Optimised ANSI C code for the Rijndael cipher",
        " * EVEN IF ADVISED OF THE POSSIBILITY",
    ),
    "SHA-256 (crypto/sha256.cpp)": (
        "crypto/sha256.cpp",
        "// Copyright (c) 2014,2015 Stephan Brumme",
        "// Altered for use in Xenia.",
    ),
    "stb": (
        "stb/stb_image_write.h",
        "ALTERNATIVE A - MIT License",
        "SOFTWARE.",
    ),
    "TinySHA1": (
        "crypto/TinySHA1.hpp",
        " * TinySHA1 - a header only implementation",
        " * Modified for use by Xenia",
    ),
}


def fail(message):
    sys.exit(f"package.py: {message}")


def git(*args):
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def read_text(relative_path):
    path = THIRD_PARTY / relative_path
    if not path.is_file():
        fail(f"licence file missing: {path}")
    return path.read_text(encoding="utf-8-sig").strip("\r\n")


def embedded_notice(relative_path, first, last):
    lines = read_text(relative_path).splitlines()
    for start, line in enumerate(lines):
        if line.startswith(first):
            for end in range(start, len(lines)):
                if lines[end].startswith(last):
                    return "\n".join(lines[start : end + 1])
    fail(f"notice not found in {relative_path}: '{first}' to '{last}'")


def third_party_notices():
    notices = {
        name: "\n\n".join(read_text(path) for path in paths)
        for name, paths in LICENCE_FILES.items()
    }
    for name, source in EMBEDDED_NOTICES.items():
        notices[name] = embedded_notice(*source)
    names = sorted(notices, key=str.casefold)

    rule = "=" * 78
    parts = [
        "THIRD-PARTY NOTICES\nDo not translate or localize.\n\n"
        f"xenia_canary.exe contains the {len(names)} components below, each under "
        "its own licence.\nXenia's own licence is in the LICENSE file.\n\n"
        "FFmpeg, libmspack and libusb are linked statically under the GNU Lesser "
        "General\nPublic License 2.1. Their source, and everything needed to "
        "rebuild this program\nwith a modified version of them, is at the address "
        "given in REMORA-BUILD.txt.\n\n" + "\n".join(f"  - {n}" for n in names)
    ]
    parts += [f"{rule}\n{name}\n{rule}\n\n{notices[name]}" for name in names]
    return "\n\n".join(parts) + "\n"


def build_note(version, commit):
    return f"""Xenia Canary, modified build for Remora - {version}

This is NOT an official Xenia build. It is a modified version of Xenia Canary,
made for the Remora launcher. The Xenia and Xenia Canary projects did not make
it, do not endorse it and do not support it: please do not report its problems
to them.

What was changed: a setting, controller_device_paths, that ties each player slot
to one physical controller.

Source of this exact build:
  {SOURCE_URL}/tree/{commit}
Made from Xenia Canary:
  {UPSTREAM_URL}/tree/{UPSTREAM_COMMIT}

Licences: LICENSE (Xenia) and THIRD-PARTY-NOTICES.txt (everything it includes).
"""


def main():
    if len(sys.argv) != 3:
        fail("usage: package.py <version> <output folder>")
    version, output = sys.argv[1], Path(sys.argv[2])

    if git("status", "--porcelain"):
        fail("the tree has uncommitted changes: the source would not match.")
    commit = git("rev-parse", "HEAD")
    if not git("branch", "-r", "--contains", commit, "--list", "remora/*"):
        fail(f"{commit} is not pushed to the 'remora' remote ({SOURCE_URL}).")

    executable = EXECUTABLE.read_bytes()
    if commit[:9].encode() not in executable:
        fail(f"{EXECUTABLE} was not built from {commit[:9]}: build it again.")

    crlf = lambda text: text.replace("\r\n", "\n").replace("\n", "\r\n").encode()
    files = {
        "xenia_canary.exe": executable,
        "LICENSE": subprocess.run(
            ["git", "show", "HEAD:LICENSE"], cwd=ROOT, check=True, capture_output=True
        ).stdout,
        "REMORA-BUILD.txt": crlf(build_note(version, commit)),
        "THIRD-PARTY-NOTICES.txt": crlf(third_party_notices()),
    }

    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"xenia-for-remora-{version}.zip"
    with zipfile.ZipFile(archive, "w") as package:
        for name, content in files.items():
            entry = zipfile.ZipInfo(name, ZIP_TIMESTAMP)
            package.writestr(entry, content, zipfile.ZIP_DEFLATED, 9)

    print(f"archive            {archive}")
    print(f"source commit      {commit}")
    print(f"sizeBytes          {archive.stat().st_size}")
    print(f"sha256             {hashlib.sha256(archive.read_bytes()).hexdigest()}")
    print(f"installedSizeBytes {sum(map(len, files.values()))}")


if __name__ == "__main__":
    main()
