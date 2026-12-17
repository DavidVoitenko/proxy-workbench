// SPDX-License-Identifier: MIT
// These native checks never call SCM, open external files or activate a TUN.
package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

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
