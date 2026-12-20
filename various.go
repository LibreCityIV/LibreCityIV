package main

import (
	"archive/zip"
	"context"
	"crypto/sha256"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
)

// The release is one ZIP split at byte boundaries. Read the central directory
// and each payload in place, without allocating a second 2.3 GB joined file.
type volumes struct {
	parts []*os.File
	sizes []int64
	total int64
}

func (v *volumes) ReadAt(buf []byte, off int64) (int, error) {
	if off < 0 {
		return 0, fmt.Errorf("negative offset")
	}
	n := 0
	for i, size := range v.sizes {
		if len(buf) == 0 {
			return n, nil
		}
		if off >= size {
			off -= size
			continue
		}
		need := min(int64(len(buf)), size-off)
		k, err := v.parts[i].ReadAt(buf[:need], off)
		n += k
		if err != nil {
			return n, err
		}
		buf = buf[k:]
		off = 0
	}
	if len(buf) != 0 {
		return n, io.EOF
	}
	return n, nil
}

func stageVarious(ctx context.Context, work, cache, output string, p progress) error {
	var vols volumes
	for i := 1; i <= 3; i++ {
		key := fmt.Sprintf("various-%d", i)
		pin := pins[key]
		name := filepath.Join(cache, key+".zip")
		phase := fmt.Sprintf("various%d", i)
		if cache == "" {
			name = filepath.Join(work, key+".zip")
			defer os.Remove(name)
			if err := fetch(ctx, name, func(_ string, n int) { p(phase, n) }, pin); err != nil {
				return fmt.Errorf("%s · %w", key, err)
			}
		}
		file, err := os.Open(name)
		if err != nil {
			return err
		}
		defer file.Close()
		h := sha256.New()
		n, err := io.Copy(h, cancellable{ctx, file})
		if err != nil {
			return err
		}
		if n != pin.Bytes || fmt.Sprintf("%x", h.Sum(nil)) != pin.SHA256 {
			return fmt.Errorf("SHA-256 · %s", key)
		}
		vols.total += n
		vols.parts = append(vols.parts, file)
		vols.sizes = append(vols.sizes, n)
	}
	z, err := zip.NewReader(&vols, vols.total)
	if err != nil {
		return err
	}
	manifest := required["various"]
	const prefix = "Installation through Fusion Overloader/"
	count := 0
	var total uint64
	for _, f := range z.File {
		if f.FileInfo().IsDir() {
			continue
		}
		name, ok := strings.CutPrefix(f.Name, prefix)
		total += f.UncompressedSize64
		if !ok || manifest[name] == "" || !filepath.IsLocal(name) || !f.Mode().IsRegular() || total > 2500*block {
			return fmt.Errorf("Various Fixes · %s", name)
		}
		dst := filepath.Join(output, name)
		if err := os.MkdirAll(filepath.Dir(dst), 0700); err != nil {
			return err
		}
		if err := extractVerified(ctx, f, dst, manifest[name]); err != nil {
			return err
		}
		count++
		p("unpack", count*100/len(manifest))
	}
	if count != len(manifest) {
		return fmt.Errorf("incomplete Various Fixes")
	}
	return nil
}

func extractVerified(ctx context.Context, f *zip.File, dst, sum string) error {
	src, e := f.Open()
	if e != nil {
		return e
	}
	defer src.Close()
	out, e := os.OpenFile(dst, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if e != nil {
		return e
	}
	h := sha256.New()
	n, e := io.Copy(io.MultiWriter(out, h), cancellable{ctx, src})
	closed := out.Close()
	if e != nil {
		return e
	}
	if n != int64(f.UncompressedSize64) || fmt.Sprintf("%x", h.Sum(nil)) != sum {
		return fmt.Errorf("SHA-256 · %s", f.Name)
	}
	return closed
}
