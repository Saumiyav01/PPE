#!/usr/bin/env bash
# Project-local tool directories. Source this file before invoking build tools.
set -euo pipefail
_ppe_toolchain_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_ppe_root="$(cd "$_ppe_toolchain_dir/.." && pwd)"
export PPE_ROOT="$_ppe_root"
export CARGO_HOME="$_ppe_root/.tools/cargo"
export RUSTUP_HOME="$_ppe_root/.tools/rustup"
export UV_CACHE_DIR="$_ppe_root/.tools/uv-cache"
export UV_PYTHON_INSTALL_DIR="$_ppe_root/.tools/python"
export UV_TOOL_DIR="$_ppe_root/.tools/uv-tools"
export PATH="$CARGO_HOME/bin:$PATH"
unset _ppe_toolchain_dir _ppe_root
