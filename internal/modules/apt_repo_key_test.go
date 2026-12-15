package modules

import (
	"bytes"
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"testing"
	"time"
)

func TestAptInReleaseURL(t *testing.T) {
	tests := []struct {
		name    string
		repo    string
		want    string
		wantErr bool
	}{
		{
			name: "one-line hashicorp",
			repo: "deb [arch=amd64 signed-by=/usr/share/keyrings/hashicorp-archive-keyring.asc] https://apt.releases.hashicorp.com trixie main",
			want: "https://apt.releases.hashicorp.com/dists/trixie/InRelease",
		},
		{
			name: "deb822 docker",
			repo: `Types: deb
URIs: https://download.docker.com/linux/debian
Suites: trixie
Components: stable
Architectures: amd64
Signed-By: /etc/apt/keyrings/docker.asc`,
			want: "https://download.docker.com/linux/debian/dists/trixie/InRelease",
		},
		{
			// The option group can carry spaces inside the brackets, so the
			// URI is not simply the third field.
			name: "one-line with spaced option group",
			repo: "deb [ signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] http://repo.mongodb.org/apt/debian bookworm/mongodb-org/8.0 main",
			want: "http://repo.mongodb.org/apt/debian/dists/bookworm/mongodb-org/8.0/InRelease",
		},
		{
			name: "one-line without option group",
			repo: "deb http://deb.debian.org/debian trixie main",
			want: "http://deb.debian.org/debian/dists/trixie/InRelease",
		},
		{
			// A suite ending in "/" is apt's flat-repo form: no dists/. "./"
			// is a relative path meaning the repo root, not a directory.
			name: "flat repo at root",
			repo: "deb [arch=amd64] https://example.test/repo ./",
			want: "https://example.test/repo/InRelease",
		},
		{
			name: "flat repo in a subdirectory",
			repo: "deb https://example.test/repo stable/",
			want: "https://example.test/repo/stable/InRelease",
		},
		{
			name: "trailing slash on URI is not doubled",
			repo: "deb https://example.test/repo/ trixie main",
			want: "https://example.test/repo/dists/trixie/InRelease",
		},
		{
			name:    "not a repo line",
			repo:    "# a comment",
			wantErr: true,
		},
		{
			name:    "missing suite",
			repo:    "deb https://example.test/repo",
			wantErr: true,
		},
		{
			name:    "deb822 missing Suites",
			repo:    "Types: deb\nURIs: https://example.test/repo",
			wantErr: true,
		},
		{
			name:    "empty",
			repo:    "   ",
			wantErr: true,
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			got, err := aptInReleaseURL(tt.repo)
			if tt.wantErr {
				if err == nil {
					t.Fatalf("expected error, got %q", got)
				}
				return
			}
			if err != nil {
				t.Fatalf("unexpected error: %v", err)
			}
			if got != tt.want {
				t.Errorf("got %q, want %q", got, tt.want)
			}
		})
	}
}

func TestIsSubset(t *testing.T) {
	have := []string{"A", "B"}

	// An empty incoming set must not count as "already present": that would
	// silently skip installing a key that failed to parse.
	if isSubset(nil, have) {
		t.Error("empty want should not be a subset")
	}
	if !isSubset([]string{"A"}, have) {
		t.Error("A should be a subset of {A,B}")
	}
	if isSubset([]string{"A", "C"}, have) {
		t.Error("{A,C} should not be a subset of {A,B}")
	}
}

func TestIsArmoredKey(t *testing.T) {
	if !isArmoredKey([]byte("-----BEGIN PGP PUBLIC KEY BLOCK-----\nmQINBA...\n")) {
		t.Error("armored key not detected")
	}
	if isArmoredKey([]byte{0x99, 0x01, 0x0d, 0x04}) {
		t.Error("binary keyring detected as armored")
	}
}

// onlyCommands points PATH at a scratch directory holding just the named
// commands, so a test decides which signature verifiers exist.
func onlyCommands(t *testing.T, cmds ...string) {
	t.Helper()
	dir := t.TempDir()
	for _, c := range cmds {
		p, err := exec.LookPath(c)
		if err != nil {
			t.Skipf("%s not installed", c)
		}
		if err := os.Symlink(p, filepath.Join(dir, c)); err != nil {
			t.Fatal(err)
		}
	}
	t.Setenv("PATH", dir)
}

// aptKeyFixtureRepo lays testdata/apt-repo-key out as a file:// repo whose
// trixie InRelease is signed by repo.asc and not by other.asc.
func aptKeyFixtureRepo(t *testing.T) string {
	t.Helper()
	dir := t.TempDir()
	data, err := os.ReadFile(filepath.Join("testdata", "apt-repo-key", "InRelease"))
	if err != nil {
		t.Fatal(err)
	}
	dists := filepath.Join(dir, "dists", "trixie")
	if err := os.MkdirAll(dists, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dists, "InRelease"), data, 0o644); err != nil {
		t.Fatal(err)
	}
	return "deb file://" + dir + " trixie main"
}

