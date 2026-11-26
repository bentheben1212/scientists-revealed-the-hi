#!/usr/bin/env bash
# Gets a Linux PC ready to build 3Dii U and its AppImage, as tools/setup.py does a Windows PC:
#   tools/linux/build_deps.sh [--jobs N]
#
# - CafeGLSL v0.2.0's offline compiler, built from upstream's tag as upstream builds it for Linux (cafecompiler/compile_for_host.sh, with
#   tools/win/build_cafeglsl.ps1's options), into third_party/cafeglsl/glslcompiler, with the libraries it loads beside it in lib/
# - makerom v0.19.0, built from Project_CTR's tag, into builder/bin/makerom
# - CafeGLSL's Wii U library and FFmpeg's AAC decoder for the Wii U, from this project's deps-1 zip (tools/setup.py), checked by its hash
# - devkitPPC and wut: $DEVKITPRO (/opt/devkitpro) if they're there, else copied out of devkitPro's Docker image, devkitpro/devkitppc
#
# Needs git, curl, unzip, make, a C/C++ compiler, pkg-config, meson, ninja, flex, bison, Python's mako (and setuptools on Python 3.12 and
# later: Mesa's build imports distutils), zlib's, expat's and libdrm's headers, and patchelf. On Debian or Ubuntu:
#   sudo apt install build-essential git curl unzip pkg-config meson ninja-build flex bison python3-mako python3-setuptools \
#     zlib1g-dev libexpat1-dev libdrm-dev patchelf
# Run it again whenever: it skips what's already there. Sources build in third_party/src, which can be deleted afterwards.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
JOBS="$(nproc 2>/dev/null || echo 4)"
while [ $# -gt 0 ]; do
    case "$1" in
        --jobs) JOBS="$2"; shift 2 ;;
        *) echo "usage: $0 [--jobs N]" >&2; exit 2 ;;
    esac
done
SRC="$ROOT/third_party/src"
DKP="${DEVKITPRO:-/opt/devkitpro}"
DEPS_URL=https://github.com/J-Glitch2502/3dii-u/releases/download/deps-1/3dii-u-deps-1.zip
DEPS_SHA256=9cad1a44cfd2322cbc1c269e6774adb136cf57c5b1eb2d0273a4fa1c0a9caa0e  # tools/setup.py's DEPS_SHA256
mkdir -p "$SRC"

# ---- CafeGLSL v0.2.0, the compiler every shader a build ships comes from (tools/win/build3ds.py: GLSLC)
OUT="$ROOT/third_party/cafeglsl"
if [ ! -x "$OUT/glslcompiler" ]; then
    echo "== CafeGLSL v0.2.0"
    if [ ! -f "$SRC/CafeGLSL/meson.build" ]; then
        git -c advice.detachedHead=false clone --quiet --depth 1 --branch v0.2.0 https://github.com/Exzap/CafeGLSL.git "$SRC/CafeGLSL"
    fi
    (
        cd "$SRC/CafeGLSL"
        # C++'s runtime goes in the program, so it runs on systems with an older libstdc++ than this one
        [ -f build-linux/build.ninja ] || meson setup build-linux -Db_sanitize=none -Dtools=glsl -Dvulkan-drivers= -Dgallium-drivers=r600 \
            -Db_lundef=false -Dglx=disabled -Degl=disabled -Dplatforms= -Dllvm=disabled -Dzstd=disabled --buildtype=release \
            -Dcpp_link_args='-static-libstdc++ -static-libgcc' -Dc_link_args='-static-libgcc'
        nice -n 10 ninja -C build-linux -j "$JOBS" cafecompiler/glslcompiler.elf
    )
    mkdir -p "$OUT/lib"
    cp "$SRC/CafeGLSL/build-linux/cafecompiler/glslcompiler.elf" "$OUT/glslcompiler"
    # The libraries it loads that a desktop may lack (zlib, libelf, expat), beside it in lib/. The C library and the loader stay the system's.
    ldd "$OUT/glslcompiler" | awk '/=> \// { print $3 }' | while read -r lib; do
        case "$(basename "$lib")" in
            libc.so*|libm.so*|libdl.so*|libpthread.so*|librt.so*|ld-linux*|libgcc_s.so*|libstdc++.so*) ;;
            *) cp -L "$lib" "$OUT/lib/" ;;
        esac
    done
    patchelf --set-rpath '$ORIGIN/lib' "$OUT/glslcompiler"
    "$OUT/glslcompiler" 2>&1 | head -3 || true  # its usage, to show it runs
