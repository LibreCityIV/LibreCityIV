//go:build !android

package main

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func testPrefs() *preferences {
	return &preferences{Device: "Galaxy Z Fold8", Model: "SM-F971B", Level: 2, Screen: "fold", Graphics: graphics{2, 4, 2, 24, 30, 2, 1, 0, 45}, Disabled: map[string]bool{"various": true}}
}
func reopen(t *testing.T, game string) request {
	t.Helper()
	l := openLibrary(game)
	if l.Error != "" || l.Saved == nil || l.Token == "" {
		t.Fatal("reopen", l.Error, game)
	}
	return request{Game: l.Game, Token: l.Token, Profile: &l.Saved.Profile, Size: l.Saved.Size}
}
func applyTest(t *testing.T, r request, dir string) status {
	t.Helper()
	value, e := r.build(context.Background(), noop, dir)
	if e != nil {
		t.Fatal(e)
	}
	if value.Stage != "done" {
		for _, g := range value.Review.Groups {
			t.Log(g.ID, g.Kind, g.Paths)
		}
		t.Fatal(value.Stage)
	}
	return value
}
func TestProfiles(t *testing.T) {
	var d struct {
		Levels  []graphics
		Screens map[string][]string
		Devices []struct {
			Name, Screen string
			Level        int
		}
	}
	if err := json.Unmarshal([]byte(read(t, "profiles/devices.json")), &d); err != nil {
		t.Fatal(err)
	}
	for _, item := range d.Devices {
		screen := item.Screen
		if screen == "" {
			screen = "phone"
		}
		opts := preferences{Level: item.Level, Screen: screen, Graphics: d.Levels[item.Level]}
		r := request{Size: d.Screens[screen][item.Level], Profile: &opts}
		if _, err := r.command(nil); err != nil || !opts.valid() {
			t.Fatal(item.Name, err)
		}
	}
}
func TestPublicCatalog(t *testing.T) {
	raw := []byte{255, 254}
	for _, b := range []byte("Retail Branding,Marketing Name,Device,Model\nSamsung,Galaxy Z Fold8,h8q,SM-F971B\n") {
		raw = append(raw, b, 0)
	}
	models, e := readModels(raw)
	if e != nil || len(models) != 1 || models[0].Name != "Samsung Galaxy Z Fold8" || !strings.Contains(models[0].key, "smf971b") {
		t.Fatal(models, e)
	}
	if _, e = readModels([]byte("oops")); e == nil {
		t.Fatal("invalid header")
	}
}
func TestReopenAndValidate(t *testing.T) {
	r := fixture(t)
	r.Copy = false
	r.Profile = testPrefs()
	put(t, filepath.Join(r.Game, "GTAIV.exe"), string(resource(0, 4, 0)))
	review, e := r.build(context.Background(), noop, "")
	if e != nil || review.Stage != "review" {
		t.Fatal(e, review)
	}
	r.Revision = review.Review.Revision
	applyTest(t, r, "")
	next := reopen(t, r.Game)
	if next.Profile.Graphics.FPS != 45 {
		t.Fatal("lost graphics")
	}
	next.Profile.Graphics.View = 31
	applyTest(t, next, "")
	if !strings.Contains(read(t, filepath.Join(r.Game, "commandline.txt")), "-viewdistance 31") {
		t.Fatal("view distance")
	}
	if _, err := next.build(context.Background(), noop, ""); err == nil {
		t.Fatal("stale profile")
	}
	next = reopen(t, r.Game)
	next.Profile.Graphics.FPS = -1
	if _, e = next.build(context.Background(), noop, ""); e == nil {
		t.Fatal("invalid FPS")
	}
	l := openLibrary(r.Game)
	l.Saved.Nexus["glass"] = map[string]string{"../../Project.Glass.img": strings.Repeat("a", 64)}
	raw, _ := json.Marshal(l.Saved)
	if _, err := readLibrary(raw); err == nil {
		t.Fatal("untrusted path")
	}
	l.Saved.Nexus = map[string]map[string]string{"cover": {"plugins/ProperCoverAndDrive-By.asi": strings.Repeat("0", 64)}}
	raw, _ = json.Marshal(l.Saved)
	if _, err := readLibrary(raw); err == nil {
		t.Fatal("untrusted plugin")
	}
}
func TestManager(t *testing.T) {
	dir := os.Getenv("LIBRECITY_ARCHIVES")
	if dir == "" {
		t.Skip("requires checked publisher files")
	}
	r := fixture(t)
	r.Profile = testPrefs()
	r.Addons = map[string]string{"glass": testArchive(t, map[string]string{"Project.Glass.img": "glass data"})}
	out := applyTest(t, r, dir)
	base := filepath.Join(out.Path, "GTAIV")
	rel := func(name string) string { return filepath.Join(base, name) }
	glass := "update/08 ProjectGlass/Project.Glass.img"
	rain := "plugins/GTAIV.FusionRainDroplets.asi"
	if !strings.Contains(read(t, rel(ffIni)), "\nFpsLimit = 45 ") || !exists(rel(glass)) {
		t.Fatal("initial")
	}
	r = reopen(t, out.Path)
	r.Profile.Graphics.AA = 0
	r.Profile.Graphics.FPS = 40
	r.Size = "1600x900"
	r.Profile.Disabled["rain"] = true
	r.Profile.Disabled["glass"] = true
	change := applyTest(t, r, "no-download")
	if exists(rel(rain)) || exists(rel(glass)) || !strings.Contains(read(t, rel(ffIni)), "\nFpsLimit = 40 ") || !strings.Contains(read(t, rel(ffCfg)), "Antialiasing=0") || read(t, filepath.Join(change.Backup, glass)) != "glass data" {
		t.Fatal("disable")
	}
	r = reopen(t, base)
	r.Profile.Disabled["glass"] = false
	applyTest(t, r, "no-download")
	if read(t, rel(glass)) != "glass data" || exists(rel(rain)) {
		t.Fatal("restore")
	}
	r = reopen(t, base)
	r.Profile.Disabled["rain"] = false
	applyTest(t, r, dir)
	if !exists(rel(rain)) {
		t.Fatal("reenable")
	}
	r = reopen(t, base)
	if applyTest(t, r, "no-download").Backup != "" {
		t.Fatal("unnecessary changes")
	}
	put(t, rel(glass), "edited")
	r.Profile.Disabled["glass"] = true
	if _, err := r.build(context.Background(), noop, dir); err == nil || read(t, rel(glass)) != "edited" {
		t.Fatal("unreviewed edit")
	}
}
func TestSolitudeRoundTrip(t *testing.T) {
	dir := os.Getenv("LIBRECITY_ARCHIVES")
	if dir == "" {
		t.Skip("requires checked publisher files")
	}
	r := fixture(t)
	r.Profile = testPrefs()
	base := filepath.Join(applyTest(t, r, dir).Path, "GTAIV")
	r = reopen(t, base)
	path := "update/pc/data/timecyc.dat"
	r.Addons = map[string]string{"solitude": testArchive(t, map[string]string{path: "test", "update/pc/data/timecycext.dat": "ext", "update/common/data/visualsettings.dat": "settings"})}
	applyTest(t, r, dir)
	for _, off := range []bool{false, true, false} {
		r = reopen(t, base)
		r.Profile.Disabled["solitude"] = off
		applyTest(t, r, dir)
		if (read(t, filepath.Join(base, path)) == "test") == off || strings.Contains(read(t, filepath.Join(base, ffCfg)), "ScreenFilter=5") == off ||
			!strings.Contains(read(t, filepath.Join(base, ffIni)), "\nFpsLimit = 45 ") {
			t.Fatalf("solitude disabled %v", off)
		}
	}
}
func TestConfigEditor(t *testing.T) {
	dir := os.Getenv("LIBRECITY_ARCHIVES")
	if dir == "" {
		t.Skip("requires checked publisher files")
	}
	r := fixture(t)
	r.Profile = testPrefs()
	result := applyTest(t, r, dir)
	r = reopen(t, result.Path)
	conf := openLibrary(r.Game).Configs
	ini := strings.ToLower(ffIni)
	vol := "plugins/volumetriclights.ini"
	if len(conf[ini]) == 0 || len(conf[vol]) == 0 {
		t.Fatal("missing configs", len(conf))
	}
	r.Edits = map[string]edit{ini: {conf[ini], conf[ini] + "\r\n; init test"}, vol: {conf[vol], conf[vol] + "\r\n; edited test"}}
	applyTest(t, r, "no-download")
	r = reopen(t, r.Game)
	r.Profile.Graphics.FPS = 60
	applyTest(t, r, "no-download")
	conf = openLibrary(r.Game).Configs
	if !strings.Contains(conf[ini], "FpsLimit = 60 ") || !strings.Contains(conf[ini], "; init test") || !strings.Contains(conf[vol], "; edited test") {
		t.Fatal("lost file edits")
	}
	r = reopen(t, r.Game)
	r.Edits = map[string]edit{"../private.key": {"x", "z"}}
	if _, err := r.build(context.Background(), noop, dir); err == nil {
		t.Fatal("untrusted path")
	}
}