// Debian's apt has depended on sqv instead of gpgv since trixie, so a minimal
// trixie box has no gpgv. Lacking a verifier is no evidence about the key and
// must not be reported as a key that fails to verify.
func TestEnsureAptRepoKeyVerifiers(t *testing.T) {
	tests := []struct {
		name string
		cmds []string
		key  string
	}{
		{"good key, no verifier", []string{"curl"}, "repo.asc"},
		{"stale key, no verifier", []string{"curl"}, "other.asc"},
		{"good key, gpgv", []string{"curl", "gpgv", "gpg"}, "repo.asc"},
		{"good key, sqv", []string{"curl", "sqv"}, "repo.asc"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			repoLine := aptKeyFixtureRepo(t)
			keyURL, err := filepath.Abs(filepath.Join("testdata", "apt-repo-key", "repo.asc"))
			if err != nil {
				t.Fatal(err)
			}
			keyPath, err := filepath.Abs(filepath.Join("testdata", "apt-repo-key", tt.key))
			if err != nil {
				t.Fatal(err)
			}
			onlyCommands(t, tt.cmds...)

			changed, err := ensureAptRepoKey(context.Background(), "Test", "file://"+keyURL, keyPath, repoLine)
			if err != nil {
				t.Errorf("unexpected error: %v", err)
			}
			if changed {
				t.Error("reported the keyring as changed")
			}
		})
	}
}

func TestInReleaseVerifier(t *testing.T) {
	fixture := func(name string) string {
		p, err := filepath.Abs(filepath.Join("testdata", "apt-repo-key", name))
		if err != nil {
			t.Fatal(err)
		}
		return p
	}
	inRelease := fixture("InRelease")

	for _, tool := range []struct {
		name string
		cmds []string
	}{
		{"gpgv", []string{"gpgv", "gpg"}},
		{"sqv", []string{"sqv"}},
	} {
		t.Run(tool.name, func(t *testing.T) {
			merged := filepath.Join(t.TempDir(), "merged.asc")
			var data []byte
			for _, k := range []string{"other.asc", "repo.asc"} {
				b, err := os.ReadFile(fixture(k))
				if err != nil {
					t.Fatal(err)
				}
				data = append(data, b...)
			}
			if err := os.WriteFile(merged, data, 0o644); err != nil {
				t.Fatal(err)
			}

			onlyCommands(t, tool.cmds...)
			verify, err := inReleaseVerifier()
			if err != nil {
				t.Fatal(err)
			}
			ctx := context.Background()
			for _, tt := range []struct {
				key  string
				want bool
			}{
				{fixture("repo.asc"), true},
				{fixture("other.asc"), false},
				{merged, true},
				{filepath.Join(t.TempDir(), "absent.asc"), false},
			} {
				if got := verify(ctx, tt.key, inRelease); got != tt.want {
					t.Errorf("%s: got %v, want %v", filepath.Base(tt.key), got, tt.want)
				}
			}
		})
	}

	onlyCommands(t)
	if _, err := inReleaseVerifier(); err == nil {
		t.Error("no verifier installed, but inReleaseVerifier found one")
	}
}

