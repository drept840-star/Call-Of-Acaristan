#!/usr/bin/env bash
# One-time setup inside WSL2 Ubuntu for exporting Call of Acaristan Android APKs.
# Run inside WSL2 Ubuntu:
#   bash mobile/android/setup_buildozer_ubuntu.sh
set -euo pipefail

echo "=== Installing Android / Buildozer toolchain for Call of Acaristan ==="
sudo apt-get update
sudo apt-get install -y \
    python3 python3-pip python3-venv \
    git zip unzip openjdk-17-jdk \
    autoconf libtool pkg-config zlib1g-dev \
    libncurses5-dev libncursesw5-dev libtinfo5 \
    cmake libffi-dev libssl-dev ccache lld

python3 -m pip install --user --upgrade pip wheel setuptools
python3 -m pip install --user --upgrade cython buildozer

if ! grep -q '$HOME/.local/bin' "$HOME/.bashrc" 2>/dev/null; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
fi
export PATH="$HOME/.local/bin:$PATH"

echo
echo "Buildozer version: $(buildozer --version)"
echo "Setup complete. You can now run: python tools/build_mobile.py --debug"
