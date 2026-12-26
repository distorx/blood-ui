#!/usr/bin/env bash
# Build the zero-import WebAssembly demo into web/app.wasm.
set -eu

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
python3 "$root/scripts/build-seo.py"
mkdir -p web
cp "$root/AGENT_GUIDE.md" "$root/web/AGENT_GUIDE.md"
cp "$root/AGENT_GUIDE.md" "$root/web/agent-guide.md"
cp "$root/public/AGENT.md" "$root/web/AGENT.md"

# Generate finalized component and demo registries in public/r/.
sh "$root/scripts/build-registry.sh"

# Prefer an explicit $BLOOD, then Blood's per-user install (which avoids a broken
# /snap/bin/blood stub), and finally whatever `blood` resolves to on PATH.
if [ -n "${BLOOD:-}" ]; then
  blood="$BLOOD"
elif [ -x "$HOME/.blood/bin/blood" ]; then
  blood="$HOME/.blood/bin/blood"
else
  blood="blood"
fi

# If no system Clang is visible, fall back to a local LLVM toolchain when one exists.
if [ -z "${BLOOD_CC:-}" ] && ! command -v clang >/dev/null 2>&1; then
  for llvm in "${BLOOD_LLVM_HOME:-}" "$HOME/.local/opt/blood-native/llvm23" "$HOME/.local/opt/llvm23" "/tmp/opencode/llvm23"; do
    if [ -n "$llvm" ] && [ -x "$llvm/bin/clang" ]; then
      BLOOD_CC="$llvm/bin/clang"
      BLOOD_WASM_LD="${BLOOD_WASM_LD:-$llvm/bin/wasm-ld}"
      export BLOOD_CC BLOOD_WASM_LD
      break
    fi
  done
fi

# `blood_ui.web` (src/web.blood) is the cdylib surface bridge: it exports
# open_surface / step_surface / edit_surface / read_surface_* and links in the preview app.
# Building `src/main.blood` directly is rejected by Blood 0.0.23 ("expected exactly one build
# entry") because the file contains multiple top-level declarations; the package cdylib target
# produces the same zero-import Wasm binary.
"$blood" build blood_ui.web --cdylib --target wasm32-unknown-unknown -o web/app.wasm
