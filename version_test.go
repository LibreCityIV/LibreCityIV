//go:build !android

package main

import (
	"bytes"
	"context"
	"encoding/binary"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// A dummy resource section with no machine code or real game files.
func resource(minor, patch, revision uint16) []byte {
	data := make([]byte, 1024)
	put16, put32 := binary.LittleEndian.PutUint16, binary.LittleEndian.PutUint32
	copy(data, "MZ")
	put32(data[60:], 128)
	copy(data[128:], "PE\x00\x00")
	put16(data[132:], 0x14c)
	put16(data[134:], 1)
	copy(data[152:], ".rsrc")
	put32(data[168:], 512)
	put32(data[172:], 512)
	put16(data[512:], 92)
	put16(data[514:], 52)
	for i, c := range []byte("VS_VERSION_INFO") {
		data[518+i*2] = c
	}
	put32(data[552:], 0xfeef04bd)
	put16(data[560:], minor)
	put16(data[562:], 1)
	put16(data[564:], revision)
	put16(data[566:], patch)
	return data
}
func TestDetectVersions(t *testing.T) {
	for _, c := range []struct {
		data []byte
		want string
	}{{resource(0, 7, 0), "1.0.7.0"}, {resource(0, 8, 0), "1.0.8.0"}, {resource(2, 0, 43), "1.2.0.43"}, {resource(0, 4, 0), "1.0.4.0"}, {resource(0, 7, 0)[:550], ""}, {[]byte("GTA IV 1.0.8.0"), ""}} {
		if got := gameVersion(bytes.NewReader(c.data)); got != c.want {
			t.Fatal(got, c.want)
		}
	}
	if f := os.Getenv("LIBRECITY_CHECK_EXE"); f != "" && readVersion(f, "") != "1.2.0.59" {
		t.Fatal("optional resource check")
	}
}
func TestEditions(t *testing.T) {
	for _, v := range []string{"1.0.7.0", "1.0.8.0", "1.2.0.43", "1.2.0.59"} {
		r := request{Size: "1280x720", Copy: true}
		p, err := r.decide(nil, nil, "unknown-pin", v)
		isOld := strings.HasPrefix(v, "1.0.")
		if err != nil || p.Review != nil || p.Basic || p.need["legacy"] != isOld || p.need["menu"] == isOld || !p.need["fusion"] || !p.need["vol"] {
			t.Fatal(v, err)
		}
	}
}
func TestUnknownBuild(t *testing.T) {
	r := fixture(t)
	put(t, filepath.Join(r.Game, "GTAIV.exe"), string(resource(0, 4, 0)))
	a, err := r.build(context.Background(), noop, "no-archives")
	if err != nil || !a.Basic || a.Review == nil || a.Version != "1.0.4.0" {
		t.Fatal(a, err)
	}
	r.Revision = a.Review.Revision
	b, err := r.build(context.Background(), noop, "no-archives")
	if err != nil || b.Stage != "done" || exists(filepath.Join(b.Path, "GTAIV", "plugins")) || !exists(filepath.Join(b.Path, "GTAIV", "commandline.txt")) {
		t.Fatal(b, err)
	}
}
func TestLegacyPack(t *testing.T) {
	dir := os.Getenv("LIBRECITY_ARCHIVES")
	if dir == "" {
		t.Skip("optional verified author archives")
	}
	r := fixture(t)
	put(t, filepath.Join(r.Game, "GTAIV.exe"), string(resource(0, 7, 0)))
	out, err := r.build(context.Background(), noop, dir)
	if err != nil || out.Version != "1.0.7.0" {
		t.Fatal(out, err)
	}
	base := filepath.Join(out.Path, "GTAIV")
	if exists(filepath.Join(base, "dinput8.dll")) || !strings.Contains(read(t, filepath.Join(out.Path, "Winlator.txt")), "xlive=n,b") {
		t.Fatal("duplicate loader or shortcut")
	}
	if exists(filepath.Join(base, "plugins/ConsoleSelectMenuIV.asi")) {
		t.Fatal("CE-only menu")
	}
	for name, want := range required["legacy"] {
		sum, err := digest(filepath.Join(base, name))
		if err != nil || sum != want {
			t.Fatal(name, err)
		}
	}
}
func TestDuplicatePlugin(t *testing.T) {
	r := fixture(t)
	key := "plugins/GTAIV.EFLC.FusionFix.asi"
	files := []entry{{key, required["fusion"][key]}, {"scripts/GTAIV.EFLC.FusionFix.asi", required["fusion"][key]}}
	p, err := r.decide(files, nil, cfg.Exe, "1.2.0.59")
	if err != nil || p.Review == nil || p.Review.Groups[0].Kind != "duplicate" {
		t.Fatal(err)
	}
}
func TestMismatchedEdition(t *testing.T) {
	r := fixture(t)
	name := "plugins/ConsoleSelectMenuIV.asi"
	p, err := r.decide([]entry{{name, required["menu"][name]}}, nil, cfg.Exe, "1.0.8.0")
	if err != nil || p.Review == nil || p.Review.Groups[0].Kind != "incompatible" {
		t.Fatal(p, err)
	}
}
