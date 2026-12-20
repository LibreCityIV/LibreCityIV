package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
)

//go:embed profiles/nexus.json
var nexusData []byte

type addonRule struct {
	ID                 string
	Versions, Required []string
	Strict             bool
	files              map[string]entry
}

var addonRules = func() map[string]*addonRule {
	var all []*addonRule
	if err := json.Unmarshal(nexusData, &all); err != nil {
		panic(err)
	}
	out := map[string]*addonRule{}
	for _, a := range all {
		a.files = map[string]entry{}
		out[a.ID] = a
	}
	return out
}()

// The audited manifest supplies destinations and reference hashes, never
// the names in an untrusted archive. Don't overwrite the base PC timecycle.
func registerAddon(id, name, sum string) {
	// Only the three shared IDE paths can participate in the interiors overlay.
	switch strings.ToLower(name) {
	case "update/pc/data/maps/interiors/generic/bars_1.ide", "update/pc/data/maps/interiors/generic/indust_1.ide", "update/pc/data/maps/interiors/mission/level_1.ide":
		id = "interiors"
	}
	a := addonRules[id]
	if a == nil {
		return
	}
	low := strings.ToLower(name)
	if !strings.HasPrefix(low, "plugins/") && !strings.HasPrefix(low, "update/") {
		return
	}
	key := path.Base(low)
	if id == "solitude" || strings.HasSuffix(low, ".ide") {
		key = low
	}
	if id == "loadout" && strings.HasPrefix(low, "plugins/libertyloadout/") {
		key = strings.TrimPrefix(low, "plugins/")
	}
	if _, found := a.files[key]; found {
		panic("ambiguous addon manifest: " + name)
	}
	a.files[key] = entry{name, sum}
}
func (a *addonRule) match(name string) (entry, bool) {
	if a.ID == "solitude" || a.ID == "loadout" || strings.HasSuffix(name, ".ide") {
		for suffix, f := range a.files {
			if name == suffix || strings.HasSuffix(name, "/"+suffix) {
				return f, true
			}
		}
		return entry{}, false
	}
	key := path.Base(name)
	if a.ID == "glass" && key == "projectglass.img" {
		key = "project.glass.img"
	}
	f, ok := a.files[key]
	return f, ok
}
func (r request) importHashes() map[string]string {
	hashes := map[string]string{}
	for k, v := range r.imported {
		hashes[k] = v.sha
	}
	return hashes
}

type cancellable struct {
	context.Context
	src io.Reader
}

func (c cancellable) Read(p []byte) (int, error) {
	if e := c.Err(); e != nil {
		return 0, e
	}
	return c.src.Read(p)
}

