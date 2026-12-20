//go:build darwin || (linux && !android)

package main

import (
	"os/exec"
	"syscall"
)

func available(path string) (uint64, bool) {
	var s syscall.Statfs_t
	err := syscall.Statfs(path, &s)
	return uint64(s.Bavail) * uint64(s.Bsize), err == nil
}

func platformWindow(cmd *exec.Cmd) {}
