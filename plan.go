package main

import (
	_ "embed"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"path"
	"slices"
	"sort"
	"strings"
)

//go:embed catalog/files.tsv
var table string

//go:embed catalog/mods.json
var mods []byte

//go:embed catalog/audit.json
var audit []byte

type entry struct {
	Path string `json:"path"`
	SHA  string `json:"sha"`
}
type fileChange struct {
	Path   string `json:"path"`
	Old    string `json:"old"`
	Source string `json:"source"`
	SHA    string `json:"sha"`
}
type group struct {
	ID      string   `json:"id"`
	Name    string   `json:"name"`
	Kind    string   `json:"kind"`
	Paths   []string `json:"paths"`
	Same    int      `json:"same"`
	Missing int      `json:"missing"`
}
type review struct {
	Revision string   `json:"revision"`
	Groups   []*group `json:"groups"`
	Changed  bool     `json:"changed"`
}
type plan struct {
	Version   string       `json:"version"`
	Basic     bool         `json:"basic"`
	Review    *review      `json:"review,omitempty"`
	Changes   []fileChange `json:"changes"`
	Custom    bool         `json:"custom"`
	need      map[string]bool
	line      []byte
	skipLight bool
	original  map[string]string
	patches   map[string][]byte
}

var titles = map[string]string{
	"legacy":       "FusionFix Legacy Addon",
	"console-peds": "Console Peds", "console-anims": "Console Anims",
	"fusion": "FusionFix", "loader": "Ultimate ASI Loader",
	"vol": "Volumetric Lights", "menu": "Console Select Menu IV",
	"console-fences": "Console Visuals · Fences", "console-vegetation": "Console Visuals · Vegetation",
	"upscale": "FoldFSR / DLSS-IV", "lighting": "FusionFix · G5 / Solitude",
	"config": "FusionFix", "radar": "HQ Map",
}
var known = map[string]string{}
var light = map[string]bool{}

func init() {
	var catalog []struct{ ID, Name string }
	var meta struct {
		Light []string `json:"ff_g5_overlap"`
	}
	if json.Unmarshal(mods, &catalog) != nil || json.Unmarshal(audit, &meta) != nil {
		panic("catalog")
	}
	for _, m := range catalog {
		if titles[m.ID] == "" {
			titles[m.ID] = m.Name
		}
	}
	for _, p := range meta.Light {
		light[strings.ToLower(p)] = true
	}
	reader := csv.NewReader(strings.NewReader(table))
	reader.Comma = '\t'
	rows, err := reader.ReadAll()
	if err != nil {
		panic(err)
	}
	for _, r := range rows[1:] {
		known[strings.ToLower(r[0])] = r[2]
		registerAddon(r[2], r[0], r[1])
	}
}
func isMod(file string) bool {
	name := strings.ToLower(file)
	if strings.HasSuffix(name, ".bak") || strings.Contains(name, ".before-libre") || strings.HasPrefix(path.Base(name), ".lc-") {
		return false
	}
	root, _, nested := strings.Cut(name, "/")
	if nested {
		switch root {
		case "plugins", "update", "mods", "scripts", "cleo":
			return true
		}
		return name == "pc/textures/console_select_menu.wtd"
	}
	switch name {
	case "mtlx.dll", "binkw32.dll", "launc.dll", "socialclub.dll", "steam_api.dll", "steam_api64.dll", "paul.dll", "d3dx9_30.dll", "d3dx9_31.dll", "d3dx9_43.dll", "openal32.dll", "wrap_oal.dll":
		return false
	}
	switch path.Ext(name) {
	case ".dll", ".asi", ".ini", ".cfg", ".cleo", ".cs", ".lua":
		return name != "settings.cfg"
	}
	return false
}
func extraID(key string) string {
	if strings.HasPrefix(key, "plugins/dlss-iv.") {
		return "upscale"
	}
	if id := known[key]; id != "" && titles[id] != "" {
		return "catalog:" + id
	}
	parts := strings.Split(key, "/")
	if len(parts) > 2 && parts[0] == "update" {
		return "folder:" + strings.Join(parts[:2], "/")
	}
	if len(parts) > 2 {
		return "file:" + strings.Join(parts[:2], "/")
	}
	return "file:" + strings.TrimSuffix(key, path.Ext(key))
}
func titleFor(id, filename string) string {
	if t := titles[strings.TrimPrefix(strings.TrimPrefix(id, "addon:"), "catalog:")]; t != "" {
		return t
	}
	parts := strings.Split(filename, "/")
	if len(parts) > 2 {
		return parts[1]
	}
	return path.Base(filename)
}