func (r *request) readAddons(ctx context.Context, version, folder string) error {
	if len(r.Addons) == 0 {
		return nil
	}
	if !supported(version) {
		return fmt.Errorf("%s", r.t("This edition supports graphics settings only. Remove the mod archives to continue.", "Уберите архивы модов. Для этой версии доступны только настройки."))
	}
	r.imported = map[string]target{}
	r.importRoot = folder
	var total int64
	for id, filename := range r.Addons {
		a := addonRules[id]
		if a == nil || !filepath.IsAbs(filename) {
			return fmt.Errorf("Nexus · %s", r.t("Choose a local archive.", "Выберите локальный архив."))
		}
		if len(a.Versions) > 0 && !slices.Contains(a.Versions, version) {
			return fmt.Errorf("%s · %s", titles[id], r.t("This mod does not support your copy of GTA IV. Remove its archive to continue.", "Мод не поддерживает ваше издание GTA IV. Уберите его архив, чтобы продолжить."))
		}
		seen := map[string]bool{}
		err := readArchive(ctx, filename, func(name string, size int64, in io.Reader) error {
			f, ok := a.match(name)
			if !ok {
				return nil
			}
			dest := f.Path
			if _, exists := r.imported[dest]; exists {
				return fmt.Errorf("%s · %s", path.Base(dest), r.t("Choose an archive with one variant.", "Выберите архив с одним вариантом мода."))
			}
			if size <= 0 || size > maxLocal-total {
				return fmt.Errorf("2 GiB")
			}
			total += size
			outpath := filepath.Join(folder, dest)
			if err := os.MkdirAll(filepath.Dir(outpath), 0700); err != nil {
				return err
			}
			out, err := os.OpenFile(outpath, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
			if err != nil {
				return err
			}
			h := sha256.New()
			n, err := io.Copy(io.MultiWriter(out, h), cancellable{ctx, in})
			closed := out.Close()
			if err != nil {
				return err
			}
			if closed != nil {
				return closed
			}
			if n != size {
				return fmt.Errorf("size · %s", dest)
			}
			sum := fmt.Sprintf("%x", h.Sum(nil))
			ext := strings.ToLower(path.Ext(dest))
			if (a.Strict || ext == ".asi") && sum != f.SHA {
				return fmt.Errorf("%s", r.t("The files didn’t match. Choose another archive or click Remove.", "Файлы не совпали. Выберите другой архив или нажмите «Убрать»."))
			}
			r.imported[dest] = target{dest, sum, "", "addon:" + id}
			seen[strings.ToLower(path.Base(dest))] = true
			return nil
		})
		if err != nil {
			return fmt.Errorf("%s · %w", titles[id], err)
		}
		for _, need := range a.Required {
			if !seen[need] {
				return fmt.Errorf("%s · %s %s", titles[id], r.t("Wrong archive. Missing", "Не тот архив. Нет файла"), need)
			}
		}
	}
	return nil
}
func (r request) config() []byte {
	data := cfg.Cfg
	if r.solitude() {
		data = strings.Replace(data, "[MAIN]\r\n", "[MAIN]\r\nBloom=1\r\n", 1)
		data = strings.Replace(data, "[MISC]\r\n", "[FOG]\r\nVolumetricFog=1\r\n[MISC]\r\nDistantLights=1\r\nConsoleGamma=1\r\nSunShafts=1\r\nScreenFilter=5\r\n", 1)
	}
	return r.tuneCfg([]byte(data))
}
func (r request) withAddons(version string) []target {
	out := targets(version)
	out = slices.DeleteFunc(out, func(v target) bool { return r.off(v.pack) || r.Lite && v.pack == "various" })
	for i, v := range out {
		if v.name == ffCfg {
			out[i].sha = hashBytes(r.config())
		}
	}
	if len(r.imported) == 0 {
		return out
	}
	overrides := map[string]bool{}
	for i, v := range out {
		if local, ok := r.imported[v.name]; ok {
			out[i] = local
			overrides[v.name] = true
		}
		if r.solitude() {
			switch v.name {
			case ffName + ".ini":
				out[i].id = "addon:solitude"
				out[i].sha = required["solitude-config"][v.name]
			case ffName + ".cfg":
				out[i].id = "addon:solitude"
				out[i].sha = hashBytes(r.config())
			}
		}
	}
	for k, v := range r.imported {
		if !overrides[k] {
			out = append(out, v)
		}
	}
	slices.SortFunc(out, func(a, b target) int { return strings.Compare(a.name, b.name) })
	return out
}
func (r request) stageImports(ctx context.Context, p *plan, output string) error {
	if len(r.imported) == 0 {
		return nil
	}
	for _, c := range p.Changes {
		dst := filepath.Join(output, c.Source)
		if c.Source == ffName+".ini" && c.SHA == required["solitude-config"][c.Source] {
			b, err := os.ReadFile(dst)
			if err != nil {
				return err
			}
			b = regexp.MustCompile(`(?m)^(SunShaftsDecay\s*=\s*)[0-9.]+`).ReplaceAll(b, []byte("${1}0.86"))
			if hashBytes(b) != c.SHA || !bytes.Contains(b, []byte("SunShaftsDensity = 0.9")) {
				return fmt.Errorf("Solitude · INI")
			}
			if err = os.WriteFile(dst, b, 0600); err != nil {
				return err
			}
		}
		if local, ok := r.imported[c.Source]; !ok || local.sha != c.SHA || r.Addons[strings.TrimPrefix(local.id, "addon:")] == "" {
			continue
		}
		if err := os.MkdirAll(filepath.Dir(dst), 0700); err != nil {
			return err
		}
		if err := copyImport(ctx, filepath.Join(r.importRoot, c.Source), dst, c.SHA); err != nil {
			return err
		}
	}
	return nil
}
func copyImport(ctx context.Context, from, to, sum string) error {
	in, err := os.Open(from)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.OpenFile(to, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0600)
	if err != nil {
		return err
	}
	h := sha256.New()
	_, err = io.Copy(io.MultiWriter(out, h), cancellable{ctx, in})
	closed := out.Close()
	if err != nil {
		return err
	}
	if fmt.Sprintf("%x", h.Sum(nil)) != sum {
		return fmt.Errorf("SHA-256 · %s", path.Base(to))
	}
	return closed
}
