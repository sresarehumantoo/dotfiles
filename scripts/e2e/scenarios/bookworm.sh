#!/usr/bin/env bash
# e2e: base debian:bookworm
# install extras where apt has no eza package: the first run installs the rest
# with one prompt, and a re-run asks for nothing, refreshes no package lists and
# says nothing about eza. Runs as root; drives the tester account through one pty.
set -euo pipefail
# shellcheck source=../lib.sh
source "$(dirname "$0")/../lib.sh"

check "running on bookworm" grep -qx 'VERSION_CODENAME=bookworm' /etc/os-release

stage_repo tester
H=/home/tester
DF="DOTFILES=$H/dotfiles /e2e/dfinstall"

# A line for every apt update, whoever runs it.
updates=/var/log/e2e-apt-updates
: > "$updates"
chmod 644 "$updates"
echo "APT::Update::Pre-Invoke { \"echo update >> $updates\"; };" > /etc/apt/apt.conf.d/99e2e-count-updates

steps="$(mktemp)"
cat > "$steps" <<EOF
extras|$DF install extras
cached after extras|sudo -n true
apt updates so far|cp $updates $H/apt-updates-after-extras
extras again|$DF install extras
EOF
chmod 644 "$steps"

logs="$(mktemp -d)"
chown tester: "$logs"
results="$(mktemp)"
su - tester -c "expect /src/scripts/e2e/session.exp $steps tester $logs" | tee "$results"
echo

expect_step "$results" "extras" 1 0
expect_step "$results" "cached after extras" 0 1
expect_step "$results" "apt updates so far" 0 0
expect_step "$results" "extras again" 0 0

check "apt has no eza candidate" test -z "$(apt-cache madison eza)"
check "the first run's apt update was counted" test -s "$H/apt-updates-after-extras"
check "extras again ran no apt update" cmp -s "$H/apt-updates-after-extras" "$updates"
no_eza_warning() { ! grep -qi 'no installation candidate.*eza' "$1"; }
for step in "extras" "extras again"; do
    check "$step: output captured to the end" grep -q E2E_RC=0 "$logs/$step"
    check "$step: no installation candidate warning for eza" no_eza_warning "$logs/$step"
done
check "no eza package" bash -c '! dpkg -s eza >/dev/null 2>&1'
check "no eza on tester's PATH" su - tester -c '! command -v eza >/dev/null'
check "the rest of extras is installed" su - tester -c 'command -v rg >/dev/null && command -v jq >/dev/null'

finish
