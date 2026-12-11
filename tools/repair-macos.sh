#!/usr/bin/env bash
# cibuildwheel macOS repair. delocate's install-name rewrites break the dylibs' ad-hoc
# signatures, and Apple Silicon kills runswmm when it loads one, so re-sign every bundled
# dylib and runswmm, then repack so the wheel's RECORD matches.
set -euo pipefail

delocate_archs="$1"
dest_dir="$2"
wheel="$3"

delocate-wheel --require-archs "$delocate_archs" -w "$dest_dir" -v "$wheel"

# Pinned: this runs inside the release build that publishes to PyPI.
python -m pip install --quiet "wheel==0.48.0"
for repaired in "$dest_dir"/*.whl; do
  work="$(mktemp -d)"
  python -m wheel unpack --dest "$work" "$repaired"
  # -type f skips the alias symlinks (their real target is signed via *.dylib).
  find "$work" \( -name '*.dylib' -o -name runswmm \) -type f -print0 |
    xargs -0 codesign --force --sign -
  rm -f "$repaired"
  python -m wheel pack --dest-dir "$dest_dir" "$work"/*/
  rm -rf "$work"
done
