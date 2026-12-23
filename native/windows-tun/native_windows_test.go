// SPDX-License-Identifier: AGPL-3.0-only
// These native checks never call SCM, open external files or activate a TUN.
package main

import (
	"bytes"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/tailscale/wf"
	"golang.org/x/sys/windows"
)

func TestPrivateDescriptor(t *testing.T) {
	for _, item := range []struct {
		sddl  string
		allow bool
	}{
		{"O:SYD:P(A;OICI;FA;;;BA)(A;OICI;FA;;;SY)", true},
		{"O:BAD:P(A;;FA;;;SY)", true},
		{"O:BAD:P(A;;FA;;;SY)(A;;FR;;;BU)", false},
		{"O:SYD:P(A;;FA;;;WD)", false},
		{"O:BUD:P(A;;FA;;;SY)", false},
		{"O:SYD:P", false},
	} {
		sd, err := windows.SecurityDescriptorFromString(item.sddl)
		if err != nil {
			t.Fatal(err)
		}
		if privateDescriptor(sd) != item.allow {
			t.Fatal("ACL mismatch", item.sddl)
		}
	}
}

// Only the test executable has this entry point. Copying it to a new
// test folder exercises both fixed command lines without a network core.
func TestMain(m *testing.M) {
	if strings.EqualFold(filepath.Base(os.Args[0]), "mihomo.exe") {
		if os.Getenv("PWB_TEST_PARENT") != "" || len(os.Args) < 5 || os.Args[1] != "-d" || os.Args[3] != "-f" {
			os.Exit(2)
		}
		if len(os.Args) == 6 && os.Args[5] == "-t" {
			os.Exit(0)
		}
		if len(os.Args) != 5 {
			os.Exit(2)
		}
		if os.WriteFile("ready", []byte("ok"), 0600) != nil {
			os.Exit(2)
		}
		time.Sleep(15 * time.Second)
		os.Exit(3)
	}
	os.Exit(m.Run())
}

func TestAtomicJob(t *testing.T) {
	root := t.TempDir()
	work := filepath.Join(root, "work")
	if err := os.Mkdir(work, 0700); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PWB_TEST_PARENT", "never-inherit")
	self, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(self)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(filepath.Join(root, "mihomo.exe"), data, 0700); err != nil {
		t.Fatal(err)
	}
	probe, err := launch(root, work, true)
	if err != nil {
		t.Fatal(err)
	}
	passed := probe.checked()
	if !probe.close() || !passed {
		t.Fatal("offline preflight failed")
	}
	run, err := launch(root, work, false)
	if err != nil {
		t.Fatal(err)
	}
	ready := false
	for i := 0; i < 100 && run.running(); i++ {
		if b, e := os.ReadFile(filepath.Join(work, "ready")); e == nil && string(b) == "ok" {
			ready = true
			break
		}
		time.Sleep(30 * time.Millisecond)
	}
	done := run.close()
	if !ready || !done {
		t.Fatal("job lifetime mismatch")
	}
}

// The real engine validates each production object inside transactions that
// are always aborted. No filter ever takes effect, so the network and any
// installed guard stay as they were. packaging/native_checks/windows_tunnel.py
// covers enforcement on a disposable machine.
func TestEngineAcceptsGuard(t *testing.T) {
	if !windows.GetCurrentProcessToken().IsElevated() {
		t.Skip("the filtering engine requires an elevated session")
	}
	s, err := openEngine(false)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	if data, err := owned(s); err != nil {
		t.Fatal(err)
	} else if data != nil {
		t.Skip("an existing guard registration is left alone")
	}
	self, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	app, err := wf.AppID(self)
	if err != nil || app == "" {
		t.Fatal("no application identity", err)
	}
	first, err := guardStart{identity: installationID("service", "core", "profile")}.registration(nil, guardDPAPI)
	if err != nil {
		t.Fatal(err)
	}
	inspect := func(name string, steps func(t *testing.T)) {
		t.Run(name, func(t *testing.T) {
			tx, err := s.BeginTransaction()
			if err != nil {
				t.Fatal(err)
			}
			defer func() {
				if err := tx.Abort(); err != nil {
					t.Error(err)
				}
				if data, err := owned(s); err != nil || data != nil {
					t.Error("aborted transaction left a registration", err)
				}
			}()
			steps(t)
		})
	}
	install := func(t *testing.T) {
		t.Helper()
		if err := replaceGuard(s, guardPlan{next: first}); err != nil {
			t.Fatal(err)
		}
		if data, err := owned(s); err != nil || !bytes.Equal(data, first) {
			t.Fatal("registration not read back", err)
		}
	}
	inspect("install, restart and release", func(t *testing.T) {
		install(t)
		if replaceGuard(s, guardPlan{next: first}) == nil {
			t.Fatal("stale plan replaced a registration")
		}
		if err := replaceGuard(s, guardPlan{previous: first, next: first}); err != nil {
			t.Fatal(err)
		}
		if err := replaceGuard(s, guardPlan{release: true}); err != nil {
			t.Fatal(err)
		}
		if data, err := owned(s); err != nil || data != nil {
			t.Fatal("registration survived release", err)
		}
	})
	inspect("lingering session blocks release", func(t *testing.T) {
		install(t)
		rules, err := sessionRules(netip.MustParseAddrPort("93.184.216.34:8443"), app, 66, 77)
		if err != nil {
			t.Fatal(err)
		}
		if err = addRules(s, rules); err != nil {
			t.Fatal(err)
		}
		if replaceGuard(s, guardPlan{release: true}) == nil {
			t.Fatal("released a sublayer that is still in use")
		}
	})
}
