#!/usr/bin/env bash
set -euo pipefail

# Suppress noisy warnings on minimal systems (fixed once packages are installed)
export DEBIAN_FRONTEND=noninteractive
export PERL_BADLANG=0
export LC_ALL=C

# ── Colors & symbols ─────────────────────────────────────────────
# ASCII-only markers on purpose: this runs on a fresh distro before any
# Nerd/patched fonts are installed, so Unicode glyphs would render as tofu.
_BOLD='\033[1m'  _DIM='\033[2m'  _RESET='\033[0m'
_BLUE='\033[34m' _GREEN='\033[32m' _YELLOW='\033[33m'
_RED='\033[31m'  _CYAN='\033[36m'

info()   { printf "${_BLUE}${_BOLD}  [>]${_RESET} %s\n" "$*"; }
ok()     { printf "${_GREEN}${_BOLD}  [+]${_RESET} %s\n" "$*"; }
warn()   { printf "${_YELLOW}${_BOLD}  [!]${_RESET} %s\n" "$*" >&2; }
err()    { printf "${_RED}${_BOLD}  [x]${_RESET} %s\n" "$*" >&2; }
die()    { err "$@"; exit 1; }
header() {
    local label="== $* =="
    local width=60
    local pad=$(( width - ${#label} ))
    (( pad < 0 )) && pad=0
    local trail=""
    for (( i=0; i<pad; i++ )); do trail+="="; done
    printf "\n${_BOLD}${_CYAN}%s%s${_RESET}\n\n" "$label" "$trail"
}
step() { printf "${_DIM}  [*]${_RESET} %s\n" "$*"; }

# ── Spinner for long-running commands ────────────────────────────
_spin_pid=""
_spin_frames=('|' '/' '-' "\\")
_spin_count=${#_spin_frames[@]}
trap 'spin_stop' EXIT

spin_start() {
    local msg="$1"
    (
        local i=0
        while true; do
            printf "\r${_CYAN}${_BOLD}  %s${_RESET} %s" "${_spin_frames[$((i % _spin_count))]}" "$msg"
            i=$((i + 1))
            sleep 0.1
        done
    ) &
    _spin_pid=$!
}

spin_stop() {
    if [[ -n "$_spin_pid" ]]; then
        kill "$_spin_pid" 2>/dev/null
        wait "$_spin_pid" 2>/dev/null || true
        _spin_pid=""
        printf "\r\033[K"
    fi
}

# ── Helpers ──────────────────────────────────────────────────────
is_wsl() { [[ -f /proc/sys/fs/binfmt_misc/WSLInterop ]] || grep -qi microsoft /proc/version 2>/dev/null; }

run_hook() {
    local label="$1" path="$2"
    [[ -z "$path" ]] && return 0

    if [[ ! -f "$path" ]]; then
        die "${label}: file not found: ${path}"
    fi
    if [[ ! -x "$path" ]]; then
        chmod +x "$path"
    fi

    header "Running ${label}: $(basename "$path")"
    if "$path"; then
        ok "${label} completed"
    else
        die "${label} failed (exit $?): ${path}"
    fi
}

# ── Phase: Root Setup ────────────────────────────────────────────
setup_root() {
    local username="${1:?usage: setup-root <username>}"

    header "Updating system packages"
    spin_start "Updating package lists..."
    apt-get update -y > /dev/null 2>&1
    spin_stop
    ok "Package lists updated"

    spin_start "Upgrading installed packages..."
    apt-get full-upgrade -y > /dev/null 2>&1
    spin_stop
    ok "System packages upgraded"

    header "Installing base packages"
    spin_start "Installing debconf prerequisites..."
    apt-get install -y dialog perl > /dev/null 2>&1
    spin_stop
    ok "debconf ready"

    spin_start "Installing core packages (this may take a few minutes)..."
    apt-get install -y \
        sudo vim nano curl wget git make \
        build-essential cmake ninja-build gettext \
        golang python3 python3-pip python3-venv pipx \
        zsh htop rsync locales ca-certificates openssl gnupg \
        iputils-ping dnsutils traceroute net-tools \
        dbus-x11 gdebi-core unzip tar jq lsb-release \
        > /dev/null 2>&1
    spin_stop
    ok "Core packages installed"

    header "Creating user: ${username}"
    if id "$username" &>/dev/null; then
        ok "User ${username} already exists"
    else
        useradd -m -s /bin/bash "$username"
        ok "Created user ${username}"
    fi

    # Ensure user is in sudo group
    usermod -aG sudo "$username"
    ok "Added ${username} to sudo group"

    grant_bootstrap_sudo "$username"

    if is_wsl; then
        header "Writing /etc/wsl.conf"
        cat > /etc/wsl.conf <<WSLCONF
[boot]
systemd=true

[automount]
enabled=true
root=/mnt/
options="metadata,umask=22,fmask=11"
mountFsTab=true

[network]
generateHosts=true
generateResolvConf=true

[interop]
enabled=true
appendWindowsPath=true

[user]
default=${username}

[time]
useWindowsTimezone=true
WSLCONF
        ok "/etc/wsl.conf written (default user: ${username})"
    else
        info "Not running in WSL - skipping wsl.conf"
    fi

    header "Configuring locale"
    local gen_path="/etc/locale.gen"
    local target_locale="en_US.UTF-8"
    if grep -q "^# *${target_locale}" "$gen_path" 2>/dev/null; then
        sed -i "s/^# *${target_locale}/${target_locale}/" "$gen_path"
    elif ! grep -q "^${target_locale}" "$gen_path" 2>/dev/null; then
        echo "${target_locale} UTF-8" >> "$gen_path"
    fi
    locale-gen > /dev/null 2>&1
    update-locale LANG="${target_locale}" LC_ALL="${target_locale}" 2>/dev/null
    ok "Locale set to ${target_locale}"

    ok "Root setup complete"
}

# ── Phase: Build Neovim ──────────────────────────────────────────
# The bootstrap's sudo access comes from a temporary NOPASSWD drop-in rather
# than a known password, so the account never has a password anyone else
# chose. finish_bootstrap removes it.
bootstrap_sudoers=/etc/sudoers.d/90-dfinstall-bootstrap

grant_bootstrap_sudo() {
    local username="$1" tmp
    tmp="$(mktemp)"
    printf '%s ALL=(ALL:ALL) NOPASSWD: ALL\n' "$username" > "$tmp"
    visudo -cqf "$tmp" || { rm -f "$tmp"; die "generated sudoers drop-in failed validation"; }
    install -m 0440 -o root -g root "$tmp" "$bootstrap_sudoers"
    rm -f "$tmp"
    ok "Temporary passwordless sudo for ${username} (removed when setup finishes)"
}

# finish_bootstrap revokes the bootstrap's sudo grant and, if the account has
# no usable password yet, has the user choose one. Never touches an account
# that already has a password.
finish_bootstrap() {
    local username="$1"
    rm -f "$bootstrap_sudoers"
    ok "Removed temporary passwordless sudo"

    id "$username" &>/dev/null || return 0
    [[ "$(passwd -S "$username" | awk '{print $2}')" == "P" ]] && return 0

    if [[ -t 0 ]]; then
        header "Set a password for ${username}"
        info "Used for sudo. Nothing else knows it."
        until passwd "$username"; do warn "Try again"; done
    else
        # No terminal to prompt on: fall back to a known password, expired so
        # the first sudo forces a change.
        echo "${username}:root" | chpasswd
        passwd -e "$username" >/dev/null
        warn "Password for ${username} is 'root' and must be changed on first use"
    fi
}

build_neovim() {
    header "Building Neovim from source"

    if command -v nvim &>/dev/null; then
        local current
        current="$(nvim --version | head -1)"
        warn "Neovim already installed: ${current}"
        info "Rebuilding from source..."
    fi

    local build_dir="/tmp/neovim-build"
    rm -rf "$build_dir"

    spin_start "Cloning neovim repository..."
    git clone --depth 1 https://github.com/neovim/neovim.git "$build_dir" > /dev/null 2>&1
    spin_stop
    ok "Repository cloned"

    cd "$build_dir"
    spin_start "Building neovim (this may take a few minutes)..."
    make -j"$(nproc)" CMAKE_BUILD_TYPE=RelWithDebInfo > /dev/null 2>&1
    spin_stop
    ok "Build complete"

    spin_start "Installing neovim..."
    make install > /dev/null 2>&1
    spin_stop

    rm -rf "$build_dir"

    local version
    version="$(nvim --version | head -1)"
    ok "Neovim installed: ${version}"
}

# ── Phase: Install Ghostty ───────────────────────────────────────
install_ghostty() {
    header "Installing Ghostty (latest .deb release)"

    local api_url="https://api.github.com/repos/dariogriffo/ghostty-debian/releases"
    local arch codename
    arch="$(dpkg --print-architecture)"
    codename="$(. /etc/os-release && echo "${VERSION_CODENAME:-bookworm}")"

    step "Detecting distro: ${codename} (${arch})"
    step "Fetching releases..."
    local releases_json
    releases_json="$(curl -sL "$api_url")"

    # Search all releases (not just latest) for a .deb matching our codename +
    # arch. The -dbgsym packages match both and are listed first; they only
    # carry debug symbols for the real package.
    local deb_url digest
    read -r deb_url digest < <(echo "$releases_json" | jq -r \
        --arg codename "$codename" \
        --arg arch "$arch" \
        '[ .[] | .assets[] |
           select(.name | endswith(".deb")) |
           select(.name | test("-dbg(sym)?_") | not) |
           select(.name | contains($codename)) |
           select(.name | contains($arch))
         ] | first | "\(.browser_download_url // "") \(.digest // "")"')

    if [[ -z "$deb_url" ]]; then
        die "No Ghostty .deb found for ${codename}/${arch}. Check https://github.com/dariogriffo/ghostty-debian/releases"
    fi
    [[ "$digest" == sha256:* ]] || die "$(basename "$deb_url") has no published sha256 digest; refusing to install it as root"

    local tmp_dir deb_file
    tmp_dir="$(mktemp -d)"
    deb_file="${tmp_dir}/$(basename "$deb_url")"
    step "Downloading: $(basename "$deb_url")..."
    curl -fsSL -o "$deb_file" "$deb_url"
    echo "${digest#sha256:}  ${deb_file}" | sha256sum -c --quiet - \
        || { rm -rf "$tmp_dir"; die "sha256 mismatch for $(basename "$deb_url")"; }

    step "Installing..."
    gdebi -n "$deb_file"
    rm -rf "$tmp_dir"

    ok "Ghostty installed"
}

# ── Phase: Install Dotfiles ──────────────────────────────────────
# The apt repository the release pipeline publishes. DFINSTALL_APT_URL points
# at a mirror of it instead (a Nexus apt proxy, say).
apt_url="${DFINSTALL_APT_URL:-https://sresarehumantoo.github.io/dotfiles/apt}"
apt_keyring=/etc/apt/keyrings/dfinstall.gpg
apt_list=/etc/apt/sources.list.d/dfinstall.list

# install_release installs dfinstall from the apt repository. On any failure it
# removes the source again, so an unreachable repository cannot break later
# apt runs, and returns non-zero for the caller to build from source.
install_release() {
    header "Installing dfinstall from ${apt_url}"
    if grep -q 'install ok installed' < <(dpkg-query -W -f='${Status}' dfinstall 2>/dev/null); then
        ok "Already installed: $(dfinstall --version)"
        return 0
    fi
    local key
    key="$(mktemp)"
    if curl -fsSL --max-time 60 -o "$key" "${apt_url}/dfinstall-archive-keyring.gpg" &&
        sudo install -D -m 0644 "$key" "$apt_keyring" &&
        echo "deb [signed-by=${apt_keyring}] ${apt_url} stable main" | sudo tee "$apt_list" >/dev/null &&
        sudo apt-get update -o Dir::Etc::sourcelist="$apt_list" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0 >/dev/null 2>&1 &&
        sudo apt-get install -y dfinstall >/dev/null 2>&1; then
        rm -f "$key"
        ok "$(dfinstall --version)"
        return 0
    fi
    rm -f "$key"
    sudo rm -f "$apt_list" "$apt_keyring"
    warn "Could not install dfinstall from ${apt_url}; building it from source instead"
    return 1
}

# install-dotfiles [branch] [source_dir] [--from-source] [--clone]
#
# Installs the released dfinstall when the branch is main, since a release is
# cut from main, and links the configs the package ships: no clone, no git.
# Another branch's configs may need code no release has yet, so it is built
# from a clone instead, as it is with --from-source or when the release cannot
# be installed. --clone, or a source_dir, keeps a clone with the release.
install_dotfiles() {
    local from_source=false clone=false args=() a
    for a in "$@"; do
        case "$a" in
            --from-source) from_source=true ;;
            --clone) clone=true ;;
            *) args+=("$a") ;;
        esac
    done
    local branch="${args[0]:-main}"
    local source_dir="${args[1]:-}"
    local dfinstall=./bin/dfinstall

    if [[ "$from_source" != true && "$branch" == main ]] && install_release; then
        dfinstall=dfinstall
    else
        from_source=true
    fi

    if [[ "$from_source" != true && "$clone" != true && -z "$source_dir" ]]; then
        header "Setting up dotfiles"
        "$dfinstall" init
        header "Running dfinstall install all"
        "$dfinstall" install all
        return
    fi

    header "Setting up dotfiles"

    local target="$HOME/dotfiles"

    if [[ -n "$source_dir" && -d "$source_dir/.git" ]]; then
        # Copy from Windows-side clone already placed inside WSL
        if [[ "$source_dir" != "$target" ]]; then
            info "Copying dotfiles from ${source_dir}..."
            rm -rf "$target"
            cp -a "$source_dir" "$target"
        fi
        cd "$target"
        git checkout "$branch" 2>/dev/null || true
    elif [[ -d "$target/.git" ]]; then
        info "Dotfiles already present at ${target}"
        cd "$target"
        git fetch origin
        git checkout "$branch"
        git pull origin "$branch" || true
    else
        step "Cloning dotfiles repository..."
        rm -rf "$target"
        git clone https://github.com/sresarehumantoo/dotfiles.git "$target"
        cd "$target"
        git checkout "$branch"
    fi

    if [[ "$from_source" == true ]]; then
        step "Building dfinstall..."
        make build
        ok "Dotfiles built at ${target}"
    else
        "$dfinstall" init --dir "$target"
    fi

    header "Running dfinstall install all"
    "$dfinstall" install all
}

# ── Phase: Install corporate CA certificate ──────────────────────
install_cert() {
    local src="${1:?usage: install-cert <path>}"

    header "Installing corporate CA certificate"
    [[ -f "$src" ]] || die "certificate not found: ${src}"

    # update-ca-certificates lives in the ca-certificates package; make sure
    # it (and openssl, for DER conversion) is present even if run standalone.
    if ! command -v update-ca-certificates >/dev/null 2>&1; then
        spin_start "Installing ca-certificates..."
        apt-get install -y ca-certificates openssl > /dev/null 2>&1
        spin_stop
    fi

    local dest="/usr/local/share/ca-certificates/corp-ca.crt"

    # The trust store wants PEM with a .crt extension. Accept a DER cert too and
    # convert it; anything else is a bad file we should stop on, not silently
    # trust.
    if grep -q 'BEGIN CERTIFICATE' "$src" 2>/dev/null; then
        cp "$src" "$dest"
        step "Installed PEM certificate"
    elif command -v openssl >/dev/null 2>&1 && openssl x509 -inform DER -in "$src" -out "$dest" 2>/dev/null; then
        step "Converted DER certificate to PEM"
    else
        die "not a valid PEM or DER certificate: ${src}"
    fi

    chmod 0644 "$dest"

    spin_start "Running update-ca-certificates..."
    update-ca-certificates > /dev/null 2>&1
    spin_stop
    ok "Corporate CA trusted (${dest})"
}

# ── Phase: TLS connectivity check ────────────────────────────────
# Detects the classic corporate-proxy failure: apt succeeds (internal mirror,
# or a CA already baked into the base image) while a direct HTTPS fetch fails
# to verify because a TLS-inspecting proxy re-signs certificates.
#
# Exit codes are consumed by the PowerShell wrapper:
#   0  HTTPS verified
#   2  certificate verification failed (needs the corporate root CA)
#   1  some other network failure (offline, DNS, timeout)
check_tls() {
    header "Checking HTTPS connectivity"

    local probe_url="https://raw.githubusercontent.com/sresarehumantoo/dotfiles/HEAD/README.md"
    local errfile="/tmp/tls-check.err"

    if curl -sSf --max-time 20 -o /dev/null "$probe_url" 2>"$errfile"; then
        ok "HTTPS OK - certificate chain is trusted"
        rm -f "$errfile"
        return 0
    fi

    # curl exit 60 == "peer certificate cannot be authenticated". Match on the
    # message too, since git/wget phrase the same failure differently.
    if grep -qiE 'certificate|SSL certificate problem|self.signed|unable to get local issuer|exit status 60' "$errfile"; then
        err "HTTPS certificate verification FAILED while apt works."
        warn "This is the signature of a TLS-inspecting corporate proxy."
        warn "Supply the corporate root CA and re-run:"
        warn "  install-cert <path-to-corp-root-ca.crt>   (or -CorpCert on wsl-bootstrap.ps1)"
        rm -f "$errfile"
        return 2
    fi

    warn "HTTPS check failed, but not with a certificate error (offline / DNS / timeout?):"
    warn "$(head -1 "$errfile" 2>/dev/null)"
    rm -f "$errfile"
    return 1
}

# ── Full standalone setup ────────────────────────────────────────
setup() {
    local username="" branch="main" from_source="" clone=""
    local do_neovim=true do_ghostty=true do_dotfiles=true
    local pre_hook="" post_hook="" corp_cert=""

    while [[ $# -gt 0 ]]; do
        case "$1" in
            --username)      username="$2"; shift 2 ;;
            --branch)        branch="$2"; shift 2 ;;
            --skip-neovim)   do_neovim=false; shift ;;
            --skip-ghostty)  do_ghostty=false; shift ;;
            --skip-dotfiles) do_dotfiles=false; shift ;;
            --from-source)   from_source=--from-source; shift ;;
            --clone)         clone=--clone; shift ;;
            --pre-hook)      pre_hook="$2"; shift 2 ;;
            --post-hook)     post_hook="$2"; shift 2 ;;
            --corp-cert)     corp_cert="$2"; shift 2 ;;
            *) die "Unknown option: $1" ;;
        esac
    done

    # Prompt for username if not provided
    if [[ -z "$username" ]]; then
        if [[ "$(id -u)" -eq 0 ]]; then
            printf "${_YELLOW}${_BOLD}  ? ${_RESET}%s " "Linux username to create:"
            read -r username
            [[ -z "$username" ]] && die "Username required"
        else
            username="$(whoami)"
            info "Running as ${username}"
        fi
    fi

    # Root setup (needs root)
    if [[ "$(id -u)" -eq 0 ]]; then
        # A global: the trap runs after setup's locals are gone.
        bootstrap_user="$username"
        trap 'spin_stop; finish_bootstrap "$bootstrap_user"' EXIT
        setup_root "$username"
    else
        info "Not running as root - skipping system setup"
        info "Run as root first for full setup: sudo $0 setup --username $username"
    fi

    # Install the corporate CA (if supplied) and verify HTTPS BEFORE any
    # network phase, so hooks and builds all inherit the trust.
    if [[ "$(id -u)" -eq 0 ]]; then
        [[ -n "$corp_cert" ]] && install_cert "$corp_cert"

        local needs_net=false
        [[ "$do_neovim" == true || "$do_ghostty" == true || "$do_dotfiles" == true ]] && needs_net=true
        [[ -n "$pre_hook" || -n "$post_hook" ]] && needs_net=true
        if [[ "$needs_net" == true ]]; then
            check_tls || {
                local rc=$?
                (( rc == 2 )) && die "Aborting: install the corporate root CA first (--corp-cert <path>)."
            }
        fi
    fi

    # Run pre-hook (e.g. proxy setup, custom repos)
    run_hook "pre-hook" "$pre_hook"

    # These can run as root
    if [[ "$(id -u)" -eq 0 ]]; then
        [[ "$do_neovim" == true ]] && build_neovim
        [[ "$do_ghostty" == true ]] && install_ghostty
    fi

    # Dotfiles should run as the target user
    if [[ "$do_dotfiles" == true ]]; then
        if [[ "$(id -u)" -eq 0 ]]; then
            info "Switching to ${username} for dotfiles install..."
            su - "$username" -c "$(readlink -f "$0") install-dotfiles '$branch' '' $from_source $clone"
        else
            install_dotfiles "$branch" "" ${from_source:+"$from_source"} ${clone:+"$clone"}
        fi
    fi

    # Run post-hook (e.g. custom config, additional tools)
    run_hook "post-hook" "$post_hook"

    header "Done"
    ok "Setup complete"
    info "Open a new terminal or run: exec zsh"
}

