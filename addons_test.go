//go:build !android

package main

import (
	"archive/zip"
	"context"
	"encoding/hex"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func testArchive(t *testing.T, data map[string]string) string {
	t.Helper()
	filename := filepath.Join(t.TempDir(), "Моды 1.zip")
	file, e := os.Create(filename)
	if e != nil {
		t.Fatal(e)
	}
	z := zip.NewWriter(file)
	for n, v := range data {
		w, e := z.Create(n)
		if e != nil {
			t.Fatal(e)
		}
		if _, e = w.Write([]byte(v)); e != nil {
			t.Fatal(e)
		}
	}
	if e = z.Close(); e != nil {
		t.Fatal(e)
	}
	if e = file.Close(); e != nil {
		t.Fatal(e)
	}
	return filename
}
func TestLocalModSelection(t *testing.T) {
	r := fixture(t)
	r.Lite = true
	r.Addons = map[string]string{"glass": testArchive(t, map[string]string{"wrapper/update/ProjectGlass/Project.Glass.img": "glass data", "other.dll": "ignore", "plugins/malware.asi": "ignore"})}
	if err := r.readAddons(context.Background(), "1.2.0.59", t.TempDir()); err != nil {
		t.Fatal(err)
	}
	if len(r.imported) != 1 || r.imported["update/08 ProjectGlass/Project.Glass.img"].sha != hashBytes([]byte("glass data")) {
		t.Fatal(r.imported)
	}
	p, e := r.decide(nil, nil, "", "1.2.0.59")
	if e != nil || p.Review != nil || p.need["various"] || !p.need["rain"] || !p.need["console-anims"] || !p.need["console-peds"] {
		t.Fatal(e, p.need)
	}
}
func TestRejectInvalidSelections(t *testing.T) {
	for _, c := range []struct{ id, name, version string }{
		{"glass", "../Project.Glass.img", "1.2.0.59"}, {"glass", "mods/wrong.img", "1.2.0.59"},
		{"grass", "GTAIV.ProperGrass.asi", "1.2.0.59"}, {"cover", "ProperCoverandDrive-By.asi", "1.2.0.59"},
		{"loadout", "LibertyLoadout.asi", "1.0.7.0"}, {"radar", "radar.img", "1.2.0.59"},
		{"unknown", "other.asi", "1.2.0.59"}, {"solitude", "update/pc/data/timecyc.dat", "1.2.0.59"},
		{"glass", "Project.Glass.img", "1.0.4.0"},
	} {
		r := fixture(t)
		r.Addons = map[string]string{c.id: testArchive(t, map[string]string{c.name: "invalid"})}
		if err := r.readAddons(context.Background(), c.version, t.TempDir()); err == nil {
			t.Errorf("%+v", c)
		}
	}
}
func TestLocalReview(t *testing.T) {
	r := fixture(t)
	r.Copy = false
	settingsOnly(t)
	name := "update/09 More Visible Interiors/MVI.img"
	aux := "update/09 More Visible Interiors/IV/IVMVI.img"
	file := filepath.Join(r.Game, name)
	put(t, file, "previous")
	r.Addons = map[string]string{"interiors": testArchive(t, map[string]string{"MVI.img": "first", "IVMVI.img": "addon"})}
	ctx := context.Background()
	check := func() status {
		out, err := r.build(ctx, noop, "bad-cache")
		if err != nil {
			t.Fatal(err)
		}
		return out
	}
	out := check()
	if out.Review == nil || read(t, file) != "previous" {
		t.Fatal(out)
	}
	r.Revision = out.Review.Revision
	r.Choices = map[string]string{"addon:interiors": "replace"}
	r.Addons["interiors"] = testArchive(t, map[string]string{"MVI.img": "second", "IVMVI.img": "addon"})
	out = check()
	if out.Review == nil || !out.Review.Changed || read(t, file) != "previous" {
		t.Fatal("stale confirmation")
	}
	r.Revision = out.Review.Revision
	r.Choices["addon:interiors"] = "keep"
	if check().Stage != "done" || read(t, file) != "previous" || exists(filepath.Join(r.Game, aux)) {
		t.Fatal("keep must skip entire local set")
	}
	r.Revision = check().Review.Revision
	r.Choices["addon:interiors"] = "replace"
	out = check()
	if out.Stage != "done" || read(t, file) != "second" || read(t, filepath.Join(r.Game, aux)) != "addon" || read(t, filepath.Join(out.Backup, name)) != "previous" {
		t.Fatal("missing files or backup")
	}
}
func TestImportedLighting(t *testing.T) {
	cache := os.Getenv("LIBRECITY_ARCHIVES")
	if cache == "" {
		t.Skip("requires checked publisher files")
	}
	r := fixture(t)
	r.Lite = true
	r.Addons = map[string]string{"solitude": testArchive(t, map[string]string{
		"Solitude/update/pc/data/timecyc.dat": "light", "Solitude/update/pc/data/timecycext.dat": "ext", "Solitude/update/common/data/visualsettings.dat": "settings",
		"unwanted.asi": "never write",
	})}
	out, e := r.build(context.Background(), noop, cache)
	if e != nil {
		t.Fatal(e)
	}
	d := filepath.Join(out.Path, "GTAIV")
	if read(t, filepath.Join(d, "update/pc/data/timecyc.dat")) != "light" || !strings.Contains(read(t, filepath.Join(d, ffName+".cfg")), "ScreenFilter=5") || !strings.Contains(read(t, filepath.Join(d, ffName+".ini")), "SunShaftsDecay = 0.86") || exists(filepath.Join(d, "unwanted.asi")) {
		t.Fatal("Solitude overlay")
	}
	r.Game = d
	r.Copy = false
	a, err := r.build(context.Background(), noop, "bad-cache")
	if err != nil || a.Review == nil {
		t.Fatal(a, err)
	}
	for _, g := range a.Review.Groups {
		if g.Kind != "same" {
			t.Fatal(g.ID, g.Paths)
		}
	}
	r.Revision = a.Review.Revision
	b, err := r.build(context.Background(), noop, "bad-cache")
	if err != nil || b.Stage != "done" || b.Backup != "" {
		t.Fatal(b, err)
	}
}
func TestManifestIntegrity(t *testing.T) {
	for _, a := range addonRules {
		for _, n := range a.Required {
			found := false
			for _, f := range a.files {
				if strings.EqualFold(filepath.Base(f.Path), n) {
					found = true
				}
			}
			if !found {
				t.Fatal(a.ID, n)
			}
		}
	}
	for _, k := range []string{"console-anims", "console-peds", "rain", "various"} {
		if len(required[k]) == 0 {
			t.Fatal("empty pack", k)
		}
	}
	for _, k := range []string{"console-anims", "console-peds"} {
		for name, sha := range required[k] {
			if !strings.Contains(table, "\""+name+"\"\t\""+sha+"\"") {
				t.Fatal(k, name)
			}
		}
	}
}

// A stored RAR4 entry containing the ASCII text "archive test".
func TestSingleVolumeRAR(t *testing.T) {
	b, e := hex.DecodeString("526172211a0700cf907300000d000000000000004e6974008031000c0000000c0000000289dfd89300000000143011002000000050726f6a6563742e476c6173732e696d6761726368697665207465737404b07b00000700")
	if e != nil {
		t.Fatal(e)
	}
	f := filepath.Join(t.TempDir(), "sample.rar")
	put(t, f, string(b))
	r := fixture(t)
	r.Addons = map[string]string{"glass": f}
	if err := r.readAddons(context.Background(), "1.2.0.59", t.TempDir()); err != nil {
		t.Fatal(err)
	}
	if r.imported["update/08 ProjectGlass/Project.Glass.img"].sha != hashBytes([]byte("archive test")) {
		t.Fatal("RAR payload")
	}
}

func TestLightingKeepAndReplace(t *testing.T) {
	r := fixture(t)
	r.Lite = true
	ctx := context.Background()
	preset := "update/pc/data/timecyc.dat"
	r.Addons = map[string]string{"solitude": testArchive(t, map[string]string{
		preset: "new", "update/pc/data/timecycext.dat": "extended", "update/common/data/visualsettings.dat": "settings",
	})}
	if err := r.readAddons(ctx, "1.2.0.59", t.TempDir()); err != nil {
		t.Fatal(err)
	}
	files := []entry{{preset, hashBytes([]byte("mine"))}}
	scan := func() *plan {
		p, err := r.decide(files, nil, "", "1.2.0.59")
		if err != nil {
			t.Fatal(err)
		}
		return p
	}
	r.Revision = scan().Review.Revision
	for _, action := range []string{"keep", "replace"} {
		r.Choices = map[string]string{"addon:solitude": action}
		p := scan()
		if p.Review != nil || !p.need["fusion"] {
			t.Fatal("could not plan")
		}
		changes := map[string]string{}
		for _, c := range p.Changes {
			changes[c.Source] = c.SHA
		}
		if action == "keep" {
			if changes[preset] != "" || !p.skipLight || changes[ffName+".cfg"] != hashBytes([]byte(cfg.Cfg)) || changes[ffName+".ini"] != required["fusion"][ffName+".ini"] {
				t.Fatal("mixed settings")
			}
		} else if changes[preset] != hashBytes([]byte("new")) || p.skipLight || changes[ffName+".ini"] != required["solitude-config"][ffName+".ini"] {
			t.Fatal("missing preset")
		}
	}
}