func readFixture(t *testing.T, name string) []byte {
	t.Helper()
	data, err := os.ReadFile(filepath.Join("testdata", "apt-repo-key", name))
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func concat(parts ...[]byte) []byte {
	var out []byte
	for _, p := range parts {
		out = append(out, p...)
	}
	return out
}

// The Status row reads the keyring on its own. apt on trixie and later does
// not pull in gpg, and a healthy keyring reported missing there is a row no
// install can fix.
func TestAptKeyringUsable(t *testing.T) {
	repo := readFixture(t, "repo.asc")
	tests := []struct {
		name string
		data []byte
		want bool
	}{
		{"armored", repo, true},
		{"binary", readFixture(t, "repo.gpg"), true},
		{"two certificates", concat(readFixture(t, "other.asc"), repo), true},
		{"expired", readFixture(t, "expired.asc"), false},
		{"revoked", readFixture(t, "revoked.asc"), false},
		{"expired, then a direct-key signature without expiry", readFixture(t, "expired-direct.asc"), false},
		{"expired beside a live one", concat(readFixture(t, "expired.asc"), repo), true},
		{"empty", nil, false},
		{"garbage", []byte("this is not a key\n"), false},
		{"armor without a certificate", []byte("-----BEGIN PGP PUBLIC KEY BLOCK-----\n\n-----END PGP PUBLIC KEY BLOCK-----\n"), false},
		{"truncated armor", repo[:len(repo)/2], false},
		{"truncated binary", readFixture(t, "repo.gpg")[:100], false},
	}

	for _, tools := range []struct {
		name string
		cmds []string
	}{
		{"no tools", nil},
		{"sqv", []string{"sqv"}},
		{"gpg", []string{"gpg"}},
	} {
		t.Run(tools.name, func(t *testing.T) {
			dir := t.TempDir()
			onlyCommands(t, tools.cmds...)
			for i, tt := range tests {
				path := filepath.Join(dir, strconv.Itoa(i)+".asc")
				if err := os.WriteFile(path, tt.data, 0o644); err != nil {
					t.Fatal(err)
				}
				if got := aptKeyringUsable(path); got != tt.want {
					t.Errorf("%s: got %v, want %v", tt.name, got, tt.want)
				}
			}
			if aptKeyringUsable(filepath.Join(dir, "absent.asc")) {
				t.Error("absent keyring reported usable")
			}
		})
	}
}

func TestParseCertificates(t *testing.T) {
	now := time.Now()
	tests := []struct {
		fixture string
		fpr     string
		expires time.Time
		revoked bool
	}{
		{"repo.asc", "B21484FA64DFB023655704F5237937425AFD1B43", time.Time{}, false},
		{"repo.gpg", "B21484FA64DFB023655704F5237937425AFD1B43", time.Time{}, false},
		{"other.asc", "DEC9E4C5F0F98B765977FC9756081F7F1982371C", time.Time{}, false},
		{"expired.asc", "0441FC1E99290A335F158F6F4741099D611BBE8E", time.Unix(1577923200, 0), false},
		{"revoked.asc", "5CDEA87B02C08D3246686CF4DDCE746576FDC26C", time.Time{}, true},
		{"expired-direct.asc", "0AAC428DA74B05DD504AB873E2DF6DF5D07A84F3", time.Unix(1609372800, 0), false},
	}
	for _, tt := range tests {
		certs, err := parseCertificates(readFixture(t, tt.fixture))
		if err != nil {
			t.Fatalf("%s: %v", tt.fixture, err)
		}
		if len(certs) != 1 {
			t.Fatalf("%s: got %d certificates, want 1", tt.fixture, len(certs))
		}
		c := certs[0]
		if c.fingerprint != tt.fpr || !c.expires.Equal(tt.expires) || c.revoked != tt.revoked {
			t.Errorf("%s: got %+v, want fingerprint %s, expires %v, revoked %v",
				tt.fixture, c, tt.fpr, tt.expires, tt.revoked)
		}
		if want := tt.expires.IsZero() && !tt.revoked; c.live(now) != want {
			t.Errorf("%s: live = %v, want %v", tt.fixture, c.live(now), want)
		}
	}
}

// A rotation appends the incoming certificate so the outgoing one stays
// trusted through the changeover. A minimal trixie install has sqv and no
// gpg, and the merge must keep both there too.
func TestMergeKeyringsKeepsOutgoing(t *testing.T) {
	outgoing := readFixture(t, "other.asc")
	incoming, err := filepath.Abs(filepath.Join("testdata", "apt-repo-key", "repo.asc"))
	if err != nil {
		t.Fatal(err)
	}
	inRelease, err := filepath.Abs(filepath.Join("testdata", "apt-repo-key", "InRelease"))
	if err != nil {
		t.Fatal(err)
	}

	for _, tools := range []struct {
		name string
		cmds []string
	}{
		{"no tools", nil},
		{"sqv", []string{"sqv"}},
		{"gpgv", []string{"gpgv", "gpg"}},
	} {
		t.Run(tools.name, func(t *testing.T) {
			dir := t.TempDir()
			keyPath := filepath.Join(dir, "keyring.asc")
			if err := os.WriteFile(keyPath, outgoing, 0o644); err != nil {
				t.Fatal(err)
			}
			onlyCommands(t, tools.cmds...)

			merged, err := mergeKeyrings(keyPath, incoming)
			if err != nil {
				t.Fatal(err)
			}
			if !bytes.Contains(merged, bytes.TrimSpace(outgoing)) {
				t.Error("merged keyring dropped the outgoing certificate")
			}
			if !bytes.Contains(merged, bytes.TrimSpace(readFixture(t, "repo.asc"))) {
				t.Error("merged keyring lacks the incoming certificate")
			}
			if err := os.WriteFile(keyPath, merged, 0o644); err != nil {
				t.Fatal(err)
			}

			if len(tools.cmds) > 0 {
				verify, err := inReleaseVerifier()
				if err != nil {
					t.Fatal(err)
				}
				if !verify(context.Background(), keyPath, inRelease) {
					t.Error("merged keyring does not verify the InRelease")
				}
			}

			again, err := mergeKeyrings(keyPath, incoming)
			if err != nil {
				t.Fatal(err)
			}
			if !bytes.Equal(again, merged) {
				t.Errorf("merging a key already present changed the keyring: %d -> %d bytes", len(merged), len(again))
			}
		})
	}
}
