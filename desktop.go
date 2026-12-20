//go:build !android

package main

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path"
	"path/filepath"
	"slices"
	"strings"
)

type gameFile struct {
	from, name string
	size       int64
}
type install struct {
	root    string
	files   []gameFile
	bytes   int64
	cmd     []byte
	record  []byte
	exeHash string
	version string
}

func exists(path string) bool { _, err := os.Lstat(path); return err == nil }
func within(sub, root string) bool {
	rel, err := filepath.Rel(root, sub)
	return err == nil && filepath.IsLocal(rel)
}
func canon(p string) (string, error) {
	path, err := filepath.Abs(p)
	if err != nil {
		return "", err
	}
	return filepath.EvalSymlinks(path)
}
func (r request) inspect() (install, error) {
	var g install
	root, err := canon(r.Game)
	if err != nil {
		return g, err
	}
	if strings.EqualFold(filepath.Base(root), "GTAIV.exe") {
		root = filepath.Dir(root)
	}
	if exists(filepath.Join(root, "GTAIV", "GTAIV.exe")) && !exists(filepath.Join(root, "GTAIV.exe")) {
		root = filepath.Join(root, "GTAIV")
	}
	g.root = root
	entries, err := os.ReadDir(root)
	if err != nil {
		return g, err
	}
	roots := map[string]string{}
	for _, d := range entries {
		low := strings.ToLower(d.Name())
		if roots[low] != "" {
			return g, fmt.Errorf("duplicate · %s", d.Name())
		}
		roots[low] = d.Name()
	}
	for _, name := range []string{"gtaiv.exe", "common", "pc"} {
		if roots[name] == "" {
			return g, fmt.Errorf("%s %s. %s", r.t("Missing", "Отсутствует"), name, r.t("Choose a complete GTA IV installation.", "Выберите полную установку GTA IV."))
		}
	}
	if roots["orig_socialclub.dll"] != "" || roots["local_save.txt"] != "" {
		return g, fmt.Errorf("%s", r.t("Use an installation with the original launcher files.", "Укажите установку с оригинальными файлами запуска."))
	}
	g.record, err = smallFile(root, recordName)
	if err != nil {
		return g, err
	}
	topDirs := " librecityiv-mods common pc tlad tbogt redistributables installers rgsc plugins scripts update cleo mods "
	seen := map[string]bool{}
	for _, entry := range entries {
		name := entry.Name()
		low := strings.ToLower(name)
		if strings.HasPrefix(low, ".") {
			continue
		}
		path := filepath.Join(root, name)
		if entry.Type()&os.ModeSymlink != 0 {
			return g, fmt.Errorf("%s · %s", r.t("Link", "Ссылка"), name)
		}
		if low == "commandline.txt" {
			meta, err := entry.Info()
			if err != nil {
				return g, err
			}
			if !meta.Mode().IsRegular() || meta.Size() > 65536 {
				return g, fmt.Errorf("commandline.txt")
			}
			g.files = append(g.files, gameFile{path, name, meta.Size()})
			g.cmd, err = os.ReadFile(path)
			if err != nil {
				return g, err
			}
			continue
		}
		if entry.IsDir() {
			if !strings.Contains(topDirs, " "+low+" ") {
				continue
			}
		} else if low != strings.ToLower(recordName) && !strings.Contains(" gtaiv.exe playgtaiv.exe launchgtaiv.exe gtaencoder.exe metadata.dat title.rgl ", " "+low+" ") &&
			!strings.HasSuffix(low, ".dll") && !isMod(low) {
			continue
		}
		err := filepath.WalkDir(path, func(src string, d fs.DirEntry, err error) error {
			if err != nil {
				return err
			}
			rel, _ := filepath.Rel(root, src)
			key := strings.ToLower(filepath.ToSlash(rel))
			n := strings.ToLower(d.Name())
			if strings.HasPrefix(n, ".") || strings.HasSuffix(n, ".bak") || n == "thumbs.db" || n == "desktop.ini" || strings.HasPrefix(n, "sgta4") ||
				n == "savegames" || n == "saves" || n == "backups" || strings.HasSuffix(n, ".log") || strings.HasSuffix(n, ".dmp") {
				if d.IsDir() {
					return filepath.SkipDir
				}
				return nil
			}
			if seen[key] || d.Type()&os.ModeSymlink != 0 || strings.ContainsAny(rel, "\r\n:") {
				return fmt.Errorf("invalid · %s", rel)
			}
			seen[key] = true
			if d.IsDir() {
				return nil
			}
			info, err := d.Info()
			if err != nil {
				return err
			}
			if !info.Mode().IsRegular() {
				return fmt.Errorf("invalid · %s", rel)
			}
			g.files = append(g.files, gameFile{src, rel, info.Size()})
			g.bytes += info.Size()
			return nil
		})
		if err != nil {
			return g, err
		}
	}
	for _, key := range []string{"gtaiv.exe", "common/data/gta.dat", "pc/models/cdimages/vehicles.img", "pc/audio"} {
		matched := false
		for _, item := range g.files {
			name := strings.ToLower(filepath.ToSlash(item.name))
			if item.size > 0 && (name == key || key == "pc/audio" && strings.HasPrefix(name, "pc/audio/")) {
				matched = true
				break
			}
		}
		if !matched {
			return g, fmt.Errorf("%s %s", r.t("Missing game data", "Нет данных игры"), key)
		}
	}
	g.exeHash, err = digest(filepath.Join(root, roots["gtaiv.exe"]))
	g.version = readVersion(filepath.Join(root, roots["gtaiv.exe"]), g.exeHash)
	return g, err
}

