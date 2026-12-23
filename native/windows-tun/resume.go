// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"bytes"
	"crypto/sha256"
	"crypto/subtle"
	"errors"
	"strings"
)

const guardTag = "ProxyWorkbenchTunnel/wfp/v1"
const receiptPrefix = "ProxyWorkbenchTunnel/wfp/v2\x00"
const maxReceipt = 4096

var refused = errors.New("installation refused")

func startMode(args []string) (resume, valid bool) {
	if len(args) == 0 || !strings.EqualFold(args[0], serviceName) {
		return false, false
	}
	if len(args) == 1 {
		return false, true
	}
	if len(args) == 2 && args[1] == "--resume-guard" {
		return true, true
	}
	return false, false
}

// The receipt is part of the same transaction as the persistent blocks.
// Keep hashes of credential-bearing exports out of readable WFP metadata.
type guardStart struct {
	identity [sha256.Size]byte
	resume   bool
}

func installationID(service, core, profile string) [sha256.Size]byte {
	return sha256.Sum256([]byte(receiptPrefix + serviceName + "\x00" + service + "\x00" + core + "\x00" + profile))
}

func knownRegistration(data []byte) bool {
	// The old registration remains recognizable for status and explicit
	// console release. It has no identity and cannot authorize a restart.
	return string(data) == guardTag || (len(data) > len(receiptPrefix) &&
		len(data) <= len(receiptPrefix)+maxReceipt && bytes.HasPrefix(data, []byte(receiptPrefix)))
}

type guardPlan struct {
	previous, next []byte
	release        bool
}

func (plan guardPlan) accepts(current []byte) bool {
	return plan.release || (len(plan.next) > 0 && bytes.Equal(plan.previous, current))
}

type guardCrypt func(input []byte, decrypt bool) ([]byte, error)

func (start guardStart) registration(previous []byte, crypt guardCrypt) ([]byte, error) {
	if previous == nil {
		if start.resume {
			return nil, refused
		}
		sealed, err := crypt(start.identity[:], false)
		if err != nil || len(sealed) == 0 || len(sealed) > maxReceipt {
			return nil, refused
		}
		return append([]byte(receiptPrefix), sealed...), nil
	}
	// Also check normal starts, so returning online cannot bypass the check.
	if !knownRegistration(previous) || string(previous) == guardTag {
		return nil, refused
	}
	saved, err := crypt(previous[len(receiptPrefix):], true)
	if err != nil || subtle.ConstantTimeCompare(saved, start.identity[:]) != 1 {
		return nil, refused
	}
	return previous, nil
}
