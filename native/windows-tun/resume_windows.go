// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"bytes"
	"unsafe"

	"golang.org/x/sys/windows"
)

// Use the service account's DPAPI scope. Machine scope would allow other
// users to decrypt the receipt. The console release path needs neither key.
func guardDPAPI(input []byte, decrypt bool) ([]byte, error) {
	if len(input) == 0 || len(input) > maxReceipt {
		return nil, refused
	}
	in := windows.DataBlob{Size: uint32(len(input)), Data: &input[0]}
	var out windows.DataBlob
	var err error
	if decrypt {
		err = windows.CryptUnprotectData(&in, nil, nil, 0, nil, windows.CRYPTPROTECT_UI_FORBIDDEN, &out)
	} else {
		err = windows.CryptProtectData(&in, nil, nil, 0, nil, windows.CRYPTPROTECT_UI_FORBIDDEN, &out)
	}
	if err != nil || out.Data == nil {
		return nil, refused
	}
	defer windows.LocalFree(windows.Handle(unsafe.Pointer(out.Data)))
	if out.Size == 0 || out.Size > maxReceipt {
		return nil, refused
	}
	return bytes.Clone(unsafe.Slice(out.Data, out.Size)), nil
}
