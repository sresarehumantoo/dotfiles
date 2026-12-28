package modules

import (
	"errors"
	"io"
	"os"
	"slices"
	"testing"
	"time"

	"github.com/charmbracelet/huh"
)

func runTestMenu(in io.Reader) (string, error) {
	var choice string
	form := withMenuKeys(huh.NewForm(huh.NewGroup(
		huh.NewSelect[string]().
			Options(huh.NewOptions("alpha", "bravo", "quebec")...).
			Value(&choice),
	))).WithInput(in).WithOutput(io.Discard).WithTimeout(5 * time.Second)
	err := form.Run()
	return choice, err
}

func TestMenuKeysInFilter(t *testing.T) {
	for _, tc := range []struct {
		name string
		keys []string
		want string
		err  error
	}{
		{"q is filter text", []string{"/", "q", "\r"}, "quebec", nil},
		{"esc leaves the filter", []string{"/", "q", "\x1b", "\r"}, "quebec", nil},
		{"esc clears the filter", []string{"/", "q", "\x1b", "\x1b", "g", "\r"}, "alpha", nil},
		{"esc quits after clearing", []string{"/", "q", "\x1b", "\x1b", "\x1b"}, "", huh.ErrUserAborted},
		{"q quits after the filter", []string{"/", "b", "\x1b", "q"}, "", huh.ErrUserAborted},
		{"ctrl+c quits in the filter", []string{"/", "\x03"}, "", huh.ErrUserAborted},
		{"q quits", []string{"q"}, "", huh.ErrUserAborted},
		{"esc quits", []string{"\x1b"}, "", huh.ErrUserAborted},
		{"ctrl+c quits", []string{"\x03"}, "", huh.ErrUserAborted},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r, w := io.Pipe()
			defer r.Close()
			go func() {
				for _, k := range tc.keys {
					_, _ = io.WriteString(w, k)
				}
			}()
			got, err := runTestMenu(r)
			if !errors.Is(err, tc.err) || (tc.err == nil && got != tc.want) {
				t.Errorf("got %q, %v; want %q, %v", got, err, tc.want, tc.err)
			}
		})
	}
}

func TestMenuFilterKeepsToggles(t *testing.T) {
	r, w := io.Pipe()
	defer r.Close()
	go func() {
		for _, k := range []string{" ", "/", "q", "\x1b", " ", "\x1b", "\r"} {
			_, _ = io.WriteString(w, k)
		}
	}()
	var got []string
	err := withMenuKeys(huh.NewForm(huh.NewGroup(
		huh.NewMultiSelect[string]().
			Options(huh.NewOptions("alpha", "bravo", "quebec")...).
			Value(&got),
	))).WithInput(r).WithOutput(io.Discard).WithTimeout(5 * time.Second).Run()
	if err != nil || !slices.Equal(got, []string{"alpha", "quebec"}) {
		t.Errorf("got %q, %v", got, err)
	}
}

// The reader is left behind by a race, hence the rounds.
func TestMenuQuitKeepsNextKeys(t *testing.T) {
	r, w, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	defer r.Close()
	defer w.Close()

	for i := range 50 {
		_, _ = io.WriteString(w, "\x1b")
		if _, err := runTestMenu(r); !errors.Is(err, huh.ErrUserAborted) {
			t.Fatalf("round %d: esc returned %v", i, err)
		}
		_, _ = io.WriteString(w, "j\r")
		if got, err := runTestMenu(r); err != nil || got != "bravo" {
			t.Fatalf("round %d: the next menu lost its keys: got %q, %v", i, got, err)
		}
	}
}