fi

# ---- makerom v0.19.0, which turns a game's CIA into a .3ds before it's decrypted (builder/cia_to_decrypted_3ds.py)
if [ ! -x "$ROOT/builder/bin/makerom" ]; then
    echo "== makerom v0.19.0"
    if [ ! -f "$SRC/Project_CTR/makerom/makefile" ]; then
        git -c advice.detachedHead=false clone --quiet --depth 1 --branch makerom-v0.19.0 https://github.com/3DSGuy/Project_CTR.git "$SRC/Project_CTR"
    fi
    # one job: its deps and the program are one make run, and in parallel it links before its libraries are made
    make -C "$SRC/Project_CTR/makerom" PROJECT_PLATFORM_ARCH=x86_64 deps all >"$SRC/makerom-build.log" 2>&1 || { tail -30 "$SRC/makerom-build.log"; exit 1; }
    mkdir -p "$ROOT/builder/bin"
    cp "$SRC/Project_CTR/makerom/bin/makerom" "$ROOT/builder/bin/makerom"
fi

# ---- CafeGLSL's Wii U library and the AAC decoder: built for the Wii U, so the same files as on Windows
if [ ! -d "$ROOT/third_party/cafeglsl_ppc/cafeglsl-1.0.0-rc1-wiiu-ppc" ] || [ ! -d "$ROOT/toolchain/aac_ppc" ]; then
    echo "== the deps-1 zip: CafeGLSL's Wii U library and the AAC decoder"
    ZIP="$SRC/3dii-u-deps-1.zip"
    [ -f "$ZIP" ] || curl -fsSL --retry 4 -o "$ZIP" "$DEPS_URL"
    echo "$DEPS_SHA256  $ZIP" | sha256sum -c --quiet || { echo "the deps zip isn't the one tools/setup.py expects" >&2; rm -f "$ZIP"; exit 1; }
    unzip -q -o "$ZIP" 'third_party/cafeglsl_ppc/*' 'toolchain/aac_ppc/*' 'third_party/DEPS-NOTICES.txt' -d "$ROOT"
fi

# ---- devkitPPC and wut
if [ ! -x "$DKP/devkitPPC/bin/powerpc-eabi-gcc" ] || [ ! -x "$DKP/tools/bin/elf2rpl" ]; then
    echo "== devkitPPC and wut, from devkitPro's Docker image, into $DKP"
    if ! command -v docker >/dev/null; then
        echo "Install devkitPPC and wut (devkitPro's pacman: wiiu-dev) into $DKP, or install Docker and run this again." >&2
        exit 1
    fi
    docker pull devkitpro/devkitppc:latest
    id="$(docker create devkitpro/devkitppc:latest)"
    trap 'docker rm -f "$id" >/dev/null' EXIT
    mkdir -p "$DKP"
    for part in devkitPPC wut tools; do
        docker cp "$id:/opt/devkitpro/$part" "$DKP/"
    done
fi
grep -q 'OSThreadEntryPointFn)(int argc, void \*argv)' "$DKP/wut/include/coreinit/thread.h" \
    || { echo "wut in $DKP is older than 1.9.2, which the port needs (tools/setup.py: wut_current)" >&2; exit 1; }

# devkitPro's Linux programs need glibc 2.36 or later: on an older system they're there but can't start
DKP_GCC="$("$DKP/devkitPPC/bin/powerpc-eabi-gcc" -dumpversion)" \
    || { echo "devkitPPC in $DKP doesn't run here (devkitPro's builds need glibc 2.36 or later; this has $(ldd --version | head -1))" >&2; exit 1; }
echo "ready: devkitPPC $DKP_GCC, CafeGLSL $OUT/glslcompiler, makerom $ROOT/builder/bin/makerom"
