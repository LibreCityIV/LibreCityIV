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
	old := cfg.Exe
	cfg.Exe = hashBytes([]byte("fixture"))
	t.Cleanup(func() { cfg.Exe = old })
	return request{Game: root, Destination: base, Size: "2040x1540", Copy: true}
}

// Exercise copy/error paths offline with only the generated settings.
func settingsOnly(t *testing.T) {
	old := packOrder
	packOrder = nil
	t.Cleanup(func() { packOrder = old })
}
func TestSeparateCopy(t *testing.T) {
	settingsOnly(t)
	r := fixture(t)
	source := r.Game
	r.Game = filepath.Dir(source)
	result, err := r.build(context.Background(), noop, "")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(read(t, filepath.Join(result.Path, "Winlator.txt")), r.Size) {
		t.Fatal("missing shortcut")
	}
	game := filepath.Join(result.Path, "GTAIV")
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
	if err != nil || result.Path == second.Path {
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
func TestExistingMods(t *testing.T) {
	settingsOnly(t)
	r := fixture(t)
	put(t, filepath.Join(r.Game, "plugins", "DLSS-IV.cfg"), "keep")
	put(t, filepath.Join(r.Game, "plugins", "DLSS-IV.asi"), "keep2")
	out, err := r.build(context.Background(), noop, "")
	if err != nil || out.Review == nil || len(out.Review.Groups) != 1 || len(out.Review.Groups[0].Paths) != 2 {
		t.Fatal(out, err)
	}
	r.Revision = out.Review.Revision
	r.Choices = map[string]string{"upscale": "keep"}
	out, err = r.build(context.Background(), noop, "")
	if err != nil || read(t, filepath.Join(out.Path, "GTAIV/plugins/DLSS-IV.cfg")) != "keep" {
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
	settingsOnly(t)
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
		if err := unpack(context.Background(), dst, root, noop, pins["fusion"]); err == nil || !strings.Contains(err.Error(), "SHA-256") {
			t.Fatal("pin")
		}
	}
}
func TestReviewedInPlace(t *testing.T) {
	settingsOnly(t)
	r := fixture(t)
	r.Copy = false
	plugin := filepath.Join(r.Game, "plugins/Test.asi")
	put(t, plugin, "old")
	put(t, filepath.Join(r.Game, "plugins", "Test.ini"), "my settings")
	put(t, filepath.Join(r.Game, "plugins", "Other.asi"), "other")
	a, err := r.build(context.Background(), noop, "")
	if err != nil || a.Review == nil || len(a.Review.Groups) != 2 || read(t, plugin) != "old" {
		t.Fatal(a, err)
	}
	r.Revision = a.Review.Revision
	r.Choices = map[string]string{"file:plugins/test": "omit", "file:plugins/other": "keep"}
	put(t, plugin, "manual edit")
	b, err := r.build(context.Background(), noop, "")
	if err != nil || b.Review == nil || !b.Review.Changed || read(t, plugin) != "manual edit" {
		t.Fatal(b, err)
	}
	r.Revision = b.Review.Revision
	c, err := r.build(context.Background(), noop, "")
	if err != nil || c.Stage != "done" || c.Backup == "" || exists(plugin) {
		t.Fatal(c, err)
	}
	if read(t, filepath.Join(c.Backup, "plugins/Test.asi")) != "manual edit" || read(t, filepath.Join(c.Backup, "plugins/Test.ini")) != "my settings" || read(t, filepath.Join(r.Game, "plugins/Other.asi")) != "other" {
		t.Fatal("incorrect backup")
	}
	if !strings.Contains(read(t, filepath.Join(c.Backup, "commandline.txt")), "800") {
		t.Fatal("missing original")
	}
}
func TestRollback(t *testing.T) {
	src := t.TempDir()
	stage := t.TempDir()
	put(t, filepath.Join(src, "a"), "before")
	put(t, filepath.Join(stage, "a"), "after")
	changes := []fileChange{{"a", hashBytes([]byte("before")), "a", hashBytes([]byte("after"))}, {"z", "", "z", "bad"}}
	if _, err := applyInPlace(context.Background(), src, stage, changes, noop); err == nil || read(t, filepath.Join(src, "a")) != "before" {
		t.Fatal(err)
	}
}
func TestReviewLighting(t *testing.T) {
	r := fixture(t)
	var files []entry
	for k := range light {
		files = append(files, entry{k, hashBytes([]byte(k))})
	}
	files = append(files, entry{"dinput8.dll", required["fusion"]["dinput8.dll"]})
	p, err := r.decide(files, nil, cfg.Exe, "1.2.0.59")
	if err != nil || p.Review == nil || len(p.Review.Groups) != 2 || len(p.Review.Groups[0].Paths) != 6 {
		t.Fatal(p, err)
	}
	r.Revision = p.Review.Revision
	r.Choices = map[string]string{"lighting": "keep"}
	p, err = r.decide(files, nil, cfg.Exe, "1.2.0.59")
	if err != nil || p.Review != nil || !p.Custom {
		t.Fatal(err)
	}
	for _, c := range p.Changes {
		if c.Old != "" {
			t.Fatal(c)
		}
	}
}
func TestPackages(t *testing.T) {
	dir := os.Getenv("LIBRECITY_ARCHIVES")
	if dir == "" {
		t.Skip("optional verified author archives")
	}
	r := fixture(t)
	out, err := r.build(context.Background(), noop, dir)
	if err != nil {
		t.Fatal(err)
	}
	dest := filepath.Join(out.Path, "GTAIV")
	for _, key := range []string{"d3d9.dll", "vulkan.dll", "fusion.zip"} {
		if exists(filepath.Join(dest, key)) {
			t.Fatal(key)
		}
	}
	for _, f := range targets("1.2.0.59") {
		h, err := digest(filepath.Join(dest, f.name))
		if err != nil || h != f.sha {
			t.Fatal(f.name, err)
		}
	}
	if !strings.Contains(read(t, filepath.Join(dest, ffName+".ini")), "\nFpsLimit = 30 ") || !strings.Contains(read(t, filepath.Join(dest, ffName+".cfg")), "FpsLimitPreset=1") {
		t.Fatal("frame limit")
	}
	r.Game = dest
	r.Copy = false
	a, err := r.build(context.Background(), noop, "bad-cache")
	if err != nil || a.Review == nil {
		t.Fatal(a, err)
	}
	for _, g := range a.Review.Groups {
		if g.Kind != "same" {
			t.Fatal(g.ID, g.Kind, g.Paths)
		}
	}
	r.Revision = a.Review.Revision
	b, err := r.build(context.Background(), noop, "bad-cache")
	if err != nil || b.Stage != "done" || b.Backup != "" {
		t.Fatal(b, err)
	}
	put(t, filepath.Join(dest, "plugins/VolumetricLights.ini"), "my preset")
	put(t, filepath.Join(dest, ffName+".asi"), "old")
	a, err = r.build(context.Background(), noop, dir)
	if err != nil || !a.Review.Changed {
		t.Fatal(a, err)
	}
	r.Revision = a.Review.Revision
	r.Choices = map[string]string{"vol": "keep", "fusion": "replace"}
	result, err := r.build(context.Background(), noop, dir)
	if err != nil || result.Backup == "" {
		t.Fatal(result, err)
	}
	if read(t, filepath.Join(result.Backup, ffName+".asi")) != "old" || read(t, filepath.Join(dest, "plugins/VolumetricLights.ini")) != "my preset" {
		t.Fatal("replacement")
	}
}
