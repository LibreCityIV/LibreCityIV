package main

import (
	"archive/zip"
	"context"
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"time"
	"unicode/utf8"
)

//go:embed profiles/graphics.json
var settings []byte

//go:embed catalog/archives.json
var archives []byte

type profile struct {
	Sizes        []string
	Options, Cfg string
	Exe          string `json:"exe_sha256"`
	Ini          map[string]int
}
type asset struct {
	URL, SHA256 string
	Bytes       int64
	Entries     int
}
type request struct {
	Game, Destination, Size string
	Fusion, RU              bool
}

func (r request) t(en, ru string) string {
	if r.RU {
		return ru
	}
	return en
}

var cfg profile
var fusion asset

func init() {
	var pins map[string]asset
	if json.Unmarshal(settings, &cfg) != nil || json.Unmarshal(archives, &pins) != nil {
		panic("profile")
	}
	fusion = pins["fusion"]
	if fusion.Bytes < 1 || len(fusion.SHA256) != 64 || len(cfg.Exe) != 64 {
		panic("pins")
	}
}

const block = 1024 * 1024
const ffName = "plugins/GTAIV.EFLC.FusionFix"

type progress func(string, int)

func digest(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()
	h := sha256.New()
	_, err = io.Copy(h, file)
	return fmt.Sprintf("%x", h.Sum(nil)), err
}

func (r request) command(raw []byte) ([]byte, error) {
	bad := fmt.Errorf("commandline.txt · %s", r.t("Check duplicate or malformed settings in the original.", "Проверьте кодировку и повторы параметров в исходном файле."))
	if !slices.Contains(cfg.Sizes, r.Size) {
		return nil, fmt.Errorf("resolution")
	}
	text := strings.TrimPrefix(string(raw), "\ufeff")
	if len(raw) > 65536 || !utf8.ValidString(text) || strings.ContainsAny(text, "\x00\"#;") || strings.Contains(text, "//") {
		return nil, bad
	}
	size := strings.Split(r.Size, "x")
	flags := strings.Fields("-width " + size[0] + " -height " + size[1] + " " + cfg.Options)
	keys := map[string]bool{}
	for _, v := range flags {
		if strings.HasPrefix(v, "-") {
			keys[v] = true
		}
	}
	old := strings.Fields(text)
	if len(old) > 0 && !strings.HasPrefix(old[0], "-") {
		return nil, bad
	}
	seen := map[string]bool{}
	var other []string
	for i := 0; i < len(old); i++ {
		key := strings.ToLower(old[i])
		if !keys[key] {
			if k, _, ok := strings.Cut(key, "="); ok && keys[k] {
				return nil, bad
			}
			other = append(other, old[i])
			continue
		}
		if seen[key] {
			return nil, bad
		}
		seen[key] = true
		if key != "-novblank" {
			i++
			if i >= len(old) || !regexp.MustCompile(`^[0-9]+$`).MatchString(old[i]) {
				return nil, bad
			}
		}
	}
	return []byte(strings.Join(append(other, flags...), " ") + "\r\n"), nil
}