func copyChecked(ctx context.Context, item gameFile, to string, buf []byte, tick func(int)) error {
	in, err := os.Open(item.from)
	if err != nil {
		return err
	}
	defer in.Close()
	dst := filepath.Join(to, item.name)
	if err = os.MkdirAll(filepath.Dir(dst), 0755); err != nil {
		return err
	}
	out, err := os.OpenFile(dst, os.O_CREATE|os.O_WRONLY|os.O_EXCL, 0644)
	if err != nil {
		return err
	}
	defer out.Close()
	h := sha256.New()
	var total int64
	for {
		if err := ctx.Err(); err != nil {
			return err
		}
		n, e := in.Read(buf)
		if n > 0 {
			if _, err = out.Write(buf[:n]); err != nil {
				return err
			}
			h.Write(buf[:n])
			total += int64(n)
			tick(n)
		}
		if e == io.EOF {
			break
		}
		if e != nil {
			return e
		}
	}
	if err = out.Close(); err != nil {
		return err
	}
	sum, err := digest(dst)
	if err != nil {
		return err
	}
	if total != item.size || fmt.Sprintf("%x", h.Sum(nil)) != sum {
		return fmt.Errorf("SHA-256 · %s", item.name)
	}
	return nil
}

func (g install) inventory(ctx context.Context) ([]entry, error) {
	var files []entry
	for _, f := range g.files {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		name := filepath.ToSlash(f.name)
		if !isMod(name) && !strings.EqualFold(name, "commandline.txt") {
			continue
		}
		sha, err := digest(f.from)
		if err != nil {
			return nil, err
		}
		files = append(files, entry{name, sha})
	}
	return files, nil
}

