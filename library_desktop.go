//go:build !android

package main

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
)

func appDir(cache bool) string {
	dir, e := os.UserConfigDir()
	if cache {
		dir, e = os.UserCacheDir()
	}
	if e != nil {
		return ""
	}
	return filepath.Join(dir, "LibreCityIV")
}
func lastFile() string {
	if dir := appDir(false); dir != "" {
		return filepath.Join(dir, "last-game.txt")
	}
	return ""
}
func saveLast(result status) {
	if result.Stage != "done" || lastFile() == "" {
		return
	}
	dest := result.Path
	if result.Copy {
		dest = filepath.Join(dest, "GTAIV")
	}
	dir := filepath.Dir(lastFile())
	if os.MkdirAll(dir, 0700) != nil {
		return
	}
	f, e := os.CreateTemp(dir, ".last-*")
	if e != nil {
		return
	}
	defer os.Remove(f.Name())
	_, e = f.WriteString(dest)
	if f.Close() == nil && e == nil {
		_ = os.Rename(f.Name(), lastFile())
	}
}

func smallFile(root, name string) ([]byte, error) {
	current := root
	for _, part := range strings.Split(name, "/") {
		current = filepath.Join(current, part)
		d, e := os.Lstat(current)
		if os.IsNotExist(e) {
			return nil, nil
		}
		if e != nil {
			return nil, e
		}
		if d.Mode()&os.ModeSymlink != 0 {
			return nil, fmt.Errorf("link · %s", name)
		}
	}
	f, e := os.Open(current)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	stat, e := f.Stat()
	if e != nil || !stat.Mode().IsRegular() || stat.Size() > block {
		return nil, fmt.Errorf("invalid · %s", name)
	}
	return io.ReadAll(io.LimitReader(f, block+1))
}
func openLibrary(folder string) library {
	resume := folder == ""
	if resume {
		bytes, err := os.ReadFile(lastFile())
		if err != nil {
			return library{}
		}
		folder = string(bytes)
	}
	if !filepath.IsAbs(folder) {
		return library{}
	}
	root, e := canon(folder)
	if e != nil {
		return library{}
	}
	if strings.EqualFold(filepath.Base(root), "GTAIV.exe") {
		root = filepath.Dir(root)
	}
	if !exists(filepath.Join(root, "GTAIV.exe")) && exists(filepath.Join(root, "GTAIV", "GTAIV.exe")) {
		root, e = canon(filepath.Join(root, "GTAIV"))
		if e != nil {
			return library{}
		}
	}
	b, e := smallFile(root, recordName)
	if e != nil {
		return library{Error: e.Error()}
	}
	if b == nil {
		return library{}
	}
	l, e := readLibrary(b)
	if e != nil {
		return library{Error: e.Error()}
	}
	l.Game = root
	l.Configs = map[string]string{}
	for name := range l.Saved.Managed {
		if !editable(name) {
			continue
		}
		file, err := resolveConfig(root, name)
		if err != nil {
			continue
		}
		if b, e := smallFile(root, file); e == nil && validText(string(b)) {
			l.Configs[name] = string(b)
		}
	}
	return l
}
func (g install) settings(name string) []byte {
	for _, file := range g.files {
		if strings.EqualFold(filepath.ToSlash(file.name), name) {
			b, _ := smallFile(g.root, filepath.ToSlash(file.name))
			return b
		}
	}
	return nil
}

// Resolve the actual spelling one segment at a time on case-sensitive storage.
func resolveConfig(root, name string) (string, error) {
	var parts []string
	for _, part := range strings.Split(name, "/") {
		entries, err := os.ReadDir(root)
		if err != nil {
			return "", err
		}
		found := ""
		for _, e := range entries {
			if strings.EqualFold(e.Name(), part) && e.Type()&os.ModeSymlink == 0 {
				if found != "" {
					return "", fmt.Errorf("duplicate")
				}
				found = e.Name()
			}
		}
		if found == "" {
			return "", os.ErrNotExist
		}
		root = filepath.Join(root, found)
		parts = append(parts, found)
	}
	return strings.Join(parts, "/"), nil
}
