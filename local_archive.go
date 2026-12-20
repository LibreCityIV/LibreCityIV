package main

import (
	"archive/zip"
	"context"
	"fmt"
	"io"
	"os"
	"path"
	"strings"

	"github.com/bodgit/sevenzip"
	"github.com/nwaples/rardecode/v2"
)

const maxLocal = 2048 * block

// Use a single already-opened file. Never follow sibling RAR or 7z volumes.
// No entry name is ever used as a path on the host filesystem.
func readArchive(ctx context.Context, filename string, visit func(string, int64, io.Reader) error) error {
	info, err := os.Lstat(filename)
	if err != nil {
		return err
	}
	if !info.Mode().IsRegular() || info.Size() < 6 || info.Size() > maxLocal {
		return fmt.Errorf("ZIP / 7z / RAR · 2 GiB")
	}
	in, err := os.Open(filename)
	if err != nil {
		return err
	}
	defer in.Close()
	var sig [6]byte
	if _, err = in.ReadAt(sig[:], 0); err != nil {
		return err
	}
	var total int64
	count := 0
	entry := func(name string, mode os.FileMode, sz int64, open func() (io.ReadCloser, error)) error {
		if err := ctx.Err(); err != nil {
			return err
		}
		count++
		name = strings.TrimSuffix(strings.ReplaceAll(name, "\\", "/"), "/")
		if len(name) > 1024 || name == "" || strings.HasPrefix(name, "/") || name == ".." || strings.HasPrefix(name, "../") || path.Clean(name) != name || strings.ContainsAny(name, ":\x00\r\n") || mode&os.ModeSymlink != 0 || count > 4096 {
			return fmt.Errorf("invalid archive path")
		}
		if mode.IsDir() {
			return nil
		}
		if !mode.IsRegular() || sz < 0 || sz > maxLocal-total {
			return fmt.Errorf("invalid entry · 2 GiB")
		}
		total += sz
		f, e := open()
		if e != nil {
			return e
		}
		defer f.Close()
		return visit(strings.ToLower(name), sz, io.LimitReader(f, sz+1))
	}
	switch string(sig[:2]) {
	case "PK":
		z, err := zip.NewReader(in, info.Size())
		if err != nil {
			return err
		}
		for _, f := range z.File {
			if err = entry(f.Name, f.Mode(), int64(f.UncompressedSize64), f.Open); err != nil {
				return err
			}
		}
	case "7z":
		z, err := sevenzip.NewReader(in, info.Size())
		if err != nil {
			return err
		}
		for _, f := range z.File {
			if err = entry(f.Name, f.FileInfo().Mode(), f.FileInfo().Size(), f.Open); err != nil {
				return err
			}
		}
	case "Ra":
		z, err := rardecode.NewReader(in, rardecode.MaxDictionarySize(128*block))
		if err != nil {
			return err
		}
		for {
			f, e := z.Next()
			if e == io.EOF {
				break
			}
			if e != nil {
				return e
			}
			if f.LinkType != 0 || f.UnKnownSize {
				return fmt.Errorf("unsupported RAR entry")
			}
			if err = entry(f.Name, f.Mode(), f.UnPackedSize, func() (io.ReadCloser, error) { return io.NopCloser(z), nil }); err != nil {
				return err
			}
		}
	default:
		return fmt.Errorf("ZIP / 7z / RAR")
	}
	return nil
}
