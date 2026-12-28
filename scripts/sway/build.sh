#!/usr/bin/env bash
# Build one locally patched desktop component in Docker and stage it.
# Nothing is installed: the staged directory carries an install.sh for that.
set -euo pipefail

usage() {
    cat <<'EOF'
Usage: build.sh <component> [output-dir]

Builds a pinned upstream release in a debian:trixie container, applies every
config/sway/<component>-*.patch, and stages the result in
<output-dir>/<component>-<version>/ with BUILDINFO, SHA256SUMS, SYMLINKS and
install.sh.
The default output directory is ~/projects/sway-migration/staged.

The build fails if a patch does not apply, if a patch is not registered in this
script, or if a registered patch left no trace in the built binary.

Components:
  swaync    SwayNotificationCenter
  swayfx    SwayFX with its own wlroots, scenefx and libraries, for /opt/swayfx
  waybar    Waybar
  xdg-desktop-portal-luminous
            RemoteDesktop portal backend, for ~/.local/libexec
EOF
}

die() {
    echo "build.sh: $*" >&2
    exit 1
}

# Each component sets version, packages, binary (where the markers are looked
# for) and markers. markers maps every patch to a string only that patch puts in
# the binary, or to nothing when it adds no string. rust names a toolchain image
# for components that need a newer one than trixie has.
declare -A markers
rust=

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

component_swayfx() {
    version=0.6.2
    binary=root/opt/swayfx/bin/sway
    packages=(
        meson cmake pkgconf bison scdoc hwdata glslang-tools xwayland python3
        libcairo2-dev libdrm-dev libegl-dev libevdev-dev libexpat1-dev libffi-dev
        libgbm-dev libgdk-pixbuf-2.0-dev libgles-dev libinput-dev libjson-c-dev
        liblcms2-dev libliftoff-dev libpango1.0-dev libpcre2-dev libseat-dev
        libsystemd-dev libudev-dev libvulkan-dev libwayland-dev libxcb-composite0-dev
        libxcb-dri3-dev libxcb-errors-dev libxcb-ewmh-dev libxcb-icccm4-dev
        libxcb-present-dev libxcb-render0-dev libxcb-render-util0-dev
        libxcb-res0-dev libxcb-shm0-dev libxcb-xfixes0-dev libxcb-xinput-dev
        libxml2-dev
    )
    markers=(
        [swayfx-lock-layer-focus]=""
        [swayfx-lock-xwayland-keyboard]=""
    )
}

