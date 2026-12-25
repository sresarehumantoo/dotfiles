#!/usr/bin/env bash
# Install the staged component this script sits next to.
set -euo pipefail
umask 022

usage() {
    cat <<'EOF'
Usage: install.sh [--apply]

Without --apply, checks the staged files against SHA256SUMS and SYMLINKS and
lists what would be replaced. With --apply, copies every file that would be
replaced to a backup directory, prints the command that undoes the install,
then installs. A root/ tree installs to /, needs root and leaves /opt/<name>
owned by root; a home/ tree installs to $HOME and must be run as that user.
EOF
}

die() {
    echo "install.sh: $*" >&2
    exit 1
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

export LC_ALL=C
cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
name=$(basename "$PWD")
sha256sum --quiet -c SHA256SUMS
diff <(cut -c67- SHA256SUMS | sort) \
    <(find . ! -type d ! -type l ! -path ./SHA256SUMS | sort) >&2 ||
    die "the staged files are not the ones in SHA256SUMS"
diff SYMLINKS <(find . -type l -printf '%p -> %l\n' | sort) >&2 ||
    die "the staged symlinks are not the ones in SYMLINKS"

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
    die "$name installs to /, run it as root"
fi
if [[ $tree == home && $EUID -eq 0 ]]; then
    die "$name installs to your home directory, do not run it as root"
fi

mkdir -p "$(dirname "$backup")"
mkdir "$backup" "$backup/files"
added=()
for file in "${files[@]}"; do
    if [[ -e $dest/$file || -L $dest/$file ]]; then
        mkdir -p "$backup/files/$(dirname "$file")"
        cp -a "$dest/$file" "$backup/files/$file"
    else
        added+=("$dest/$file")
    fi
done
{
    echo "#!/usr/bin/env bash"
    echo "set -euo pipefail"
    printf 'tar -C %q -c --mode=u-s,g-s . | tar -C %q -xp --no-same-owner --no-overwrite-dir\n' \
        "$backup/files" "${dest:-/}"
    if ((${#added[@]})); then
        printf 'rm -f --'
        printf ' %q' "${added[@]}"
        echo
    fi
} >"$backup/undo.sh"

echo "backup: $backup"
[[ $tree == home ]] || echo "the undo command needs root"
printf 'undo:   bash %q\n' "$backup/undo.sh"

if [[ $tree == root ]]; then
    # A user who owns the prefix could swap the binaries root just installed.
    for prefix in root/opt/*/; do
        [[ -d $prefix ]] || continue
        prefix=/opt/$(basename "$prefix")
        mkdir -p "$prefix"
        chown -R root:root "$prefix"
        chmod -R go-w "$prefix"
    done
fi
for file in "${files[@]}"; do
    mkdir -p "$dest/$(dirname "$file")"
    cp -P --preserve=mode,timestamps --remove-destination "$tree/$file" "$dest/$file"
done

echo "installed $name"
