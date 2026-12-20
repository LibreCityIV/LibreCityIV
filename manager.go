package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
)

const recordName = "LibreCityIV.json"
const vault = "LibreCityIV-mods/"
const ffIni = ffName + ".ini"
const ffCfg = ffName + ".cfg"

type graphics struct {
	Texture int `json:"texture"`
	Render  int `json:"render"`
	Shadow  int `json:"shadow"`
	View    int `json:"view"`
	Detail  int `json:"detail"`
	AA      int `json:"aa"`
	AO      int `json:"ao"`
	Blur    int `json:"blur"`
	FPS     int `json:"fps"`
}
type preferences struct {
	Device   string          `json:"device"`
	Model    string          `json:"model"`
	Screen   string          `json:"screen"`
	Level    int             `json:"level"`
	Graphics graphics        `json:"graphics"`
	Disabled map[string]bool `json:"disabled"`
}
type installation struct {
	Format  int                          `json:"format"`
	Version string                       `json:"version"`
	Size    string                       `json:"size"`
	Profile preferences                  `json:"profile"`
	Nexus   map[string]map[string]string `json:"nexus"`
	Managed map[string]string            `json:"managed"`
}
type library struct {
	Configs map[string]string `json:"configs,omitempty"`
	Saved   *installation     `json:"saved,omitempty"`
	Token   string            `json:"token,omitempty"`
	Game    string            `json:"game,omitempty"`
	Error   string            `json:"error,omitempty"`
}

func switchable(id string) bool {
	return id != "fusion" && id != "legacy" && slices.Contains(packOrder, id)
}
func (p preferences) valid() bool {
	g := p.Graphics
	for id := range p.Disabled {
		if !switchable(id) && addonRules[id] == nil {
			return false
		}
	}
	return len(p.Device) <= 240 && len(p.Model) <= 120 && p.Level >= 0 && p.Level <= 2 &&
		slices.Contains([]string{"phone", "fold", "tablet", "wide"}, p.Screen) &&
		g.Texture >= 0 && g.Texture <= 2 && g.Render >= 0 && g.Render <= 4 && g.Shadow >= 0 && g.Shadow <= 4 &&
		g.View >= 0 && g.View <= 100 && g.Detail >= 0 && g.Detail <= 100 && g.AA >= 0 && g.AA <= 2 &&
		(g.AO == 0 || g.AO == 1) && (g.Blur == 0 || g.Blur == 1) && g.FPS >= 30 && g.FPS <= 120
}

var validHash = regexp.MustCompile("^[0-9a-f]{64}$")

func readLibrary(raw []byte) (library, error) {
	var l library
	if raw == nil {
		return l, nil
	}
	var s installation
	bad := fmt.Errorf("LibreCityIV.json · Invalid profile / Повреждён профиль")
	if len(raw) > block || json.Unmarshal(raw, &s) != nil || s.Format != 1 || !s.Profile.valid() || !slices.Contains(cfg.Sizes, s.Size) {
		return l, bad
	}
	// Never take a destination, plugin, or a cache filename on trust from a moved game.
	for id, files := range s.Nexus {
		a := addonRules[id]
		if a == nil || len(files) == 0 || len(a.Versions) > 0 && !slices.Contains(a.Versions, s.Version) {
			return l, bad
		}
		names := map[string]bool{}
		for name, sha := range files {
			f, ok := a.match(strings.ToLower(name))
			if !ok || f.Path != name || !validHash.MatchString(sha) || ((a.Strict || strings.HasSuffix(strings.ToLower(name), ".asi")) && f.SHA != sha) {
				return l, bad
			}
			names[strings.ToLower(filepath.Base(name))] = true
		}
		for _, n := range a.Required {
			if !names[n] {
				return l, bad
			}
		}
	}
	return library{Saved: &s, Token: hashBytes(raw)}, nil
}
func (r request) off(id string) bool { return r.Profile != nil && r.Profile.Disabled[id] }
func (r request) wasOn(id string) bool {
	return r.previous != nil && r.previous.Nexus[id] != nil && !r.previous.Profile.Disabled[id]
}
func (r *request) load(raw []byte, version string) error {
	l, e := readLibrary(raw)
	if e != nil {
		return e
	}
	if r.Token != l.Token || l.Saved != nil && (r.Profile == nil || version != l.Saved.Version) {
		return fmt.Errorf("%s", r.t("The game or profile changed. Choose the folder again.", "Игра или профиль изменились. Выберите папку заново."))
	}
	if r.Profile == nil {
		return nil
	}
	if !r.Profile.valid() {
		return fmt.Errorf("%s", r.t("Check graphics settings.", "Проверьте настройки графики."))
	}
	r.previous = l.Saved
	r.Lite = r.off("various")
	if r.imported == nil {
		r.imported = map[string]target{}
	}
	for id := range r.Addons {
		if r.off(id) {
			return fmt.Errorf("Nexus · %s", id)
		}
	}
	if r.previous == nil {
		return nil
	}
	for id, files := range r.previous.Nexus {
		if r.Addons[id] != "" || r.off(id) {
			continue
		}
		for name, sha := range files {
			if _, exists := r.imported[name]; exists {
				return fmt.Errorf("Nexus · %s", name)
			}
			r.imported[name] = target{name, sha, "", "addon:" + id}
		}
	}
	return nil
}
func (r request) solitude() bool {
	return r.Addons["solitude"] != "" || r.previous != nil && r.previous.Nexus["solitude"] != nil && !r.off("solitude")
}