build_swayfx() {
    local prefix=/opt/swayfx option
    local fdo=https://gitlab.freedesktop.org
    fetch src https://github.com/wlrfx/swayfx.git \
        15f4b26dea79d3c294383b4f17ec8d84629e00a4
    fetch src/subprojects/scenefx https://github.com/wlrfx/scenefx.git \
        37ccd723bef49e6891156ffafce8f549f01446cc
    fetch src/subprojects/wlroots $fdo/wlroots/wlroots.git \
        4748d7d6088bf598e8f0858f128b9d2c99f3f6e0
    # trixie's versions of these are older than wlroots 0.20 accepts.
    fetch src/subprojects/libdrm $fdo/mesa/drm.git \
        e984d448b8b17aab853369e6c203e53719f46de1
    fetch src/subprojects/wayland $fdo/wayland/wayland.git \
        87cc8a8728a923fc57938faa81ba0e74f34ecdc7
    fetch src/subprojects/wayland-protocols $fdo/wayland/wayland-protocols.git \
        3eab2dccf4bfdd85c16d312a6c8c8fbc2a6e73a8
    fetch src/subprojects/libdisplay-info $fdo/emersion/libdisplay-info.git \
        c67a3e9bedb05ab61c7443704a1a107e76254595
    fetch src/subprojects/pixman $fdo/pixman/pixman.git \
        9cc163c9da0fb4da430641715313d95a6ec466d9
    fetch src/subprojects/libxkbcommon https://github.com/xkbcommon/libxkbcommon.git \
        0d62b9dd1598fae61c7432501ee038446a4f9cf8
    apply_patches src

    local options=(
        "--prefix=$prefix" --buildtype=debugoptimized
        "--force-fallback-for=libdrm,wayland,wayland-protocols,libdisplay-info,pixman,libxkbcommon"
        -Dtray=enabled -Dgdk-pixbuf=enabled -Dman-pages=enabled
        -Dsd-bus-provider=libsystemd
        -Dwlroots:xwayland=enabled -Dwlroots:xcb-errors=enabled
        -Dwlroots:session=enabled -Dwlroots:color-management=enabled
        -Dwlroots:libliftoff=enabled "-Dwlroots:backends=drm,libinput,x11"
        "-Dwlroots:renderers=gles2,vulkan" "-Dwlroots:allocators=gbm,udmabuf"
        -Dpixman:tests=disabled -Dpixman:demos=disabled
    )
    # wlroots asks for these to be off, but meson ignores auto_features on a
    # subproject, and the Intel one does not compile with GCC 14.
    for option in intel radeon amdgpu nouveau vmwgfx omap exynos tegra vc4 \
        etnaviv cairo-tests man-pages valgrind; do
        options+=("-Dlibdrm:$option=disabled")
    done
    # The releases are fixed but trixie's headers move: an expat update that
    # deprecated a function is enough to break wayland with -Werror.
    options+=(-Dwerror=false)
    for option in scenefx wlroots wayland libdisplay-info; do
        options+=("-D$option:werror=false")
    done
    # RUNPATH, not LD_LIBRARY_PATH: every program sway starts would inherit the
    # variable and load these libraries in place of the system's.
    LDFLAGS=-Wl,-rpath,$prefix/lib/x86_64-linux-gnu \
        meson setup build src "${options[@]}"
    ninja -C build -j4
    DESTDIR=$stage/root ninja -C build install
    install -m0755 /repo/config/sway/swayfx-session "$stage/root$prefix/bin/"
    install -Dm0644 -t "$stage/root/usr/share/wayland-sessions" /repo/config/sway/swayfx.desktop
}

component_waybar() {
    version=0.16.0
    binary=root/usr/local/bin/waybar
    packages=(
        meson cmake pkgconf libdbusmenu-gtk3-dev libevdev-dev
        libfmt-dev libgtk-layer-shell-dev libgtkmm-3.0-dev libinput-dev
        libjsoncpp-dev libnl-3-dev libnl-genl-3-dev libpipewire-0.3-dev
        libplayerctl-dev libpulse-dev libsigc++-2.0-dev libspdlog-dev
        libudev-dev libupower-glib-dev libwayland-dev libxkbregistry-dev
        wayland-protocols
    )
    markers=(
        [waybar-onclick-output]=setBarOutputName
    )
}

build_waybar() {
    local options feature
    fetch src https://github.com/Alexays/Waybar.git \
        1b6b8026a20a1c12a0a97c3c017631c0324b9991
    apply_patches src
    # trixie's wayland-protocols has no ext-background-effect. Only the XML
    # files are used, at build time.
    fetch protocols https://gitlab.freedesktop.org/wayland/wayland-protocols.git \
        3eab2dccf4bfdd85c16d312a6c8c8fbc2a6e73a8
    meson setup protocols-build protocols --prefix="$PWD/protocols-prefix" -Dtests=false
    ninja -C protocols-build install
    export PKG_CONFIG_PATH=$PWD/protocols-prefix/share/pkgconfig
    # Every feature is named, so a library missing from the image stops the
    # build instead of quietly dropping the module that needs it.
    options=(--prefix=/usr/local --buildtype=release -Dauto_features=disabled)
    for feature in libinput libnl libudev libevdev pulseaudio upower_glib pipewire \
        mpris dbusmenu-gtk rfkill logind; do
        options+=("-D$feature=enabled")
    done
    meson setup build src "${options[@]}"
    ninja -C build -j4
    install -Dm0755 -t "$stage/root/usr/local/bin" build/waybar
}

