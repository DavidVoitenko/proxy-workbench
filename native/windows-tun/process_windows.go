// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"unsafe"

	"golang.org/x/sys/windows"
)

type child struct {
	job     windows.Handle
	process windows.Handle
}

func (c *child) close() bool {
	// End only the process in our unnamed job. Closing our last job handle
	// also cleans up on an unexpected service exit.
	if c.job != 0 {
		windows.CloseHandle(c.job)
		c.job = 0
	}
	if c.process == 0 {
		return true
	}
	defer windows.CloseHandle(c.process)
	result, err := windows.WaitForSingleObject(c.process, 5000)
	return err == nil && result == windows.WAIT_OBJECT_0
}

func (c *child) running() bool {
	result, err := windows.WaitForSingleObject(c.process, 0)
	return err == nil && result == uint32(windows.WAIT_TIMEOUT)
}

func (c *child) checked() bool {
	result, err := windows.WaitForSingleObject(c.process, 7000)
	var exit uint32
	return err == nil && result == windows.WAIT_OBJECT_0 && windows.GetExitCodeProcess(c.process, &exit) == nil && exit == 0
}

func launch(root, work string, check bool) (*child, error) {
	exe := filepath.Join(root, "mihomo.exe")
	args := []string{exe, "-d", work, "-f", filepath.Join(root, "profile.json")}
	if check {
		args = append(args, "-t")
	}
	app, err := windows.UTF16PtrFromString(exe)
	if err != nil {
		return nil, refused
	}
	cmd, err := windows.UTF16PtrFromString(windows.ComposeCommandLine(args))
	if err != nil {
		return nil, refused
	}
	cwd, err := windows.UTF16PtrFromString(work)
	if err != nil {
		return nil, refused
	}
	system, err := windows.GetSystemWindowsDirectory()
	if err != nil {
		return nil, refused
	}
	// No user search paths, command shells, inherited proxies or TLS key logs.
	// Without SKIP_SYSTEM_IPV6_CHECK Mihomo drops the IPv6 side of the adapter on a
	// computer that has no public IPv6 address, and the service, which needs
	// both routes, never finishes its start there.
	env := []uint16{}
	for _, v := range []string{"HOME=" + work, "PATH=" + filepath.Join(system, "System32"), "SKIP_SYSTEM_IPV6_CHECK=1", "SystemRoot=" + system, "TEMP=" + work, "TMP=" + work, "USERPROFILE=" + work, "WINDIR=" + system} {
		val, err := windows.UTF16FromString(v)
		if err != nil {
			return nil, refused
		}
		env = append(env, val...)
	}
	env = append(env, 0)
	job, err := windows.CreateJobObject(nil, nil)
	if err != nil {
		return nil, refused
	}
	c := &child{job: job}
	live := false
	defer func() {
		if !live {
			c.close()
		}
	}()
	limits := windows.JOBOBJECT_EXTENDED_LIMIT_INFORMATION{}
	limits.BasicLimitInformation.ActiveProcessLimit = 1
	limits.BasicLimitInformation.LimitFlags = windows.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | windows.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
	_, err = windows.SetInformationJobObject(job, windows.JobObjectExtendedLimitInformation, uintptr(unsafe.Pointer(&limits)), uint32(unsafe.Sizeof(limits)))
	runtime.KeepAlive(&limits)
	if err != nil {
		return nil, refused
	}
	attrs, err := windows.NewProcThreadAttributeList(1)
	if err != nil {
		return nil, refused
	}
	defer attrs.Delete()
	// PROC_THREAD_ATTRIBUTE_JOB_LIST. Assign at creation to avoid an
	// unowned-child interval if the service dies before the first instruction.
	if attrs.Update(0x0002000D, unsafe.Pointer(&job), unsafe.Sizeof(job)) != nil {
		return nil, refused
	}
	start := windows.StartupInfoEx{ProcThreadAttributeList: attrs.List()}
	start.Cb = uint32(unsafe.Sizeof(start))
	var pi windows.ProcessInformation
	flags := uint32(windows.EXTENDED_STARTUPINFO_PRESENT | windows.CREATE_NO_WINDOW | windows.CREATE_UNICODE_ENVIRONMENT)
	err = windows.CreateProcess(app, cmd, nil, nil, false, flags, &env[0], cwd, &start.StartupInfo, &pi)
	runtime.KeepAlive(&job)
	if err != nil {
		return nil, refused
	}
	c.process = pi.Process
	windows.CloseHandle(pi.Thread)
	image := make([]uint16, 1024)
	n := uint32(len(image))
	if windows.QueryFullProcessImageName(pi.Process, 0, &image[0], &n) != nil || n == 0 || n >= uint32(len(image)) ||
		!strings.EqualFold(windows.UTF16ToString(image[:n]), exe) {
		return nil, refused
	}
	live = true
	return c, nil
}

func runtimeDir(root string) (string, error) {
	dir, err := os.MkdirTemp(root, "session-")
	if err != nil {
		return "", err
	}
	// Parent permissions must give the service a private child directory.
	lockedDir := locked{root: dir}
	defer lockedDir.close()
	if _, err = lockedDir.open("", true); err != nil {
		os.Remove(dir)
		return "", err
	}
	return dir, nil
}
