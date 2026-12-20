package main

import (
	"bytes"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
	stdunicode "unicode"

	"golang.org/x/text/encoding/unicode"
)

const deviceListURL = "https://storage.googleapis.com/play_public/supported_devices.csv"

type model struct {
	Name   string `json:"name"`
	Code   string `json:"code"`
	Device string `json:"device"`
	key    string
}

func searchKey(s string) string {
	return strings.Map(func(r rune) rune {
		if stdunicode.IsLetter(r) || stdunicode.IsDigit(r) || r == '+' {
			return stdunicode.ToLower(r)
		}
		return -1
	}, s)
}
func readModels(raw []byte) ([]model, error) {
	if bytes.HasPrefix(raw, []byte{255, 254}) || bytes.HasPrefix(raw, []byte{254, 255}) {
		var err error
		raw, err = unicode.UTF16(unicode.LittleEndian, unicode.ExpectBOM).NewDecoder().Bytes(raw)
		if err != nil {
			return nil, err
		}
	}
	r := csv.NewReader(bytes.NewReader(bytes.TrimPrefix(raw, []byte{239, 187, 191})))
	head, err := r.Read()
	if err != nil || strings.Join(head, ",") != "Retail Branding,Marketing Name,Device,Model" {
		return nil, fmt.Errorf("device list")
	}
	var result []model
	for {
		fields, e := r.Read()
		if e == io.EOF {
			break
		}
		if e != nil {
			return nil, e
		}
		if len(result) > 150000 {
			return nil, fmt.Errorf("too many models")
		}
		for i, s := range fields {
			fields[i] = strings.TrimSpace(s)
		}
		brand, name, device, code := fields[0], fields[1], fields[2], fields[3]
		if name == "" {
			name = code
		}
		if name == "" || len(brand)+len(name)+len(code)+len(device) > 200 {
			continue
		}
		if brand != "" && !strings.HasPrefix(strings.ToLower(name), strings.ToLower(brand)) {
			name = brand + " " + name
		}
		result = append(result, model{name, code, device, searchKey(name) + " " + searchKey(code) + " " + searchKey(device)})
	}
	return result, nil
}

// Only the public list is requested. Model queries never leave the device.
var catalogOnce sync.Once
var models []model

func loadModels(dir string) {
	file := filepath.Join(dir, "play.csv")
	if info, e := os.Lstat(file); e == nil && info.Mode().IsRegular() && info.Size() < 16*block {
		if buf, e := os.ReadFile(file); e == nil {
			models, _ = readModels(buf)
			if len(models) > 0 && time.Since(info.ModTime()) < 30*24*time.Hour {
				return
			}
		}
	}
	client := http.Client{Timeout: 14 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	res, err := client.Get(deviceListURL)
	if err != nil {
		return
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return
	}
	raw, err := io.ReadAll(io.LimitReader(res.Body, 16*block))
	if err != nil || len(raw) >= 16*block {
		return
	}
	next, err := readModels(raw)
	if err != nil || len(next) < 1000 {
		return
	}
	models = next
	if dir == "" || os.MkdirAll(dir, 0700) != nil {
		return
	}
	f, err := os.CreateTemp(dir, ".models-*")
	if err != nil {
		return
	}
	defer os.Remove(f.Name())
	_, err = f.Write(raw)
	if f.Close() == nil && err == nil {
		_ = os.Rename(f.Name(), file)
	}
}
func findModels(dir, query string) string {
	catalogOnce.Do(func() { loadModels(dir) })
	key := searchKey(query)
	hits := []model{}
	seen := map[string]bool{}
	if len(key) > 1 {
		for _, m := range models {
			if !strings.Contains(m.key, key) {
				continue
			}
			if searchKey(m.Code) == key {
				hits = []model{m}
				break
			}
			if len(hits) < 16 && !seen[m.Name] {
				hits = append(hits, m)
				seen[m.Name] = true
			}
		}
	}
	b, _ := json.Marshal(map[string]any{"items": hits, "offline": len(models) == 0, "query": query})
	return string(b)
}
