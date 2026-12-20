//go:build !android

package main

import (
	"context"
	"crypto/sha256"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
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
	exeHash string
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
	topDirs := " common pc tlad tbogt redistributables installers rgsc "
	if !r.Fusion {
		topDirs += " plugins scripts update cleo mods "
	}
	plugins := " dinput8.dll dsound.dll xlive.dll d3d9.dll vulkan.dll version.dll dxgi.dll winmm.dll "
	seen := map[string]bool{}
	for _, entry := range entries {
		name := entry.Name()
		low := strings.ToLower(name)
		if strings.HasPrefix(low, ".") {
			continue
		}
		plug := strings.Contains(plugins, " "+low+" ") || strings.HasSuffix(low, ".asi")
		if r.Fusion && (plug || low == "plugins" || low == "update" || low == "scripts" || low == "cleo" || low == "mods") {
			return g, fmt.Errorf("%s · %s", name, r.t("Mods found. Turn off FusionFix to keep them or choose a clean installation.", "Найдены моды. Отключите FusionFix, чтобы оставить их, или укажите чистую установку."))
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
		} else if !strings.Contains(" gtaiv.exe playgtaiv.exe launchgtaiv.exe gtaencoder.exe metadata.dat title.rgl ", " "+low+" ") &&
			!strings.HasSuffix(low, ".dll") && !(!r.Fusion && (plug || strings.HasSuffix(low, ".ini") || strings.HasSuffix(low, ".cfg"))) {
			continue
		}
		err := filepath.WalkDir(path, func(src string, d fs.DirEntry, err error) error {
			if err != nil {
				return err
			}
			rel, _ := filepath.Rel(root, src)
			key := strings.ToLower(filepath.ToSlash(rel))
			n := strings.ToLower(d.Name())
			if strings.HasPrefix(n, ".") || n == "thumbs.db" || n == "desktop.ini" || strings.HasPrefix(n, "sgta4") ||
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

func (r request) build(ctx context.Context, p progress, archive string) (string, error) {
	p("check", 0)
	game, err := r.inspect()
	if err != nil {
		return "", err
	}
	parent := filepath.Dir(game.root)
	if r.Destination != "" {
		parent, err = canon(r.Destination)
		if err != nil {
			return "", err
		}
	}
	if within(parent, game.root) {
		return "", fmt.Errorf("%s", r.t("Choose a destination outside the game.", "Выберите место вне исходной папки игры."))
	}
	needed := uint64(game.bytes + 64*block)
	if r.Fusion {
		needed += 520 * block
	}
	if free, ok := available(parent); ok && free < needed {
		return "", fmt.Errorf("%s %.1f GB", r.t("Free space needed", "Нужно свободного места"), float64(needed)/1e9)
	}
	// Only remove the new, private scratch tree on failure. Never merge into a previous build.
	root, err := os.MkdirTemp(parent, "LibreCityIV-")
	if err != nil {
		return "", err
	}
	done := false
	defer func() {
		if !done {
			os.RemoveAll(root)
		}
	}()
	stage := filepath.Join(root, ".partial")
	if err = os.Mkdir(stage, 0755); err != nil {
		return "", err
	}
	if err = r.overlay(ctx, stage, game.cmd, game.exeHash, archive, p); err != nil {
		return "", err
	}
	var count int64
	buf := make([]byte, block)
	for _, file := range game.files {
		err := copyChecked(ctx, file, stage, buf, func(n int) { count += int64(n); p("copy", int(count*100/game.bytes)) })
		if err != nil {
			return "", err
		}
	}
	if err = ctx.Err(); err != nil {
		return "", err
	}
	guide := r.t("Copy the GTAIV folder to Download on the phone. Keep any previous folder separate.\nMap Download to D: in Winlator and locate D:\\GTAIV\\GTAIV.exe. Use the normal launch method for your edition. Set the shortcut resolution to ",
		"Скопируйте папку GTAIV в Download на телефоне. Сохраните прежнюю папку отдельно.\nПодключите Download как диск D: в Winlator. Игра будет в D:\\GTAIV\\GTAIV.exe. Запускайте штатным способом для своего издания. Разрешение ярлыка ") + r.Size + ".\n"
	if r.Fusion {
		guide += "FusionFix 5.1.2 · 30 FPS · DXVK · WINEDLLOVERRIDES=dinput8=n,b\n"
	}
	guide += r.t("Keep this personal copy private. Original installation and saves remain in place.", "Не публикуйте эту личную копию. Исходная установка и сохранения остались на месте.")
	if err = os.WriteFile(filepath.Join(root, "Winlator.txt"), []byte("\ufeff"+strings.ReplaceAll(guide, "\n", "\r\n")), 0644); err != nil {
		return "", err
	}
	if err = os.Rename(stage, filepath.Join(root, "GTAIV")); err != nil {
		return "", err
	}
	done = true
	return root, nil
}
