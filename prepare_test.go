//go:build !android

package main

import (
	"archive/zip"
	"bytes"
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func noop(string, int) {}
func put(t *testing.T, path, data string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(data), 0644); err != nil {
		t.Fatal(err)
	}
}
func read(t *testing.T, path string) string {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return string(data)
}
func fixture(t *testing.T) request {
	t.Helper()
	base := t.TempDir()
	root := filepath.Join(base, "Каталог GTA IV", "GTAIV")
	for _, name := range []string{"GTAIV.exe", "common/data/gta.dat", "pc/models/cdimages/vehicles.img", "pc/audio/test", "TBoGT/test", "TLAD/test", "FoldFSR/skip", "private.key", "pc/.DS_Store", "pc/ignored.log", "pc/saves/SGTA400"} {
		put(t, filepath.Join(root, name), "fixture")
	}
	put(t, filepath.Join(root, "commandline.txt"), "-rglLanguage=ru-RU -width 800 -height 600 -norestrictions")
	return request{Game: root, Destination: base, Size: "2040x1540"}
}
func TestSeparateCopy(t *testing.T) {
	r := fixture(t)
	source := r.Game
	r.Game = filepath.Dir(source)
	result, err := r.build(context.Background(), noop, "")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(read(t, filepath.Join(result, "Winlator.txt")), r.Size) {
		t.Fatal("missing shortcut")
	}
	game := filepath.Join(result, "GTAIV")
	for _, path := range []string{"GTAIV.exe", "pc/models/cdimages/vehicles.img", "TLAD/test", "TBoGT/test"} {
		if read(t, filepath.Join(game, path)) != "fixture" {
			t.Fatal(path)
		}
	}
	for _, path := range []string{"private.key", "FoldFSR", "pc/saves", "pc/.DS_Store", "pc/ignored.log"} {
		if exists(filepath.Join(game, path)) {
			t.Fatal(path)
		}
	}
	cmd := read(t, filepath.Join(game, "commandline.txt"))
	if !strings.Contains(cmd, "-rglLanguage=ru-RU -norestrictions -width 2040 -height 1540") || !strings.Contains(read(t, filepath.Join(source, "commandline.txt")), "800") {
		t.Fatal(cmd)
	}
	second, err := r.build(context.Background(), noop, "")
	if err != nil || result == second {
		t.Fatal(err)
	}
}
func TestRejectIncomplete(t *testing.T) {
	r := fixture(t)
	os.RemoveAll(filepath.Join(r.Game, "pc"))
	if _, err := r.inspect(); err == nil {
		t.Fatal("pc")
	}
}
func TestDoNotMerge(t *testing.T) {
	r := fixture(t)
	put(t, filepath.Join(r.Game, "plugins", "DLSS-IV.cfg"), "keep")
	r.Fusion = true
	if _, err := r.inspect(); err == nil {
		t.Fatal("merged mods")
	}
	r.Fusion = false
	out, err := r.build(context.Background(), noop, "")
	if err != nil || read(t, filepath.Join(out, "GTAIV/plugins/DLSS-IV.cfg")) != "keep" {
		t.Fatal(err)
	}
}
func TestInvalidDestination(t *testing.T) {
	r := fixture(t)
	r.Destination = filepath.Join(r.Game, "pc")
	if _, err := r.build(context.Background(), noop, ""); err == nil {
		t.Fatal("recursive output")
	}
}
func TestStopAndClean(t *testing.T) {
	r := fixture(t)
	ctx, cancel := context.WithCancel(context.Background())
	_, err := r.build(ctx, func(name string, n int) {
		if name == "copy" {
			cancel()
		}
	}, "")
	results, _ := filepath.Glob(filepath.Join(r.Destination, "LibreCityIV-*"))
	if err == nil || len(results) > 0 {
		t.Fatal("partial output")
	}
}
func TestSettings(t *testing.T) {
	for _, s := range cfg.Sizes {
		r := request{Size: s}
		original := []byte("\xef\xbb\xbf-rglLanguage=en-US -width 800 -height 600 -novblank\r\n")
		a, err := r.command(original)
		if err != nil {
			t.Fatal(err)
		}
		b, err := r.command(a)
		if err != nil || !bytes.Equal(a, b) {
			t.Fatal(s)
		}
		for _, bad := range []string{"-width 1 -WIDTH 2", "-width", "-height=123", "-width -height", "\x00", "\xff"} {
			if _, err := r.command([]byte(bad)); err == nil {
				t.Fatal(bad)
			}
		}
	}
}
func TestRejectArchive(t *testing.T) {
	for _, name := range []string{"../escape", "update/../../escape", "plugins/x:stream", "plugins/../x", "update/evil\\dll", "GTAIV.exe"} {
		root := t.TempDir()
		dst := filepath.Join(root, "test.zip")
		f, _ := os.Create(dst)
		z := zip.NewWriter(f)
		w, _ := z.Create(name)
		w.Write([]byte("x"))
		z.Close()
		f.Close()
		sum, _ := digest(dst)
		stat, _ := os.Stat(dst)
		if err := unpack(context.Background(), dst, root, noop, asset{SHA256: sum, Bytes: stat.Size(), Entries: 1}); err == nil || exists(filepath.Join(root, "escape")) {
			t.Fatal(name)
		}
		if err := unpack(context.Background(), dst, root, noop, fusion); err == nil || !strings.Contains(err.Error(), "SHA-256") {
			t.Fatal("pin")
		}
	}
}
func TestFusionFixFromLocalArchive(t *testing.T) {
	archive := os.Getenv("LIBRECITY_FUSION_ZIP")
	if archive == "" {
		t.Skip("optional verified author archive")
	}
	r := fixture(t)
	r.Fusion = true
	original := cfg.Exe
	defer func() { cfg.Exe = original }()
	cfg.Exe, _ = digest(filepath.Join(r.Game, "GTAIV.exe"))
	path, err := r.build(context.Background(), noop, archive)
	if err != nil {
		t.Fatal(err)
	}
	dir := filepath.Join(path, "GTAIV")
	for _, key := range []string{"d3d9.dll", "vulkan.dll", "fusion.zip"} {
		if exists(filepath.Join(dir, key)) {
			t.Fatal(key)
		}
	}
	for _, key := range []string{"dinput8.dll", ffName + ".asi", ffName + ".cfg", ffName + ".ini"} {
		if !exists(filepath.Join(dir, key)) {
			t.Fatal(key)
		}
	}
	if !strings.Contains(read(t, filepath.Join(dir, ffName+".ini")), "\nFpsLimit = 30 ") || !strings.Contains(read(t, filepath.Join(dir, ffName+".cfg")), "FpsLimitPreset=1") {
		t.Fatal("frame limit")
	}
}
