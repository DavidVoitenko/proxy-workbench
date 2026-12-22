//go:build !linux

package main

import "errors"

func openTUN(string) (int, error) {
	return -1, errors.New("the filter runs on Linux only, its tests everywhere")
}
