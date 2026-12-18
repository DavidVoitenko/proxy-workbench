// SPDX-License-Identifier: MIT
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"io"
	"net/netip"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"unsafe"

	"golang.org/x/sys/windows"
)

// Require the system and administrators alone to own and access the
// installation. Reject unfamiliar ACE types instead of guessing at rights.
func trusted(id *windows.SID) bool {
	return id != nil && id.IsValid() && (id.IsWellKnown(windows.WinLocalSystemSid) || id.IsWellKnown(windows.WinBuiltinAdministratorsSid))
}
func private(h windows.Handle) bool {
	sd, err := windows.GetSecurityInfo(h, windows.SE_FILE_OBJECT, windows.OWNER_SECURITY_INFORMATION|windows.DACL_SECURITY_INFORMATION)
	return err == nil && privateDescriptor(sd)
}

func privateDescriptor(sd *windows.SECURITY_DESCRIPTOR) bool {
	if sd == nil || !sd.IsValid() {
		return false
	}
	owner, _, err := sd.Owner()
	if err != nil || !trusted(owner) {
		return false
	}
	acl, _, err := sd.DACL()
	if err != nil || acl == nil || acl.AceCount == 0 {
		return false
	}
	for i := uint32(0); i < uint32(acl.AceCount); i++ {
		var ace *windows.ACCESS_ALLOWED_ACE
		if windows.GetAce(acl, i, &ace) != nil || ace.Header.AceType != windows.ACCESS_ALLOWED_ACE_TYPE || !trusted((*windows.SID)(unsafe.Pointer(&ace.SidStart))) {
			return false
		}
	}
	runtime.KeepAlive(sd)
	return true
}

type locked struct {
	root     string
	files    []*os.File
	endpoint netip.AddrPort
	identity [sha256.Size]byte
}

func (l *locked) close() {
	for i := len(l.files) - 1; i >= 0; i-- {
		l.files[i].Close()
	}
}

// Hold all handles through child termination. The core cannot be replaced
// between hashing and launch. The private directory also cannot be renamed.
func (l *locked) open(name string, dir bool) (*os.File, error) {
	full := filepath.Join(l.root, name)
	path, err := windows.UTF16PtrFromString(full)
	if err != nil {
		return nil, refused
	}
	flags := uint32(windows.FILE_FLAG_OPEN_REPARSE_POINT)
	share := uint32(windows.FILE_SHARE_READ)
	if dir {
		flags |= windows.FILE_FLAG_BACKUP_SEMANTICS
		share |= windows.FILE_SHARE_WRITE
	}
	h, err := windows.CreateFile(path, windows.GENERIC_READ, share, nil, windows.OPEN_EXISTING, flags, 0)
	if err != nil {
		return nil, refused
	}
	file := os.NewFile(uintptr(h), full)
	l.files = append(l.files, file)
	var info windows.ByHandleFileInformation
	if windows.GetFileInformationByHandle(h, &info) != nil ||
		info.FileAttributes&windows.FILE_ATTRIBUTE_REPARSE_POINT != 0 ||
		(info.FileAttributes&windows.FILE_ATTRIBUTE_DIRECTORY != 0) != dir ||
		(!dir && info.NumberOfLinks != 1) || !private(h) {
		return nil, refused
	}
	buf := make([]uint16, 1024)
	n, err := windows.GetFinalPathNameByHandle(h, &buf[0], uint32(len(buf)), 0)
	if err != nil || n == 0 || n >= uint32(len(buf)) || !strings.EqualFold(windows.UTF16ToString(buf[:n]), "\\\\?\\"+full) {
		return nil, refused
	}
	return file, nil
}
func (l *locked) verify() error {
	base, err := windows.KnownFolderPath(windows.FOLDERID_ProgramFiles, 0)
	if err != nil || len(filepath.VolumeName(base)) != 2 {
		return refused
	}
	drive, _ := windows.UTF16PtrFromString(filepath.VolumeName(base) + "\\")
	if windows.GetDriveType(drive) != windows.DRIVE_FIXED {
		return refused
	}
	l.root = filepath.Join(base, serviceName)
	self, err := os.Executable()
	if err != nil || !strings.EqualFold(self, filepath.Join(l.root, "service.exe")) {
		return refused
	}
	if _, err = l.open("", true); err != nil {
		return err
	}
	service, err := l.open("service.exe", false)
	if err != nil {
		return err
	}
	image := sha256.New()
	if _, err := io.Copy(image, service); err != nil {
		return refused
	}
	core, err := l.open("mihomo.exe", false)
	if err != nil {
		return err
	}
	expected, ok := cores[runtime.GOARCH]
	if !ok {
		return refused
	}
	sum := sha256.New()
	length, err := io.Copy(sum, io.LimitReader(core, expected.Size+1))
	if err != nil || length != expected.Size || hex.EncodeToString(sum.Sum(nil)) != expected.SHA256 {
		return refused
	}
	profile, err := l.open("profile.json", false)
	if err != nil {
		return err
	}
	raw, err := io.ReadAll(io.LimitReader(profile, profileLimit+1))
	if err != nil {
		return refused
	}
	digest, err := l.open("profile.sha256", false)
	if err != nil {
		return err
	}
	receipt, err := io.ReadAll(io.LimitReader(digest, 66))
	if err != nil {
		return refused
	}
	marker, err := l.open("guard.approval", false)
	if err != nil {
		return refused
	}
	consent, err := io.ReadAll(io.LimitReader(marker, int64(len(consentPrefix)+66)))
	if err != nil {
		return refused
	}
	l.endpoint, ok = guardEndpoint(raw, receipt, consent)
	if !ok {
		return refused
	}
	l.identity = installationID(hex.EncodeToString(image.Sum(nil)), expected.SHA256, hash(raw))
	return nil
}
