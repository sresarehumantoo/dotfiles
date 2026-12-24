#!/usr/bin/env bash
# Build one locally patched desktop component in Docker and stage it.
# Nothing is installed: the staged directory carries an install.sh for that.
set -euo pipefail

usage() {
    cat <<'EOF'
Usage: build.sh <component> [output-dir]

Builds a pinned upstream release in a debian:trixie container, applies every
config/sway/<component>-*.patch, and stages the result in
<output-dir>/<component>-<version>/ with BUILDINFO, SHA256SUMS and install.sh.
The default output directory is ~/projects/sway-migration/staged.

The build fails if a patch does not apply, if a patch is not registered in this
script, or if a registered patch left no trace in the built binary.

Components:
  swaync    SwayNotificationCenter
EOF
}

die() {
    echo "build.sh: $*" >&2
    exit 1
}

# Each component sets version, packages, binary (where the markers are looked
# for) and markers. markers maps every patch to a string only that patch puts in
# the binary.
declare -A markers

component_swaync() {
    version=0.11.0
    binary=root/usr/local/bin/swaync
    packages=(
        valac meson scdoc sassc gettext libgirepository1.0-dev wayland-protocols
        libgtk-3-dev libgtk-layer-shell-dev libgranite-dev libhandy-1-dev
        libjson-glib-dev libgee-0.8-dev libpulse-dev libwayland-dev
    )
    markers=(
        [swaync-system-stats]=system-stats
        [swaync-cc-fade]=cc_is_open
        [swaync-cc-per-output]=layer-shell-cover-other-outputs
    )
}

build_swaync() {
    fetch src https://github.com/ErikReider/SwayNotificationCenter.git \
        4ac4cea53bda33b753c5c0883ab06e53035a682f
    apply_patches src
    meson setup build src --prefix=/usr/local --buildtype=debugoptimized \
        -Dman-pages=false
    ninja -C build -j4
    install -Dm0755 -t "$stage/root/usr/local/bin" build/src/swaync build/src/swaync-client
}

fetch() {
    local dir=$1 url=$2 commit=$3
    git init -q "$dir"
    git -C "$dir" fetch -q --depth 1 "$url" "$commit"
    git -C "$dir" -c advice.detachedHead=false checkout -q "$commit"
    echo "source $url $commit" >>"$stage/BUILDINFO"
}

apply_patches() {
    local dir=$1 patch name
    for patch in /repo/config/sway/"$component"-*.patch; do
        name=$(basename "$patch" .patch)
        [[ -v "markers[$name]" ]] || die "$name.patch has no entry in markers"
        echo "applying $name"
        patch -d "$dir" -p1 -F0 --forward --no-backup-if-mismatch <"$patch" ||
            die "$name.patch does not apply to $component $version"
        echo "patch $(sha256sum "$patch" | cut -d' ' -f1) $name.patch" >>"$stage/BUILDINFO"
    done
    SOURCE_DATE_EPOCH=$(git -C "$dir" log -1 --format=%ct)
    export SOURCE_DATE_EPOCH
}

verify_markers() {
    local name
    for name in "${!markers[@]}"; do
        grep -qaF -- "${markers[$name]}" "$stage/$binary" ||
            die "$name: '${markers[$name]}' is not in $binary"
        echo "marker ok: $name"
    done
}

in_container() {
    stage=/out
    cd "$(mktemp -d)"
    "build_$component"
    verify_markers
    if ldd "$stage/$binary" | grep 'not found'; then
        die "$binary has unresolved libraries"
    fi
    dpkg-query -W -f 'package ${Package} ${Version}\n' >>"$stage/BUILDINFO"
}

on_host() {
    local output=${1:-$HOME/projects/sway-migration/staged}
    local repo image target sums
    repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
    image=sway-build-$component
    target=$output/$component-$version
    [[ ! -e $target ]] || die "$target already exists, move it away first"

    docker build -t "$image" - <<EOF
FROM debian:trixie
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git patch build-essential ${packages[*]}
WORKDIR /work
EOF

    mkdir -p "$output"
    tmp=$(mktemp -d "$output/.$component-XXXXXX")
    trap 'rm -rf "$tmp"' EXIT
    chmod 0755 "$tmp"
    docker image inspect -f 'image debian:trixie {{.Id}}' debian:trixie >"$tmp/BUILDINFO"

    docker run --rm --name "$image" --cpus 6 --memory 7g \
        --user "$(id -u):$(id -g)" -e HOME=/tmp \
        -v "$repo/scripts/sway:/repo/scripts/sway:ro" \
        -v "$repo/config/sway:/repo/config/sway:ro" \
        -v "$tmp:/out" \
        "$image" bash /repo/scripts/sway/build.sh --in-container "$component"

    install -m0755 "$repo/scripts/sway/install.sh" "$tmp/install.sh"
    sums=$(cd "$tmp" && find . -type f -print0 | sort -z | xargs -0 sha256sum)
    echo "$sums" >"$tmp/SHA256SUMS"
    mv "$tmp" "$target"
    trap - EXIT
    echo "staged: $target"
    echo "review it, then run: $target/install.sh"
}

case ${1:-} in
-h | --help)
    usage
    exit 0
    ;;
"")
    usage >&2
    exit 2
    ;;
esac

mode=on_host
if [[ $1 == --in-container ]]; then
    mode=in_container
    shift
fi
component=$1
shift
declare -F "component_$component" >/dev/null || die "unknown component: $component (see --help)"
"component_$component"
"$mode" "$@"
