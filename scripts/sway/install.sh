#!/usr/bin/env bash
# Install the staged component this script sits next to.
set -euo pipefail

usage() {
    cat <<'EOF'
Usage: install.sh [--apply]

Without --apply, checks SHA256SUMS and lists what would be replaced.
With --apply, copies every file that would be replaced to a backup directory,
then installs. A root/ tree installs to / and needs root; a home/ tree installs
to $HOME and must be run as that user.
EOF
}

case ${1:-} in
-h | --help)
    usage
    exit 0
    ;;
"" | --apply) ;;
*)
    usage >&2
    exit 2
    ;;
esac

cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
name=$(basename "$PWD")
sha256sum --quiet -c SHA256SUMS

if [[ -d root ]]; then
    tree=root
    dest=
    backup=/var/backups/sway-stack
else
    tree=home
    dest=$HOME
    backup=${XDG_STATE_HOME:-$HOME/.local/state}/sway-stack
fi
backup=$backup/$name-$(date +%Y%m%d-%H%M%S)

mapfile -d '' files < <(cd "$tree" && find . ! -type d -printf '%P\0' | sort -z)

if [[ ${1:-} != --apply ]]; then
    for file in "${files[@]}"; do
        if [[ -e $dest/$file || -L $dest/$file ]]; then
            echo "replace $dest/$file"
        else
            echo "add     $dest/$file"
        fi
    done
    echo "nothing changed; run with --apply to install"
    exit 0
fi

if [[ $tree == root && $EUID -ne 0 ]]; then
    echo "install.sh: $name installs to /, run it as root" >&2
    exit 1
fi
if [[ $tree == home && $EUID -eq 0 ]]; then
    echo "install.sh: $name installs to your home directory, do not run it as root" >&2
    exit 1
fi

mkdir -p "$backup"
for file in "${files[@]}"; do
    if [[ -e $dest/$file || -L $dest/$file ]]; then
        mkdir -p "$backup/$(dirname "$file")"
        cp -a "$dest/$file" "$backup/$file"
    fi
done
for file in "${files[@]}"; do
    mkdir -p "$dest/$(dirname "$file")"
    cp -P --preserve=mode,timestamps --remove-destination "$tree/$file" "$dest/$file"
done

echo "installed $name"
echo "backup: $backup"
echo "undo:   tar -C $backup -c . | tar -C ${dest:-/} -x --no-overwrite-dir"