func (r request) build(ctx context.Context, progress progress, cache string) (status, error) {
	var result status
	progress("check", 0)
	game, err := r.inspect()
	if err != nil {
		return result, err
	}
	files, err := game.inventory(ctx)
	if err != nil {
		return result, err
	}
	if len(r.Addons) > 0 {
		tmp, e := os.MkdirTemp("", "lc-nexus-")
		if e != nil {
			return result, e
		}
		defer os.RemoveAll(tmp)
		progress("imports", 0)
		if e = r.readAddons(ctx, game.version, tmp); e != nil {
			return result, e
		}
	}
	r.sourceRoot = game.root
	if err = r.load(game.record, game.version); err != nil {
		return result, err
	}
	if r.previous != nil {
		r.localIni = game.settings(ffIni)
		r.localCfg = game.settings(ffCfg)
	}
	plan, err := r.decide(files, game.cmd, game.exeHash, game.version)
	if err != nil {
		return result, err
	}
	result = status{Version: game.version, Basic: plan.Basic, Size: r.Size, Copy: r.Copy, Custom: plan.Custom, Path: game.root, Stage: "done", Percent: 100}
	if plan.Review != nil {
		result.Stage = "review"
		result.Review = plan.Review
		r.Choices = nil
		r.Revision = ""
		result.Request = &r
		return result, nil
	}
	if !r.Copy && len(plan.Changes) == 0 && r.Profile == nil {
		return result, nil
	}
	parent := game.root
	needed := uint64(64 * block)
	if len(plan.need) > 0 {
		needed += 800 * block
		if plan.need["various"] {
			needed += 4500 * block
		}
	}
	if r.Copy {
		parent = filepath.Dir(game.root)
		if r.Destination != "" {
			parent, err = canon(r.Destination)
			if err != nil {
				return result, err
			}
		}
		if within(parent, game.root) {
			return result, fmt.Errorf("%s", r.t("Choose a destination outside the game.", "Выберите место вне исходной папки игры."))
		}
		needed += uint64(game.bytes)
	}
	for name := range r.imported {
		if info, e := os.Stat(filepath.Join(r.importRoot, name)); e == nil {
			needed += uint64(info.Size())
		}
	}
	if free, ok := available(parent); ok && free < needed {
		return result, fmt.Errorf("%s %.1f GB", r.t("Free space needed", "Нужно свободного места"), float64(needed)/1e9)
	}
	work, err := os.MkdirTemp(parent, ".lc-stage-")
	if err != nil {
		return result, err
	}
	defer os.RemoveAll(work)
	if err := r.stage(ctx, plan, work, cache, progress); err != nil {
		return result, err
	}
	// Re-scan after downloading. The player might have edited a file while we waited.
	current, err := r.inspect()
	if err != nil {
		return result, err
	}
	now, err := current.inventory(ctx)
	if err != nil {
		return result, err
	}
	if !slices.Equal(game.record, current.record) || !slices.Equal(files, now) || !slices.Equal(current.cmd, game.cmd) || current.exeHash != game.exeHash || current.root != game.root {
		return result, fmt.Errorf("%s", r.t("Files changed. Check the folder again.", "Файлы изменились. Проверьте папку заново."))
	}
	game = current
	matchDirectories(game, plan.Changes)
	payload := filepath.Join(work, "output")
	if !r.Copy {
		if len(plan.Changes) == 0 {
			return result, nil
		}
		result.Backup, err = applyInPlace(ctx, game.root, payload, plan.Changes, progress)
		return result, err
	}
	root, err := os.MkdirTemp(parent, "LibreCityIV-")
	if err != nil {
		return result, err
	}
	done := false
	defer func() {
		if !done {
			os.RemoveAll(root)
		}
	}()
	partial := filepath.Join(root, ".partial")
	if err := os.Mkdir(partial, 0755); err != nil {
		return result, err
	}
	skip := map[string]bool{}
	for _, c := range plan.Changes {
		skip[strings.ToLower(c.Path)] = true
	}
	var count int64
	buf := make([]byte, block)
	for _, file := range game.files {
		if skip[strings.ToLower(filepath.ToSlash(file.name))] {
			continue
		}
		err := copyChecked(ctx, file, partial, buf, func(n int) { count += int64(n); progress("copy", int(count*100/game.bytes)) })
		if err != nil {
			return result, err
		}
	}
	for i, c := range plan.Changes {
		if err := ctx.Err(); err != nil {
			return result, err
		}
		if c.Source == "" {
			continue
		}
		progress("write", i*100/len(plan.Changes))
		if err := publish(payload, partial, c); err != nil {
			return result, err
		}
	}
	if err = ctx.Err(); err != nil {
		return result, err
	}
	guide := r.t("Copy GTAIV to Download on the phone without merging with old files. Map Download to D: in Winlator and locate D:\\GTAIV\\GTAIV.exe. Use the normal launch method for your edition. Shortcut size ",
		"Скопируйте GTAIV в Download на телефоне. Не объединяйте со старой папкой. Подключите Download как диск D: в Winlator. Игра в D:\\GTAIV\\GTAIV.exe. Запускайте штатным способом для своего издания. Разрешение ярлыка ") + r.Size + ".\n"
	guide += r.t("If you change graphics later, use the resolution shown in LibreCity IV.", "После смены графики используйте разрешение с экрана LibreCity IV.") + "\n"
	if plan.Basic {
		guide += r.t("Settings only. Your version has no verified mod profile.", "Только настройки. Для этой версии нет проверенного профиля модов.") + "\n"
	} else {
		loader := "dinput8"
		if legacy(game.version) {
			loader = "xlive"
		}
		guide += "DXVK · WINEDLLOVERRIDES=" + loader + "=n,b\n"
	}
	if plan.Custom {
		guide += r.t("You kept custom files. Check compatibility and the frame cap.", "Вы оставили свои файлы. Проверьте совместимость и лимит кадров.") + "\n"
	}
	guide += r.t("Keep this personal copy private.", "Не публикуйте эту личную копию.")
	if err = os.WriteFile(filepath.Join(root, "Winlator.txt"), []byte("\ufeff"+strings.ReplaceAll(guide, "\n", "\r\n")), 0644); err != nil {
		return result, err
	}
	if err = os.Rename(partial, filepath.Join(root, "GTAIV")); err != nil {
		return result, err
	}
	done = true
	result.Path = root
	return result, nil
}

