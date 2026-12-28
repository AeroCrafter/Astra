#!/bin/zsh
# Build from source on an Apple Silicon Mac. No model downloads without an explicit option.
set -euo pipefail
umask 077
cd "${0:A:h}"
mode="${1:---base}"
case "$mode" in
  --base|--chat|--tools|--full) ;;
  *) echo "Usage: ./setup.sh [--base | --chat | --tools | --full]"; exit 2 ;;
esac
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "Apple Silicon macOS is required.";exit 1; }
for cmd in uv swiftc iconutil git ffmpeg ffprobe; do
  command -v "$cmd" >/dev/null || { echo "Missing $cmd. Install Apple command line tools and brew install uv ffmpeg.";exit 1; }
done
if [[ -z "${ASTRA_HOME:-}" && -f .astra-home ]];then export ASTRA_HOME="$(cd "$(cat .astra-home)" && pwd -P)";fi
export ASTRA_HOME="${ASTRA_HOME:-$HOME/Library/Application Support/Astra}"
[[ "$ASTRA_HOME" = /* ]] || { echo "Set ASTRA_HOME to an absolute path.";exit 1; }
base="$ASTRA_HOME/runtime"
tmp="$base/build"
mkdir -p "$base/env" "$tmp"
core="$base/env/core"
if [[ ! -x "$core/bin/python" ]]; then uv venv --python 3.12 "$core"; fi
if [[ "$mode" == --base ]]; then
  uv pip install --python "$core/bin/python" -r requirements-base.txt
else
  uv pip install --python "$core/bin/python" -r requirements-core.txt
fi
"$core/bin/python" -c 'from memory import setup; setup()'
if [[ "$mode" == --tools || "$mode" == --full ]]; then
  video="$base/env/video"
  if [[ ! -x "$video/bin/python" ]]; then uv venv --python 3.12 "$video"; fi
  uv pip install --python "$video/bin/python" -r requirements-video.txt
  depot="$tmp/ltx-2-mlx"
  rev=09df30a36c42d67145067b93da53b24e5faf270c
  if [[ ! -d "$depot/.git" ]]; then
    git init -q "$depot"
    git -C "$depot" remote add origin https://github.com/dgrauet/ltx-2-mlx.git
  fi
  if ! git -C "$depot" cat-file -e "$rev^{commit}" 2>/dev/null;then git -C "$depot" fetch --depth=1 origin "$rev";fi
  git -C "$depot" checkout -q --detach "$rev"
  wheels="$(mktemp -d "$tmp/wheels.XXXXXXXX")"
  for package in ltx-core-mlx ltx-pipelines-mlx;do
    uv build --python 3.12 --wheel --out-dir "$wheels" "$depot/packages/$package"
  done
  uv pip install --no-deps --python "$video/bin/python" "$wheels"/*.whl
fi
if [[ "$mode" == --chat || "$mode" == --full ]]; then
  "$core/bin/python" models.py --install --only chat
fi
if [[ "$mode" == --full ]]; then "$core/bin/python" models.py --install; fi
"$core/bin/python" -m unittest discover -s tests -q
zsh mac/build.sh "$PWD/build" "$tmp/native"
echo "Ready: $PWD/build/Astra.app"
