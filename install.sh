#!/bin/sh
# Back Office Mac installer:  curl -fsSL https://backofficemac.mintlify.site/install | sh
# The script arrives on stdin, so every step that needs the keyboard reads /dev/tty.
set -eu

if ! command -v brew >/dev/null; then
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" </dev/tty
  echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi
command -v uv >/dev/null || brew install uv
REF="${BOM_REF:-v0.4.0}"  # a release tag: the same code for every install
uv tool install --force --quiet "backofficemac[view] @ git+https://github.com/JoshZastrow/backofficemac@$REF"  # [view]: bom view
uv tool update-shell >/dev/null
"$(uv tool dir --bin)/bom" install </dev/tty
echo "Open a new Terminal window to use the bom command."
