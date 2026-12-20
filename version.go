package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"io"
	"os"
	"strings"
)

// Read only the fixed version fields inside a bounded PE resource section.
// This does not execute or load the player's binary. A version is not a proof
// of authenticity. Unknown values never select a binary mod profile.
func gameVersion(f io.ReaderAt) string {
	var dos [64]byte
	if _, e := f.ReadAt(dos[:], 0); e != nil || string(dos[:2]) != "MZ" {
		return ""
	}
	u16, u32 := binary.LittleEndian.Uint16, binary.LittleEndian.Uint32
	pe := int64(u32(dos[60:]))
	var header [24]byte
	if _, e := f.ReadAt(header[:], pe); e != nil || string(header[:4]) != "PE\x00\x00" || u16(header[4:]) != 0x14c {
		return ""
	}
	sections := int(u16(header[6:]))
	if sections > 96 {
		return ""
	}
	base := pe + 24 + int64(u16(header[20:]))
	for i := 0; i < sections; i++ {
		var sh [40]byte
		if _, e := f.ReadAt(sh[:], base+int64(i*40)); e != nil {
			return ""
		}
		if string(sh[:6]) != ".rsrc\x00" {
			continue
		}
		length := u32(sh[16:])
		if length > 32*block {
			return ""
		}
		data := make([]byte, length)
		if _, e := f.ReadAt(data, int64(u32(sh[20:]))); e != nil {
			return ""
		}
		var key []byte
		for _, c := range []byte("VS_VERSION_INFO\x00") {
			key = append(key, c, 0)
		}
		at := bytes.Index(data, key)
		if at < 6 {
			return ""
		}
		start := (at + len(key) + 3) &^ 3
		if start+52 > len(data) || u32(data[start:]) != 0xfeef04bd || u16(data[at-4:]) < 52 {
			return ""
		}
		numbers := data[start+8:]
		return fmt.Sprintf("%d.%d.%d.%d", u16(numbers[2:]), u16(numbers), u16(numbers[6:]), u16(numbers[4:]))
	}
	return ""
}
func readVersion(filename, hash string) string {
	if hash == cfg.Exe {
		return "1.2.0.59"
	}
	f, err := os.Open(filename)
	if err != nil {
		return ""
	}
	defer f.Close()
	return gameVersion(f)
}
func legacy(v string) bool    { return v == "1.0.7.0" || v == "1.0.8.0" }
func supported(v string) bool { return legacy(v) || strings.HasPrefix(v, "1.2.0.") }
