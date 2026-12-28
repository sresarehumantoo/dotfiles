package tests

import (
	"testing"

	"github.com/sresarehumantoo/dotfiles/v3/internal/modules"
)

func TestResolvePkgs(t *testing.T) {
	tests := []struct {
		name string
		mgr  string
		pkgs []string
		want []string
	}{
		{
			name: "apt passthrough",
			mgr:  "apt-get",
			pkgs: []string{"fd-find", "bat", "build-essential"},
			want: []string{"fd-find", "bat", "build-essential"},
		},
		{
			name: "pacman renames",
			mgr:  "pacman",
			pkgs: []string{"fd-find", "build-essential", "golang", "gh"},
			want: []string{"fd", "base-devel", "go", "github-cli"},
		},
		{
			name: "pacman skips empty mappings",
			mgr:  "pacman",
			pkgs: []string{"python3-venv", "neovim"},
			want: []string{"neovim"},
		},
		{
			name: "pacman unknown package passthrough",
			mgr:  "pacman",
			pkgs: []string{"htop", "curl"},
			want: []string{"htop", "curl"},
		},
		{
			name: "pacman docker packages",
			mgr:  "pacman",
			pkgs: []string{"docker-ce", "docker-ce-cli", "containerd.io", "docker-buildx-plugin", "docker-compose-plugin"},
			want: []string{"docker", "docker-buildx", "docker-compose"},
		},
		{
			name: "pacman sway packages",
			mgr:  "pacman",
			pkgs: []string{"sway", "swaynag", "xwayland", "sway-notification-center", "mako-notifier", "poweralertd", "pipewire-bin", "network-manager-gnome", "gir1.2-gtklayershell-0.1", "python3-gi", "python3-gi-cairo"},
			want: []string{"sway", "xorg-xwayland", "swaync", "mako", "pipewire", "network-manager-applet", "gtk-layer-shell", "python-gobject", "python-cairo"},
		},
		{
			name: "empty input",
			mgr:  "pacman",
			pkgs: []string{},
			want: []string{},
		},
		{
			name: "brew renames",
			mgr:  "brew",
			pkgs: []string{"fd-find", "golang", "nodejs", "bat", "cargo"},
			want: []string{"fd", "go", "node", "bat", "rust"},
		},
		{
			name: "brew skips what macOS provides",
			mgr:  "brew",
			pkgs: []string{"build-essential", "npm", "python3-pip", "python3-venv", "locales", "xclip", "fontconfig", "tmux"},
			want: []string{"tmux"},
		},
		{
			name: "dnf passthrough",
			mgr:  "dnf",
			pkgs: []string{"fd-find", "build-essential"},
			want: []string{"fd-find", "build-essential"},
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			got := modules.ResolvePkgs(tt.mgr, tt.pkgs)
			if len(got) == 0 && len(tt.want) == 0 {
				return
			}
			if len(got) != len(tt.want) {
				t.Fatalf("ResolvePkgs(%q, %v) = %v (len %d), want %v (len %d)",
					tt.mgr, tt.pkgs, got, len(got), tt.want, len(tt.want))
			}
			for i := range got {
				if got[i] != tt.want[i] {
					t.Errorf("ResolvePkgs(%q, %v)[%d] = %q, want %q",
						tt.mgr, tt.pkgs, i, got[i], tt.want[i])
				}
			}
		})
	}
}

func TestDockerRepoBaseURL(t *testing.T) {
	if got := modules.DockerRepoBaseURL(true); got != "https://download.docker.com/linux/ubuntu" {
		t.Errorf("DockerRepoBaseURL(ubuntu) = %q", got)
	}
	if got := modules.DockerRepoBaseURL(false); got != "https://download.docker.com/linux/debian" {
		t.Errorf("DockerRepoBaseURL(debian) = %q", got)
	}
}
