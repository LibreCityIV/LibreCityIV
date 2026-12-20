package main

import (
	"archive/zip"
	"context"
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"slices"
	"strings"

	"github.com/bodgit/sevenzip"
)

//go:embed profiles/required.json
var manifest []byte
var required = func() map[string]map[string]string {
	var m map[string]map[string]string
	if json.Unmarshal(manifest, &m) != nil {
		panic("profile files")
	}
	return m
}()
var packOrder = []string{"fusion", "legacy", "menu", "vol", "console-fences", "console-vegetation", "console-anims", "console-peds", "rain", "various"}

func hashBytes(raw []byte) string { return fmt.Sprintf("%x", sha256.Sum256(raw)) }

// Extract only reviewed regular files. Both the entire download and the resulting
// bytes are pinned. The root is a new, private scratch folder, never the game.
func unpackPack(ctx context.Context, key, archive, to string, p progress) error {
	pin := pins[key]
	if key == "fusion" {
		return unpack(ctx, archive, to, p, pin)
	}
	info, err := os.Stat(archive)
	if err != nil {
		return err
	}
	hash, err := digest(archive)
	if err != nil {
		return err
	}
	if hash != pin.SHA256 || info.Size() != pin.Bytes {
		return fmt.Errorf("%s · SHA-256", key)
	}
	count := 0
	extractOne := func(name string, info os.FileInfo, open func() (io.ReadCloser, error)) error {
		if info.IsDir() {
			return nil
		}
		if err := ctx.Err(); err != nil {
			return err
		}
		if slices.Contains(pin.Skip, name) {
			return nil
		}
		if dest := pin.Renamed[name]; dest != "" {
			name = dest
		}
		if !info.Mode().IsRegular() || !filepath.IsLocal(name) || strings.ContainsAny(name, ":\\") ||
			required[key][name] == "" || info.Size() > 128*block {
			return fmt.Errorf("invalid file · %s", name)
		}
		dst := filepath.Join(to, name)
		if err := os.MkdirAll(filepath.Dir(dst), 0700); err != nil {
			return err
		}
		src, err := open()
		if err != nil {
			return err
		}
		defer src.Close()
		f, err := os.OpenFile(dst, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
		if err != nil {
			return err
		}
		n, copyErr := io.Copy(f, io.LimitReader(src, info.Size()+1))
		err = f.Close()
		if copyErr != nil {
			return copyErr
		}
		if err != nil {
			return err
		}
		if n != info.Size() {
			return fmt.Errorf("size · %s", name)
		}
		count++
		p("unpack", count*100/pin.Entries)
		return nil
	}
	if key == "vol" {
		z, err := sevenzip.OpenReader(archive)
		if err != nil {
			return err
		}
		defer z.Close()
		for _, f := range z.File {
			if err = extractOne(f.Name, f.FileInfo(), f.Open); err != nil {
				return err
			}
		}
	} else {
		z, err := zip.OpenReader(archive)
		if err != nil {
			return err
		}
		defer z.Close()
		for _, f := range z.File {
			if err = extractOne(f.Name, f.FileInfo(), f.Open); err != nil {
				return err
			}
		}
	}
	if count != pin.Entries-len(pin.Skip) {
		return fmt.Errorf("incomplete archive · %s", key)
	}
	return nil
}

func (r request) stage(ctx context.Context, plan *plan, work, cache string, p progress) error {
	output := filepath.Join(work, "output")
	if err := os.Mkdir(output, 0700); err != nil {
		return err
	}
	for _, key := range packOrder {
		if !plan.need[key] {
			continue
		}
		if key == "various" {
			if err := stageVarious(ctx, work, cache, output, p); err != nil {
				return fmt.Errorf("Various Fixes 2.5 · %w", err)
			}
			continue
		}
		ext := ".zip"
		if key == "vol" {
			ext = ".7z"
		}
		archive := filepath.Join(work, key+ext)
		if cache != "" {
			archive = filepath.Join(cache, key+ext)
		} else {
			if err := fetch(ctx, archive, func(_ string, n int) { p("download/"+titles[key], n) }, pins[key]); err != nil {
				return fmt.Errorf("%s · %s (%w)", titles[key], r.t("Download failed. Please retry.", "Ошибка загрузки. Повторите попытку."), err)
			}
		}
		if err := unpackPack(ctx, key, archive, output, p); err != nil {
			return fmt.Errorf("%s · %w", titles[key], err)
		}
		if cache == "" {
			os.Remove(archive)
		}
		for path, want := range required[key] {
			got, err := digest(filepath.Join(output, path))
			if err != nil || got != want {
				return fmt.Errorf("SHA-256 · %s", path)
			}
		}
	}
	if err := r.stageImports(ctx, plan, output); err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Join(output, "plugins"), 0755); err != nil {
		return err
	}
	cfgBytes := r.config()
	if plan.skipLight {
		cfgBytes = r.tuneCfg([]byte(cfg.Cfg))
	}
	for path, data := range map[string][]byte{"commandline.txt": plan.line, ffName + ".cfg": cfgBytes} {
		if err := os.WriteFile(filepath.Join(output, path), data, 0644); err != nil {
			return err
		}
	}
	for name, b := range plan.patches {
		if err := os.MkdirAll(filepath.Dir(filepath.Join(output, name)), 0700); err != nil {
			return err
		}
		if err := os.WriteFile(filepath.Join(output, name), b, 0600); err != nil {
			return err
		}
	}
	if err := r.finish(ctx, plan, output); err != nil {
		return err
	}
	return ctx.Err()
}
