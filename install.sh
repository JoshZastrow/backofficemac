#!/bin/bash
# Back Office Mac installer. Run:
#   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/JoshZastrow/backofficemac/main/install.sh)"
set -euo pipefail

if ! command -v brew >/dev/null; then
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi
command -v uv >/dev/null || brew install uv
uv tool install --force --quiet git+https://github.com/JoshZastrow/backofficemac
uv tool update-shell >/dev/null
"$(uv tool dir --bin)/bom" install
echo "Open a new Terminal window to use the bom command."