show_help() {
    cat <<'HELP'
Usage: wsl-setup.sh <command> [options]

Commands:
  setup               Full interactive setup (standalone mode)
  setup-root <user>   System packages, user creation, locale, wsl.conf
  install-cert <path> Install a corporate root CA into the system trust store
  check-tls           Probe HTTPS; exit 2 if a corp CA is needed, 1 on other failure
  build-neovim        Build and install Neovim from source
  install-ghostty     Install latest Ghostty .deb for this distro
  install-dotfiles [branch] [source_dir] [--from-source] [--clone]
                      Install dfinstall (the release on main, else built from
                      a clone), set up the dotfiles (the configs the package
                      ships, or a clone), run dfinstall install all
  finish-bootstrap <user>
                      Revoke bootstrap sudo; set a password if the user has none

Setup options:
  --username <name>   Linux username (prompted if omitted)
  --branch <branch>   Dotfiles branch (default: main; any other branch clones
                      it and builds dfinstall from source)
  --from-source       Clone, and build dfinstall from the clone even on main
  --clone             Keep the dotfiles in a git clone at ~/dotfiles rather
                      than use the configs the package ships
  --skip-neovim       Skip building Neovim
  --skip-ghostty      Skip installing Ghostty
  --skip-dotfiles     Skip the dotfiles install
  --pre-hook <path>   Script to run after root setup (e.g. proxy/repo config)
  --post-hook <path>  Script to run after dotfiles install (e.g. extra tools)
  --corp-cert <path>  Corporate root CA (PEM or DER); trusted before network phases

Environment:
  DFINSTALL_APT_URL   Install dfinstall from this mirror of the apt repository

Examples:
  sudo ./wsl-setup.sh setup --username owen
  sudo ./wsl-setup.sh setup --skip-dotfiles --skip-ghostty
  sudo ./wsl-setup.sh setup --username owen --pre-hook ./setup-proxy.sh
  sudo ./wsl-setup.sh setup --username owen --corp-cert ./corp-root-ca.crt
  ./wsl-setup.sh install-dotfiles main
HELP
}

# ── Dispatch ─────────────────────────────────────────────────────
case "${1:-}" in
    setup)            shift; setup "$@" ;;
    setup-root)       shift; setup_root "$@" ;;
    install-cert)     shift; install_cert "$@" ;;
    check-tls)        check_tls ;;
    build-neovim)     build_neovim ;;
    install-ghostty)  install_ghostty ;;
    install-dotfiles) shift; install_dotfiles "$@" ;;
    finish-bootstrap) shift; finish_bootstrap "$@" ;;
    -h|--help|help)   show_help ;;
    *)
        if [[ -n "${1:-}" ]]; then
            err "Unknown command: $1"
            echo ""
        fi
        show_help
        exit 1
        ;;
esac
