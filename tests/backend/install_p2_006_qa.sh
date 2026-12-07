#!/usr/bin/env bash
# CI-only: signed immutable Ubuntu indexes, exact revisions, no live-apt fallback.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
definition="$root/tests/backend/p2_006_qa_environment.json"
source /etc/os-release
test "$VERSION_ID" = "24.04"
test "$(dpkg --print-architecture)" = "amd64"
if [[ -n "${P2_006_APT_BUNDLE:-}" ]]; then
  python "$root/tests/backend/p2_006_apt_bundle.py" install "$P2_006_APT_BUNDLE"
else
# RUNNER_TEMP ancestors can deny _apt traversal even when this directory is 755.
# Ubuntu /tmp is traversable; the fresh owned directory permits no foreign writes.
qa_apt="$(mktemp -d /tmp/p2-006-apt.XXXXXX)"
snapshot="$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["snapshot"])' "$definition")"
cat > "$qa_apt/sources.list" <<EOF
deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/$snapshot noble main universe
deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/$snapshot noble-updates main universe
deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/$snapshot noble-security main universe
EOF
# Ignore runner/PPA/live indexes; dependencies resolve only from the same snapshot.
# Every retry receives fresh lists; partial or unsigned indexes must fail closed.
chmod 755 "$qa_apt"
sudo -u _apt test -x "$qa_apt"
verified_lists="$(python "$root/tests/backend/p2_006_snapshot_index.py" "$qa_apt" "$snapshot")"
# Expired historical metadata is expected; archive signature/hash checks stay enabled.
mapfile -t packages < <(python -c 'import json,sys; d=json.load(open(sys.argv[1])); print("\n".join(k+"="+v for k,v in d["packages"].items()))' "$definition")
archives="$(mktemp -d "$qa_apt/archives.XXXXXX")"
chmod 755 "$archives"
sudo install -d -o _apt -g root -m 700 "$archives/partial"
sudo -u _apt test -w "$archives/partial"
python "$root/tests/backend/p2_006_package_acquisition.py" "$qa_apt" "$verified_lists" "$archives" "${packages[@]}"
fi
python "$root/tests/backend/verify_p2_006_qa_environment.py"
mkdir -p "$HOME/.local/share/fonts"
cp "$root/backend/app/services/assets/fonts/"*.ttf "$HOME/.local/share/fonts/"
fc-cache -f