func (r request) graphicsOptions() string {
	if r.Profile == nil {
		return cfg.Options
	}
	g := r.Profile.Graphics
	return fmt.Sprintf("-novblank -texturequality %d -renderquality %d -shadowquality %d -viewdistance %d -detailquality %d", g.Texture, g.Render, g.Shadow, g.View, g.Detail)
}
func setNumber(raw []byte, key string, value int) []byte {
	exp := regexp.MustCompile("(?im)^([ \\t]*" + regexp.QuoteMeta(key) + "[ \\t]*=[ \\t]*)-?[0-9]+")
	return exp.ReplaceAll(raw, []byte("${1}"+strconv.Itoa(value)))
}
func (r request) tuneCfg(b []byte) []byte {
	if r.Profile == nil {
		return b
	}
	g := r.Profile.Graphics
	for key, v := range map[string]int{"MotionBlur": g.Blur, "AmbientOcclusion": g.AO, "Antialiasing": g.AA, "FpsLimitPreset": 1} {
		b = setNumber(b, key, v)
	}
	return b
}
func (r request) tuneIni(b []byte) []byte {
	if r.Profile == nil {
		return b
	}
	return setNumber(b, "FpsLimit", r.Profile.Graphics.FPS)
}
func vaultName(sum string) string { return vault + sum + ".bin" }
func (r request) managed(f entry) bool {
	return r.previous != nil && f.SHA != "" && r.previous.Managed[strings.ToLower(f.Path)] == f.SHA
}

// A disabled Nexus mod lives outside the loader's search path. The file is
// copied and verified before the active copy is backed up. Re-enabling works
// offline even on another device, without keeping the original archive URI.
func (r request) retire(p *plan, have map[string]entry, wants []target) error {
	if r.previous == nil {
		return nil
	}
	still := map[string]bool{}
	for _, v := range wants {
		still[strings.ToLower(v.name)] = true
	}
	for id, files := range r.previous.Nexus {
		if !r.wasOn(id) {
			continue
		}
		for name, sum := range files {
			key := strings.ToLower(name)
			old := have[key]
			if r.off(id) {
				if !r.managed(old) || old.SHA != sum {
					return fmt.Errorf("%s · %s", oldOrName(old.Path, name), r.t("File changed. Restore it or choose its archive again before disabling.", "Файл изменился. Перед отключением восстановите файл или снова выберите архив."))
				}
				dest := vaultName(sum)
				if !slices.ContainsFunc(p.Changes, func(c fileChange) bool { return c.Path == dest }) {
					p.Changes = append(p.Changes, fileChange{dest, "", "@" + old.Path, sum})
				}
			}
			if !still[key] && r.managed(old) {
				p.Changes = append(p.Changes, fileChange{Path: old.Path, Old: old.SHA})
				delete(have, key)
			}
		}
	}
	for _, v := range targets(p.Version) {
		key := strings.ToLower(v.name)
		if !switchable(v.pack) || !r.off(v.pack) || still[key] {
			continue
		}
		if old := have[key]; (old.SHA == v.sha || editable(v.name)) && r.managed(old) {
			p.Changes = append(p.Changes, fileChange{Path: old.Path, Old: old.SHA})
			delete(have, key)
		}
	}
	return nil
}
func oldOrName(old, name string) string {
	if old != "" {
		return old
	}
	return name
}

