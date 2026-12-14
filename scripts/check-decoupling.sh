#!/usr/bin/env bash
# Fail if site-coupled content appears in tracked files.
#
# WHY THIS EXISTS
# This repo is public and configures workstations generally, including machines
# out-of-band of any particular network. Site-specific content (internal hosts,
# RFC1918 addressing, private CAs, Vault paths, forge credentials) belongs in
# the local-override files the tracked configs already opt into:
#
#     ~/.gitconfig.local     <- [include] in config/git/gitconfig
#     ~/.profile.local       <- sourced from config/shell/profile
#     ~/.config/sway/outputs.conf  <- include in config/sway/config
#
# Those are versioned in a separate internal repo, not here.
#
# This check exists because the coupling it looks for was previously committed
# and published, and stayed there for months without anyone noticing. Removing
# it from HEAD does not unpublish it -- so the value now is preventing the next
# one, which is exactly what a CI gate does and what a history rewrite does not.
#
# Identifiers that cannot be listed here without publishing them go in a file
# outside the repo, one extended regex per line (blank lines and # comments
# ignored), matched case-insensitively: $DECOUPLING_PATTERNS, or by default
# ~/.config/dfinstall/decoupling-patterns. It is read when present; CI has none.
#
# --commits <rev-list args> checks commits instead of the tree: their messages,
# author and committer, and every line they add. Before a push:
#
#     scripts/check-decoupling.sh --commits HEAD --not --remotes
#
# Escape hatch: a line carrying the marker  decoupling-ok:<reason>  is exempt.
# Use it sparingly and say why.
set -euo pipefail

cd -- "$(git rev-parse --show-toplevel)"

usage="usage: $0 [--commits <rev-list args>...]"
mode=tree
if [ "${1:-}" = --commits ] && [ "$#" -gt 1 ]; then
    shift
    mode=commits
elif [ "$#" -gt 0 ]; then
    echo "$usage" >&2
    exit 2
fi

patterns_file=${DECOUPLING_PATTERNS:-${XDG_CONFIG_HOME:-$HOME/.config}/dfinstall/decoupling-patterns}
private=
if [ -n "${DECOUPLING_PATTERNS:-}" ] || [ -e "$patterns_file" ]; then
    [ -r "$patterns_file" ] || {
        echo "cannot read patterns file $patterns_file" >&2
        exit 2
    }
    mapfile -t lines < <(grep -vE '^[[:space:]]*(#|$)' -- "$patterns_file" || true)
    if [ "${#lines[@]}" -gt 0 ]; then
        private=$(printf '(%s)|' "${lines[@]}")
        private=${private%|}
        rc=0
        grep -E -- "$private" /dev/null 2>/dev/null || rc=$?
        [ "$rc" -eq 1 ] || {
            echo "invalid pattern in $patterns_file" >&2
            exit 2
        }
    fi
fi

fail=0
report() {
    printf '\n  %s\n' "$1"
    shift
    printf '    %s\n' "$@"
    fail=1
}

if [ "$mode" = tree ]; then
    what="tracked files"
    # Tracked files PLUS untracked-but-not-ignored ones, so this catches a leak
    # before it is committed rather than after. Excludes this script, which
    # necessarily names every pattern it looks for.
    mapfile -t files < <(
        git ls-files -co --exclude-standard |
            grep -vE '^scripts/check-decoupling\.sh$' || true
    )
    [ "${#files[@]}" -gt 0 ] || {
        echo "no tracked files found -- refusing to pass vacuously" >&2
        exit 2
    }
    echo "Checking ${#files[@]} tracked files for site coupling..."