func matchDirectories(g install, changes []fileChange) {
	names := map[string]string{}
	for _, file := range g.files {
		for d := path.Dir(filepath.ToSlash(file.name)); d != "."; d = path.Dir(d) {
			names[strings.ToLower(d)] = d
		}
	}
	for i, c := range changes {
		if c.Old != "" {
			continue
		}
		for d := path.Dir(c.Path); d != "."; d = path.Dir(d) {
			if s := names[strings.ToLower(d)]; s != "" {
				changes[i].Path = s + c.Path[len(d):]
				break
			}
		}
	}
}

// A file move is only made inside a fresh copy or after the old file was saved.
func publish(payload, root string, c fileChange) error {
	dst := filepath.Join(root, c.Path)
	if err := os.MkdirAll(filepath.Dir(dst), 0755); err != nil {
		return err
	}
	if exists(dst) {
		return fmt.Errorf("conflict · %s", c.Path)
	}
	return os.Rename(filepath.Join(payload, c.Source), dst)
}

func applyInPlace(ctx context.Context, root, payload string, changes []fileChange, p progress) (backup string, err error) {
	for _, c := range changes {
		if err := verifyOriginal(root, c); err != nil {
			return "", err
		}
	}
	backup, err = os.MkdirTemp(root, "LibreCityIV-backup-")
	if err != nil {
		return "", err
	}
	log, _ := json.MarshalIndent(changes, "", "  ")
	if err = os.WriteFile(filepath.Join(backup, "changes.json"), log, 0600); err != nil {
		return backup, err
	}
	type step struct {
		c                fileChange
		saved, installed bool
	}
	var steps []*step
	defer func() {
		if err == nil {
			return
		}
		// Never overwrite an edit made after we published a file.
		for i := len(steps) - 1; i >= 0; i-- {
			s := steps[i]
			target := filepath.Join(root, s.c.Path)
			if s.installed {
				hash, e := digest(target)
				if e != nil || hash != s.c.SHA || os.Remove(target) != nil {
					continue
				}
			}
			if s.saved && !exists(target) {
				_ = os.Rename(filepath.Join(backup, s.c.Path), target)
			}
		}
		err = fmt.Errorf("%w · Backup / Резерв: %s", err, backup)
	}()
	for i, c := range changes {
		if err = ctx.Err(); err != nil {
			return backup, err
		}
		p("write", i*100/len(changes))
		if err = verifyOriginal(root, c); err != nil {
			return backup, err
		}
		s := &step{c: c}
		steps = append(steps, s)
		if c.Old != "" {
			dst := filepath.Join(backup, c.Path)
			if err = os.MkdirAll(filepath.Dir(dst), 0700); err != nil {
				return backup, err
			}
			if err = os.Rename(filepath.Join(root, c.Path), dst); err != nil {
				return backup, err
			}
			s.saved = true
		}
		if c.Source != "" {
			if err = publish(payload, root, c); err != nil {
				return backup, err
			}
			s.installed = true
			hash, e := digest(filepath.Join(root, c.Path))
			if e != nil || hash != c.SHA {
				return backup, fmt.Errorf("SHA-256 · %s", c.Path)
			}
		}
	}
	return backup, ctx.Err()
}