func (r request) restoreSource(v target) (string, error) {
	if !strings.HasPrefix(v.id, "addon:") {
		return v.name, nil
	}
	id := strings.TrimPrefix(v.id, "addon:")
	if r.Addons[id] != "" || r.imported[v.name].name == "" {
		return v.name, nil
	}
	if r.wasOn(id) {
		return "", fmt.Errorf("%s · %s", titles[id], r.t("Select the archive again to restore missing files.", "Для восстановления файлов выберите архив заново."))
	}
	return "@" + vaultName(v.sha), nil
}
func (r request) remember(p *plan, output string) error {
	if r.Profile == nil {
		return nil
	}
	s := installation{1, p.Version, r.Size, *r.Profile, map[string]map[string]string{}, map[string]string{}}
	if r.previous != nil {
		for id, files := range r.previous.Nexus {
			s.Nexus[id] = files
		}
	}
	for id := range r.Addons {
		if r.Choices["addon:"+id] == "keep" {
			continue
		}
		files := map[string]string{}
		for path, v := range r.imported {
			if v.id == "addon:"+id {
				files[path] = v.sha
			}
		}
		s.Nexus[id] = files
	}
	for _, v := range r.withAddons(p.Version) {
		k := strings.ToLower(v.name)
		if p.original[k] == v.sha || p.original[k] != "" && r.previous != nil && r.previous.Managed[k] == p.original[k] {
			s.Managed[k] = p.original[k]
		}
	}
	for _, c := range p.Changes {
		if c.Source != "" && !strings.HasPrefix(c.Path, vault) && c.Source != "commandline.txt" {
			s.Managed[strings.ToLower(c.Path)] = c.SHA
			if _, changed := r.Edits[strings.ToLower(c.Path)]; changed {
				for _, files := range s.Nexus {
					if files[c.Source] != "" {
						files[c.Source] = c.SHA
					}
				}
			}
		}
	}
	if r.previous != nil {
		for id, files := range r.previous.Nexus {
			if !r.previous.Profile.Disabled[id] {
				continue
			}
			for _, sum := range files {
				path := vaultName(sum)
				if slices.ContainsFunc(p.Changes, func(c fileChange) bool { return c.Path == path }) {
					continue
				}
				if !r.off(id) && r.Addons[id] == "" {
					p.Changes = append(p.Changes, fileChange{Path: path, Old: sum})
				}
			}
		}
	}
	raw, e := json.MarshalIndent(s, "", "  ")
	if e != nil {
		return e
	}
	if _, e = readLibrary(raw); e != nil {
		return e
	}
	if hashBytes(raw) == r.Token {
		return nil
	}
	if e = os.WriteFile(filepath.Join(output, recordName), raw, 0600); e != nil {
		return e
	}
	p.Changes = append(p.Changes, fileChange{recordName, r.Token, recordName, hashBytes(raw)})
	return nil
}

func (r request) finish(ctx context.Context, p *plan, output string) error {
	for i, c := range p.Changes {
		if strings.HasPrefix(c.Source, "@") {
			if r.sourceRoot != "" {
				src := strings.TrimPrefix(c.Source, "@")
				if err := verifyOriginal(r.sourceRoot, fileChange{Path: src, Old: c.SHA}); err != nil {
					return err
				}
				dest := filepath.Join(output, c.Path)
				if err := os.MkdirAll(filepath.Dir(dest), 0700); err != nil {
					return err
				}
				if err := copyImport(ctx, filepath.Join(r.sourceRoot, src), dest, c.SHA); err != nil {
					return err
				}
				p.Changes[i].Source = c.Path
			}
			continue
		}
		if c.Source == ffIni && r.Profile != nil {
			file := filepath.Join(output, ffIni)
			b, err := os.ReadFile(file)
			if err != nil {
				return err
			}
			b = r.tuneIni(b)
			if err = os.WriteFile(file, b, 0600); err != nil {
				return err
			}
			p.Changes[i].SHA = hashBytes(b)
		}
	}
	return r.remember(p, output)
}
func verifyOriginal(root string, c fileChange) error {
	if !filepath.IsLocal(c.Path) {
		return fmt.Errorf("invalid · %s", c.Path)
	}
	current := root
	for _, part := range strings.Split(c.Path, "/") {
		current = filepath.Join(current, part)
		info, err := os.Lstat(current)
		if os.IsNotExist(err) && c.Old == "" {
			return nil
		}
		if err != nil {
			return err
		}
		if info.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("link · %s", c.Path)
		}
	}
	sum, err := digest(current)
	if err != nil || sum != c.Old {
		return fmt.Errorf("changed · %s", c.Path)
	}
	return nil
}

func (r request) isOverlay(name, sum string) bool {
	if r.previous != nil {
		for id, files := range r.previous.Nexus {
			if r.wasOn(id) && files[name] == sum {
				return true
			}
		}
	}
	return false
}