func fetch(ctx context.Context, path string, p progress, pin asset) error {
	req, err := http.NewRequestWithContext(ctx, "GET", pin.URL, nil)
	if err != nil {
		return err
	}
	client := http.Client{Timeout: 20 * time.Minute, CheckRedirect: func(req *http.Request, prev []*http.Request) error {
		if req.URL.Scheme != "https" || len(prev) > 6 {
			return fmt.Errorf("HTTPS redirect")
		}
		return nil
	}}
	res, err := client.Do(req)
	if err != nil {
		return err
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return fmt.Errorf("GitHub · HTTP %d", res.StatusCode)
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	defer f.Close()
	for n := int64(0); n < pin.Bytes; {
		length := min(pin.Bytes-n, block)
		k, err := io.CopyN(f, res.Body, length)
		if err != nil {
			return err
		}
		n += k
		p("download", int(n*100/pin.Bytes))
	}
	if _, err = io.CopyN(io.Discard, res.Body, 1); err != io.EOF {
		return fmt.Errorf("unexpected download size")
	}
	return f.Close()
}

func unpack(ctx context.Context, archive, to string, p progress, pin asset) error {
	sum, err := digest(archive)
	if err != nil {
		return err
	}
	stat, err := os.Stat(archive)
	if err != nil {
		return err
	}
	if stat.Size() != pin.Bytes || sum != pin.SHA256 {
		return fmt.Errorf("FusionFix · SHA-256")
	}
	z, err := zip.OpenReader(archive)
	if err != nil {
		return err
	}
	defer z.Close()
	count := 0
	seen := map[string]bool{}
	var total uint64
	for _, item := range z.File {
		if err := ctx.Err(); err != nil {
			return err
		}
		if item.FileInfo().IsDir() {
			continue
		}
		name := item.Name
		low := strings.ToLower(name)
		// Use the container's own DXVK. The zip already includes the x86 ASI loader.
		count++
		if name == "d3d9.dll" || name == "vulkan.dll" {
			continue
		}
		if !item.Mode().IsRegular() || seen[low] || strings.ContainsAny(name, ":\\") ||
			!filepath.IsLocal(name) || filepath.ToSlash(filepath.Clean(name)) != name ||
			!(name == "dinput8.dll" || strings.HasPrefix(name, "plugins/") || strings.HasPrefix(name, "update/")) {
			return fmt.Errorf("invalid ZIP path %q", name)
		}
		seen[low] = true
		if item.UncompressedSize64 > 512*block-total {
			return fmt.Errorf("ZIP size")
		}
		total += item.UncompressedSize64
		out := filepath.Join(to, name)
		if err := os.MkdirAll(filepath.Dir(out), 0755); err != nil {
			return err
		}
		if err := extract(item, out); err != nil {
			return err
		}
		p("unpack", count*100/pin.Entries)
	}
	if count != pin.Entries || !seen["dinput8.dll"] || !seen[strings.ToLower(ffName+".asi")] {
		return fmt.Errorf("incomplete ZIP")
	}
	ini := filepath.Join(to, ffName+".ini")
	buf, err := os.ReadFile(ini)
	if err != nil {
		return err
	}
	for key, value := range cfg.Ini {
		exp := regexp.MustCompile(`(?m)^([ \t]*` + regexp.QuoteMeta(key) + `[ \t]*=[ \t]*)-?\d+`)
		if len(exp.FindAllIndex(buf, -1)) != 1 {
			return fmt.Errorf("INI · %s", key)
		}
		buf = exp.ReplaceAll(buf, []byte(fmt.Sprintf("$%s%d", "{1}", value)))
	}
	if err := os.WriteFile(ini, buf, 0644); err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(to, ffName+".cfg"), []byte(cfg.Cfg), 0644)
}
func extract(item *zip.File, name string) error {
	in, err := item.Open()
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.OpenFile(name, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		return err
	}
	_, err = io.Copy(out, in)
	closeErr := out.Close()
	if err != nil {
		return err
	}
	return closeErr
}

// The work directory is private and empty. Never extract into the original installation.
func (r request) overlay(ctx context.Context, stage string, cmd []byte, exeHash, archive string, p progress) error {
	line, err := r.command(cmd)
	if err != nil {
		return err
	}
	if err = os.WriteFile(filepath.Join(stage, "commandline.txt"), line, 0644); err != nil {
		return err
	}
	if !r.Fusion {
		return nil
	}
	if exeHash != cfg.Exe {
		return fmt.Errorf("%s", r.t("FusionFix preset requires Complete Edition 1.2.0.59. Turn it off to keep your mods.", "Для профиля FusionFix нужна Complete Edition 1.2.0.59. Отключите его, чтобы оставить свои моды."))
	}
	if archive == "" {
		archive = filepath.Join(filepath.Dir(stage), "fusion.zip")
		defer os.Remove(archive)
		if err := fetch(ctx, archive, p, fusion); err != nil {
			return fmt.Errorf("FusionFix · %s (%w)", r.t("Check your connection or turn off FusionFix.", "Проверьте сеть или отключите FusionFix."), err)
		}
	}
	return unpack(ctx, archive, stage, p, fusion)
}