else
    what="commits"
    count=$(git rev-list --count "$@")
    [ "$count" -gt 0 ] || {
        echo "OK: no commits to check."
        exit 0
    }
    text=$(mktemp)
    where=$(mktemp)
    trap 'rm -f -- "$text" "$where"' EXIT
    # $text holds each line to check and $where, line for line, the commit and
    # source it came from, so ^ and $ in a pattern anchor to the line itself.
    {
        git log --no-color --format='%x01%h%n%an <%ae>%n%cn <%ce>%n%B' "$@"
        git log --no-color --no-ext-diff -p --format='%x02%h' "$@" -- \
            . ':(exclude)scripts/check-decoupling.sh'
    } | awk -v text="$text" -v where="$where" '
        index($0, "\001") == 1 { sha = substr($0, 2); n = 0; patch = 0; next }
        index($0, "\002") == 1 { sha = substr($0, 2); patch = 1; hunk = 0; next }
        patch && /^diff --git / { hunk = 0; next }
        patch && !hunk && /^\+\+\+ / { file = substr($0, 7); next }
        patch && /^@@ / { hunk = 1; next }
        patch && !(hunk && /^\+/) { next }
        patch { print substr($0, 2) > text; print sha " " file > where; next }
        {
            n++
            print > text
            print sha " " (n == 1 ? "author" : n == 2 ? "committer" : "message") > where
        }'
    echo "Checking $count commits for site coupling..."
fi

search() {
    local pattern="$1"
    shift
    if [ "$mode" = tree ]; then
        grep -nIE --with-filename "$@" "$pattern" -- "${files[@]}"
    else
        # -a, not -I: one undecodable line would make grep skip the whole file.
        grep -naE "$@" "$pattern" -- "$text" |
            awk 'NR == FNR { at[NR] = $0; next }
                { n = $0; sub(/:.*/, "", n); sub(/^[0-9]+:/, ""); print at[n] ": " $0 }' "$where" -
    fi
}

scan() {
    local label="$1" pattern="$2"
    shift 2
    local hits
    hits=$(search "$pattern" "$@" 2>/dev/null |
        grep -v 'decoupling-ok:' || true)
    if [ -n "$hits" ]; then
        report "$label" "$hits"
    fi
}

# A full dotted quad, so version strings like "sway 1.10.1" do not match.
scan "RFC1918 address" \
    '\b(10\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}|192\.168\.[0-9]{1,3}\.[0-9]{1,3}|172\.(1[6-9]|2[0-9]|3[01])\.[0-9]{1,3}\.[0-9]{1,3})\b'

# Deliberately NOT a generic ".local/.lan" sweep: those collide with the
# established dotfile convention (.gitconfig.local, .tmux.conf.local, .env.local)
# and produced nothing but false positives. This targets the identifiers that
# actually couple this repo to one site.
scan "internal hostname / private domain" \
    '\b[A-Za-z0-9-]+\.(internal|homelab|intranet)\b|\baboutowenpierce\b|\blabcore\b'

scan "Vault path or secret reference" \
    '(vault (kv|read|write) |VAULT_ADDR|\bhomelab/[a-z-]+|hvs\.[A-Za-z0-9])'

scan "credential material" \
    '(BEGIN (OPENSSH|RSA|EC|DSA|PGP) PRIVATE KEY|glpat-[A-Za-z0-9_-]{20}|ghp_[A-Za-z0-9]{36}|AKIA[0-9A-Z]{16})'

if [ -n "$private" ]; then
    scan "pattern from $patterns_file" "$private" -i
fi

if [ "$fail" -ne 0 ]; then
    printf '\nFAIL: site-coupled content found in %s.\n' "$what"
    [ "$mode" = tree ] || cat <<'EOF'

Rewrite those commits before they are pushed: reword the message, reset the
author, or take the line out of the commit that added it.
EOF
    cat <<'EOF'

Move it to the matching local-override file (see the header of this script),
and version it in the internal companion repo instead. If a hit is a false
positive -- documentation of the convention, an example, an upstream URL --
append a marker to that line:

    # decoupling-ok: <why>

EOF
    exit 1
fi

echo "OK: no site coupling in $what."
