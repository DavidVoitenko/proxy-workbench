// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"bytes"
	"testing"
)

func TestOnlyFixedRecoveryArgument(t *testing.T) {
	for _, tc := range []struct {
		args          []string
		resume, valid bool
	}{
		{nil, false, false},
		{[]string{serviceName}, false, true},
		{[]string{serviceName, "--resume-guard"}, true, true},
		{[]string{"Other", "--resume-guard"}, false, false},
		{[]string{serviceName, "--resume-guard", "extra"}, false, false},
		{[]string{serviceName, "--allow-direct"}, false, false},
	} {
		if resume, valid := startMode(tc.args); resume != tc.resume || valid != tc.valid {
			t.Fatalf("unexpected mode %v %v for %q", resume, valid, tc.args)
		}
	}
}

func TestRecoveryRequiresOriginalInstallation(t *testing.T) {
	original := installationID("service", "core", "profile")
	// Stand in for DPAPI without storing any credentials in the test.
	crypt := func(input []byte, decrypt bool) ([]byte, error) {
		if decrypt && bytes.Equal(input, []byte("sealed")) {
			return original[:], nil
		}
		if !decrypt && bytes.Equal(input, original[:]) {
			return []byte("sealed"), nil
		}
		return nil, refused
	}
	fresh := guardStart{identity: original}
	data, err := fresh.registration(nil, crypt)
	if err != nil || !knownRegistration(data) || bytes.Contains(data, original[:]) {
		t.Fatal("missing or exposed identity")
	}
	resume := guardStart{identity: original, resume: true}
	if _, err := resume.registration(nil, crypt); err == nil {
		t.Fatal("recovery created a new guard")
	}
	if !knownRegistration([]byte(guardTag)) {
		t.Fatal("old guard no longer recognized for console release")
	}
	failure := func([]byte, bool) ([]byte, error) { return nil, refused }
	if _, err := fresh.registration(nil, failure); err == nil {
		t.Fatal("ignored sealing failure")
	}
	for _, start := range []guardStart{fresh, resume} {
		got, err := start.registration(data, crypt)
		if err != nil || !bytes.Equal(got, data) {
			t.Fatal("original installation refused")
		}
		if _, err := start.registration(data, failure); err == nil {
			t.Fatal("ignored unsealing failure")
		}
		for _, bad := range [][]byte{[]byte(guardTag), []byte("foreign"), []byte(receiptPrefix),
			[]byte(receiptPrefix + "tampered"), append([]byte(receiptPrefix), make([]byte, maxReceipt+1)...)} {
			if _, err := start.registration(bad, crypt); err == nil {
				t.Fatal("accepted missing or corrupt identity")
			}
		}
		for _, changed := range [][32]byte{
			installationID("other", "core", "profile"),
			installationID("service", "other", "profile"),
			installationID("service", "core", "other"),
		} {
			start.identity = changed
			if _, err := start.registration(data, crypt); err == nil {
				t.Fatal("accepted a changed installation")
			}
		}
	}
}

func TestReceiptCannotChangeDuringPreflight(t *testing.T) {
	data := []byte(receiptPrefix + "one")
	other := []byte(receiptPrefix + "two")
	fresh := guardPlan{next: data}
	resume := guardPlan{previous: data, next: data}
	if !fresh.accepts(nil) || fresh.accepts(data) || !resume.accepts(bytes.Clone(data)) ||
		resume.accepts(nil) || resume.accepts(other) || (guardPlan{}).accepts(nil) {
		t.Fatal("preflight registration mismatch")
	}
}