type target struct{ name, sha, pack, id string }

func targets(version string) []target {
	if !supported(version) {
		return nil
	}
	var out []target
	for _, pack := range packOrder {
		if pack == "menu" && legacy(version) || pack == "legacy" && !legacy(version) {
			continue
		}
		for name, sum := range required[pack] {
			// The Legacy Addon supplies the same loader as xlive.dll.
			if legacy(version) && name == "dinput8.dll" {
				continue
			}
			id := pack
			switch {
			case name == "dinput8.dll" || name == "xlive.dll":
				id = "loader"
			case light[strings.ToLower(name)]:
				id = "lighting"
			case name == ffName+".ini":
				id = "config"
			}
			out = append(out, target{name, sum, pack, id})
		}
	}
	out = append(out, target{ffName + ".cfg", hashBytes([]byte(cfg.Cfg)), "", "config"})
	sort.Slice(out, func(i, j int) bool { return out[i].name < out[j].name })
	return out
}

// Review and commit are separate scans. Only an exact match of input, options and
// file hashes can authorize a replacement. A client submits group IDs, never paths.
func (r request) decide(files []entry, raw []byte, exe, version string) (*plan, error) {
	line, err := r.command(raw)
	if err != nil {
		return nil, err
	}
	p := &plan{Version: version, Basic: !supported(version), need: map[string]bool{}, line: line, Changes: []fileChange{}}
	sort.Slice(files, func(i, j int) bool { return files[i].Path < files[j].Path })
	have := map[string]entry{}
	spelling := map[string]string{}
	for _, f := range files {
		key := strings.ToLower(f.Path)
		if !isMod(key) && key != "commandline.txt" {
			continue
		}
		if path.Clean(key) != key || strings.HasPrefix(key, "/") || strings.HasPrefix(key, "..") || strings.ContainsAny(key, "\\:\r\n") || have[key].Path != "" || len(f.SHA) != 64 {
			return nil, fmt.Errorf("conflict · %s", f.Path)
		}
		have[key] = f
		for d := path.Dir(f.Path); d != "."; d = path.Dir(d) {
			spelling[strings.ToLower(d)] = d
		}
	}
	actual := func(name string) string {
		for d := path.Dir(name); d != "."; d = path.Dir(d) {
			if s := spelling[strings.ToLower(d)]; s != "" {
				return s + name[len(d):]
			}
		}
		return name
	}
	input, _ := json.Marshal([]any{files, hashBytes(raw), r.Game, r.Destination, r.Size, r.Copy, r.Lite, r.Profile, r.Token, r.Edits, exe, version})
	// Android restages picked URIs in a new directory on each pass. Bind the
	// revision to the content and the mod IDs instead of temporary paths.
	var ids []string
	for id := range r.Addons {
		ids = append(ids, id)
	}
	slices.Sort(ids)
	selection, _ := json.Marshal(ids)
	extra, _ := json.Marshal(r.importHashes())
	rev := hashBytes(append(append(input, selection...), extra...))
	groups := map[string]*group{}
	get := func(id, name, kind string) *group {
		if groups[id] == nil {
			groups[id] = &group{ID: id, Name: titleFor(id, name), Kind: kind, Paths: []string{}}
		}
		return groups[id]
	}
	cmd := have["commandline.txt"]
	delete(have, "commandline.txt")
	if hashBytes(line) != cmd.SHA {
		dest := cmd.Path
		if dest == "" {
			dest = "commandline.txt"
		}
		p.Changes = append(p.Changes, fileChange{dest, cmd.SHA, "commandline.txt", hashBytes(line)})
	}
	var choices = map[string][]fileChange{}
	missing := map[string]int{}
	alias := map[string]string{}
	for _, key := range packOrder {
		for from, to := range pins[key].Renamed {
			alias[to] = strings.ToLower(from)
		}
	}
	// An ASI already installed at the root or in scripts must not be loaded
	// twice. Prefer its existing location. Additional copies are quarantined.
	duplicates := map[string]bool{}
	sources := map[string]string{}
	// Reuse a uniquely named IMG installed in a differently named overloader folder.
	locations := map[string][]string{}
	for n := range have {
		if strings.HasPrefix(n, "update/") && strings.HasSuffix(n, ".img") {
			locations[path.Base(n)] = append(locations[path.Base(n)], n)
		}
	}
	p.original = map[string]string{}
	p.patches = map[string][]byte{}
	for k, v := range have {
		p.original[k] = v.SHA
	}
	wants := r.withAddons(version)
	if err := r.retire(p, have, wants); err != nil {
		return nil, err
	}
	edited := 0
	for _, want := range wants {
		sources[want.name] = want.pack
		key := strings.ToLower(want.name)
		if orig := alias[want.name]; orig != "" && have[orig].Path != "" && have[key].Path == "" {
			key = orig
		}
		if strings.HasPrefix(want.id, "addon:") && strings.HasSuffix(key, ".img") && have[key].Path == "" {
			if list := locations[path.Base(key)]; len(list) == 1 && have[list[0]].Path != "" {
				key = list[0]
			}
		}
		if strings.HasSuffix(key, ".asi") {
			for _, other := range []string{path.Base(key), "scripts/" + path.Base(key)} {
				if have[other].Path == "" {
					continue
				}
				if have[key].Path == "" {
					key = other
				} else {
					duplicates[other] = true
				}
			}
		}
		old := have[key]
		delete(have, key)
		dst := actual(want.name)
		if d, ok := r.Edits[key]; ok {
			if err := r.editConfig(p, want, old, d); err != nil {
				return nil, err
			}
			edited++
			continue
		}
		if r.managed(old) && editable(want.name) && want.name != ffIni && want.name != ffCfg && r.Addons[strings.TrimPrefix(want.id, "addon:")] == "" {
			continue
		}
		if old.Path != "" && r.managed(old) && (want.name == ffIni || want.name == ffCfg) && r.solitude() == r.wasOn("solitude") {
			buf := r.localIni
			if want.name == ffCfg {
				buf = r.localCfg
			}
			if hashBytes(buf) == old.SHA {
				if want.name == ffCfg {
					buf = r.tuneCfg(buf)
				} else {
					buf = r.tuneIni(buf)
				}
				if hashBytes(buf) != old.SHA {
					p.patches[want.name] = buf
					p.Changes = append(p.Changes, fileChange{old.Path, old.SHA, want.name, hashBytes(buf)})
				}
				continue
			}
		}
		if old.Path == "" {
			missing[want.id]++
		} else {
			dst = old.Path
			if old.SHA == want.sha {
				if !r.managed(old) {
					get(want.id, dst, "same").Same++
				}
				continue
			}
			if r.managed(old) && (want.name == ffCfg || want.name == ffIni || r.isOverlay(want.name, old.SHA) || strings.HasPrefix(want.id, "addon:")) {
				src, err := r.restoreSource(want)
				if err != nil {
					return nil, err
				}
				change := fileChange{dst, old.SHA, src, want.sha}
				if strings.HasPrefix(want.id, "addon:") {
					choices[want.id] = append(choices[want.id], change)
					continue
				}
				p.Changes = append(p.Changes, change)
				if want.pack != "" {
					p.need[want.pack] = true
				}
				continue
			}
			g := get(want.id, dst, "same")
			g.Kind = "overlap"
			g.Paths = append(g.Paths, dst)
		}
		src := want.name
		if old.Path == "" || r.Choices[want.id] == "replace" && r.Revision == rev {
			src, err = r.restoreSource(want)
			if err != nil {
				return nil, err
			}
		}
		change := fileChange{dst, old.SHA, src, want.sha}
		if old.Path != "" || strings.HasPrefix(want.id, "addon:") {
			choices[want.id] = append(choices[want.id], change)
		} else {
			p.Changes = append(p.Changes, change)
			if want.pack != "" {
				p.need[want.pack] = true
			}
		}
	}
	if edited != len(r.Edits) {
		return nil, fmt.Errorf("%s", r.t("Save edits before disabling the mod.", "Сохраните правки файла перед отключением мода."))
	}
	// Do not mix the missing half of a selected addon into an existing
	// version if the player elects to keep it. A new addon needs no prompt.
	for id, list := range choices {
		if strings.HasPrefix(id, "addon:") && (groups[id] == nil || groups[id].Kind == "same") {
			p.Changes = append(p.Changes, list...)
			for _, change := range list {
				if pack := sources[change.Source]; pack != "" {
					p.need[pack] = true
				}
			}
			delete(choices, id)
		}
	}
	for key, f := range have {
		id := extraID(key)
		kind := "extra"
		if !p.Basic {
			// Flag an existing edition-specific mod before enabling it.
			for _, k := range []string{"menu", "legacy"} {
				if (k == "menu") != legacy(version) {
					continue
				}
				for installed := range required[k] {
					if strings.EqualFold(installed, key) {
						id = "catalog:" + k
						kind = "incompatible"
					}
				}
			}
		}
		if duplicates[key] || kind != "incompatible" && !p.Basic && strings.HasSuffix(key, ".dll") && f.SHA == required["fusion"]["dinput8.dll"] {
			kind = "duplicate"
		}
		g := get(id, f.Path, kind)
		if strings.HasPrefix(id, "file:") && strings.HasSuffix(key, ".asi") {
			g.Name = path.Base(f.Path)
		}
		if (kind == "duplicate" || kind == "incompatible") && g.Kind != "duplicate" {
			g.Kind = kind
		}
		g.Paths = append(g.Paths, f.Path)
		choices[id] = append(choices[id], fileChange{Path: f.Path, Old: f.SHA})
	}
	revInfo := &review{Revision: rev, Changed: r.Revision != "" && r.Revision != rev}
	for id, g := range groups {
		g.Missing = missing[id]
		slices.Sort(g.Paths)
		revInfo.Groups = append(revInfo.Groups, g)
	}
	ranks := map[string]int{"duplicate": 0, "incompatible": 0, "overlap": 1, "extra": 2, "same": 3}
	sort.Slice(revInfo.Groups, func(i, j int) bool {
		a, b := revInfo.Groups[i], revInfo.Groups[j]
		if a.Kind == b.Kind {
			return a.ID < b.ID
		}
		return ranks[a.Kind] < ranks[b.Kind]
	})
	if ((len(groups) > 0 || p.Basic && r.previous == nil) && r.Revision != rev) || revInfo.Changed {
		p.Review = revInfo
		return p, nil
	}
	for _, g := range revInfo.Groups {
		if g.Kind == "same" {
			continue
		}
		action := r.Choices[g.ID]
		if action == "keep" && g.Kind != "duplicate" {
			// Keep the entire optional group together. Fill absent mandatory files
			// from the base profile only (never mix in half an incoming preset).
			if strings.HasPrefix(g.ID, "addon:") {
				if g.ID == "addon:solitude" {
					p.skipLight = true
				}
				for _, change := range choices[g.ID] {
					if change.Old != "" {
						continue
					}
					for _, base := range targets(version) {
						if base.name != change.Source || r.off(base.pack) || (r.Lite && base.pack == "various") {
							continue
						}
						change.SHA = base.sha
						if base.name == ffCfg {
							change.SHA = hashBytes(r.tuneCfg([]byte(cfg.Cfg)))
						}
						p.Changes = append(p.Changes, change)
						if base.pack != "" {
							p.need[base.pack] = true
						}
					}
				}
			}
			if g.Kind == "overlap" || g.Kind == "incompatible" {
				p.Custom = true
			}
			continue
		}
		if (g.Kind == "overlap" && action != "replace") || (g.Kind != "overlap" && action != "omit") {
			p.Review = revInfo
			return p, nil
		}
		for _, change := range choices[g.ID] {
			p.Changes = append(p.Changes, change)
			if change.Source != "" {
				if pack := sources[change.Source]; pack != "" {
					p.need[pack] = true
				}
			}
		}
	}
	slices.SortFunc(p.Changes, func(a, b fileChange) int { return strings.Compare(a.Path, b.Path) })
	return p, nil
}
