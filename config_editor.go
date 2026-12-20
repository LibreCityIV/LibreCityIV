package main

import (
	"fmt"
	"strings"
	"unicode/utf8"
)

type edit struct {
	Before string `json:"before"`
	After  string `json:"after"`
}

// Only the text settings of installed targets are editable. A pasted path
// or a path added to the portable record cannot extend this list.
func editable(name string) bool {
	name = strings.ToLower(name)
	if !strings.HasPrefix(name, "plugins/") || (!strings.HasSuffix(name, ".ini") && !strings.HasSuffix(name, ".cfg")) {
		return false
	}
	for _, pack := range []string{"fusion", "menu", "vol"} {
		for path := range required[pack] {
			if strings.EqualFold(name, path) {
				return true
			}
		}
	}
	if strings.EqualFold(name, ffCfg) {
		return true
	}
	for _, a := range addonRules {
		if !a.Strict {
			if f, ok := a.match(name); ok && strings.EqualFold(name, f.Path) {
				return true
			}
		}
	}
	return false
}
func validText(raw string) bool {
	return len(raw) > 0 && len(raw) <= 128*1024 && utf8.ValidString(raw) && !strings.ContainsRune(raw, 0)
}
func (r request) editConfig(p *plan, v target, old entry, draft edit) error {
	if !editable(v.name) || r.previous == nil || old.Path == "" || old.SHA != hashBytes([]byte(draft.Before)) || !validText(draft.After) {
		return fmt.Errorf("%s · %s", v.name, r.t("File changed. Reopen this folder.", "Файл изменился. Откройте папку заново."))
	}
	if (v.name == ffIni || v.name == ffCfg) && r.wasOn("solitude") != r.solitude() || r.Addons[strings.TrimPrefix(v.id, "addon:")] != "" {
		return fmt.Errorf("%s", r.t("Save file edits separately from changing this mod.", "Сохраните правки файла отдельно от замены этого мода."))
	}
	b := []byte(draft.After)
	if v.name == ffIni {
		b = r.tuneIni(b)
	}
	if v.name == ffCfg {
		b = r.tuneCfg(b)
	}
	if hashBytes(b) != old.SHA {
		p.patches[v.name] = b
		p.Changes = append(p.Changes, fileChange{old.Path, old.SHA, v.name, hashBytes(b)})
	}
	return nil
}