component_xdg-desktop-portal-luminous() {
    version=0.1.22
    binary=home/.local/libexec/xdg-desktop-portal-luminous
    rust=rust:1.98.0-slim-trixie
    packages=(
        clang pkgconf libdrm-dev libegl-dev libgbm-dev libpango1.0-dev
        libpipewire-0.3-dev libwayland-dev libxkbcommon-dev
    )
    markers=([xdg-desktop-portal-luminous-input-only-layout]="No outputs available")
}

build_xdg-desktop-portal-luminous() {
    fetch src https://github.com/waycrate/xdg-desktop-portal-luminous.git \
        fc62470c002e9bd620f2f67bcce9376b5a267bb2
    apply_patches src
    cargo build --manifest-path src/Cargo.toml --release --locked -j4
    install -Dm0755 -t "$stage/home/.local/libexec" \
        src/target/release/xdg-desktop-portal-luminous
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
        if [[ -z ${markers[$name]} ]]; then
            echo "no marker: $name (applied, but it adds no string to look for)"
            continue
        fi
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
    if LD_LIBRARY_PATH=$stage/root/opt/swayfx/lib/x86_64-linux-gnu ldd "$stage/$binary" |
        grep 'not found'; then
        die "$binary has unresolved libraries"
    fi
    dpkg-query -W -f 'package ${Package} ${Version}\n' >>"$stage/BUILDINFO"
}

on_host() {
    local output repo image target sums
    output=$(realpath -ms "${1:-$HOME/projects/sway-migration/staged}")
    repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
    image=sway-build-$component
    target=$output/$component-$version
    [[ ! -e $target ]] || die "$target already exists, move it away first"

    # BuildKit keeps a FROM image to itself, and BUILDINFO records its id.
    docker pull -q debian:trixie
    [[ -z $rust ]] || docker pull -q "$rust"
    docker build -t "$image" - <<EOF
FROM debian:trixie
${rust:+COPY --from=$rust /usr/local/rustup /usr/local/rustup
COPY --from=$rust /usr/local/cargo/bin /usr/local/cargo/bin
ENV RUSTUP_HOME=/usr/local/rustup PATH=/usr/local/cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin}
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git patch build-essential ${packages[*]}
WORKDIR /work
EOF

    mkdir -p "$output"
    tmp=$(mktemp -d "$output/.$component-XXXXXX")
    trap 'for ((i = 0; i < 100; i++)); do
            [[ ! -s $tmp/cid ]] && kill -0 "${!:-}" 2>/dev/null || break
            sleep 0.1
        done
        if [[ -s $tmp/cid ]]; then
            docker rm -f "$(<"$tmp/cid")" >/dev/null 2>&1 || true
        else
            kill "${!:-}" 2>/dev/null || true
        fi
        rm -rf "$tmp"' EXIT
    chmod 0755 "$tmp"
    docker image inspect -f 'image debian:trixie {{.Id}}' debian:trixie >"$tmp/BUILDINFO"
    [[ -z $rust ]] || docker image inspect -f "image $rust {{.Id}}" "$rust" >>"$tmp/BUILDINFO"

    # In the background because docker run does not stop on Ctrl-C, and wait does.
    # The trap removes the container by id, not by name: the name may belong to a
    # build that was already running. setsid keeps Ctrl-C from the client, which
    # has to live until it has written the id.
    setsid docker run --rm --name "$image" --cidfile "$tmp/cid" --cpus 6 --memory 7g \
        --user "$(id -u):$(id -g)" -e HOME=/tmp \
        -v "$repo/scripts/sway:/repo/scripts/sway:ro" \
        -v "$repo/config/sway:/repo/config/sway:ro" \
        -v "$tmp:/out" \
        "$image" bash /repo/scripts/sway/build.sh --in-container "$component" &
    wait $!
    rm "$tmp/cid"

    install -m0755 "$repo/scripts/sway/install.sh" "$tmp/install.sh"
    (cd "$tmp" && find . -type l -printf '%p -> %l\n' | LC_ALL=C sort >SYMLINKS)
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
