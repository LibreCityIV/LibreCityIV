//go:build !android

package main

import (
	"context"
	"crypto/rand"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

//go:embed site/index.html
var page []byte
var packaged string

type status struct {
	Version string   `json:"version"`
	Basic   bool     `json:"basic"`
	Request *request `json:"request,omitempty"`
	Size    string   `json:"size,omitempty"`
	Copy    bool     `json:"copy"`
	Review  *review  `json:"review,omitempty"`
	Backup  string   `json:"backup,omitempty"`
	Custom  bool     `json:"custom"`
	Stage   string   `json:"stage"`
	Percent int      `json:"percent"`
	Path    string   `json:"path"`
	Error   string   `json:"error"`
}
type session struct {
	sync.Mutex
	state status
	stop  context.CancelFunc
	last  time.Time
}

func (s *session) update(stage string, n int) {
	s.Lock()
	s.state.Stage = stage
	s.state.Percent = n
	s.Unlock()
}

func chooseArchive() (string, error) {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "darwin":
		cmd = exec.Command("osascript", "-e", `POSIX path of (choose file with prompt "LibreCity IV · ZIP / 7z / RAR")`)
	case "windows":
		cmd = power(`Add-Type -AssemblyName System.Windows.Forms
 [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
 $d=New-Object Windows.Forms.OpenFileDialog
 $d.Filter='ZIP, 7z, RAR|*.zip;*.7z;*.rar|All files|*.*'
 if ($d.ShowDialog() -eq 'OK') { [Console]::Write($d.FileName) }`)
	default:
		cmd = exec.Command("zenity", "--file-selection", "--title=LibreCity IV · ZIP / 7z / RAR")
		if _, err := exec.LookPath("zenity"); err != nil {
			cmd = exec.Command("kdialog", "--getopenfilename")
		}
	}
	data, err := cmd.Output()
	if _, cancelled := err.(*exec.ExitError); cancelled {
		return "", nil
	}
	return strings.TrimRight(string(data), "\r\n"), err
}

func choose() (string, error) {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "darwin":
		cmd = exec.Command("osascript", "-e", `POSIX path of (choose folder with prompt "LibreCity IV")`)
	case "windows":
		cmd = power(`Add-Type -AssemblyName System.Windows.Forms
 [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
 $d=New-Object Windows.Forms.FolderBrowserDialog
 $d.Description='LibreCity IV'
 if ($d.ShowDialog() -eq 'OK') { [Console]::Write($d.SelectedPath) }`)
	default:
		cmd = exec.Command("zenity", "--file-selection", "--directory", "--title=LibreCity IV")
		if _, err := exec.LookPath("zenity"); err != nil {
			cmd = exec.Command("kdialog", "--getexistingdirectory")
		}
	}
	data, err := cmd.Output()
	if _, cancelled := err.(*exec.ExitError); cancelled {
		return "", nil
	}
	return strings.TrimRight(string(data), "\r\n"), err
}

func open(path string) error {
	switch runtime.GOOS {
	case "darwin":
		return exec.Command("open", path).Start()
	case "windows":
		if strings.HasPrefix(path, "http://127.0.0.1:") {
			return exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", path).Start()
		}
		return exec.Command("explorer.exe", path).Start()
	}
	return exec.Command("xdg-open", path).Start()
}

// Only packaged builds can offer removal. The client cannot provide a removal path.
func recycle() error {
	path, err := os.Executable()
	if err != nil {
		return err
	}
	path, err = canon(path)
	if err != nil {
		return err
	}
	if packaged != "yes" {
		return fmt.Errorf("development build")
	}
	switch runtime.GOOS {
	case "windows":
		if filepath.Base(path) != "LibreCityIV.exe" {
			return fmt.Errorf("LibreCityIV.exe")
		}
		c := power(fmt.Sprintf(`Wait-Process -Id %d -Timeout 30 -ErrorAction SilentlyContinue
Add-Type -AssemblyName Microsoft.VisualBasic
[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($env:LIBRECITY_HELPER,'AllDialogs','SendToRecycleBin')`, os.Getpid()))
		c.Env = append(os.Environ(), "LIBRECITY_HELPER="+path)
		return c.Start()
	case "darwin":
		bundle := filepath.Dir(filepath.Dir(filepath.Dir(path)))
		if filepath.Base(bundle) != "LibreCity IV.app" || path != filepath.Join(bundle, "Contents/MacOS/LibreCityIV") {
			return fmt.Errorf("LibreCity IV.app")
		}
		if err := exec.Command("codesign", "--verify", "--strict", bundle).Run(); err != nil {
			return err
		}
		return exec.Command("osascript", "-e", `on run argv
    set helper to POSIX file (item 1 of argv) as alias
    tell application "Finder" to delete helper
  end run`, bundle).Run()
	default:
		if filepath.Base(path) != "LibreCityIV" {
			return fmt.Errorf("LibreCityIV")
		}
		return exec.Command("gio", "trash", "--", path).Run()
	}
}
func power(script string) *exec.Cmd {
	cmd := exec.Command("powershell.exe", "-NoProfile", "-STA", "-Command", script)
	platformWindow(cmd)
	return cmd
}

func main() {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	key := make([]byte, 24)
	if _, err = rand.Read(key); err != nil {
		panic(err)
	}
	secret := hex.EncodeToString(key)
	addr := l.Addr().String()
	s := &session{last: time.Now()}
	exit := make(chan struct{}, 1)
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, h *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
		w.Header().Set("Referrer-Policy", "no-referrer")
		if h.Host != addr {
			http.Error(w, "host", 403)
			return
		}
		if h.Method == "GET" && h.URL.Path == "/" {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.Write(page)
			return
		}
		if h.Method != "POST" || h.Header.Get("X-LibreCity") != secret || h.Header.Get("Origin") != "http://"+addr {
			http.Error(w, "local", 403)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		send := func(data any) { json.NewEncoder(w).Encode(data) }
		s.Lock()
		s.last = time.Now()
		cur := s.state
		busy := s.stop != nil
		if h.URL.Path == "/cancel" && busy {
			s.stop()
		}
		if h.URL.Path == "/reset" && !busy {
			s.state = status{}
			cur = s.state
		}
		if h.URL.Path == "/start" && !busy && cur.Stage != "done" {
			var r request
			if json.NewDecoder(http.MaxBytesReader(w, h.Body, 1024*1024)).Decode(&r) != nil || !filepath.IsAbs(r.Game) || (r.Destination != "" && !filepath.IsAbs(r.Destination)) {
				s.Unlock()
				send(status{Error: "Choose a folder · Выберите папку"})
				return
			}
			ctx, cancel := context.WithCancel(context.Background())
			s.stop = cancel
			s.state = status{Stage: "check"}
			cur = s.state
			go func() {
				defer cancel()
				result, err := r.build(ctx, s.update, "")
				s.Lock()
				defer s.Unlock()
				s.stop = nil
				s.last = time.Now()
				if err != nil {
					s.state = status{Error: err.Error()}
					if ctx.Err() != nil {
						s.state = status{Stage: "cancelled"}
					}
				} else {
					if r.Profile != nil {
						saveLast(result)
					}
					s.state = result
				}
			}()
		}
		s.Unlock()
		switch h.URL.Path {
		case "/library", "/devices":
			var in struct{ Game, Query string }
			if json.NewDecoder(http.MaxBytesReader(w, h.Body, 16384)).Decode(&in) != nil {
				http.Error(w, "input", 400)
				return
			}
			if h.URL.Path == "/devices" {
				fmt.Fprint(w, findModels(appDir(true), in.Query))
				return
			}
			send(openLibrary(in.Game))
		case "/archive":
			path, err := chooseArchive()
			if err != nil {
				send(status{Error: "Paste the archive path · Вставьте путь к архиву"})
				return
			}
			send(status{Path: path})
		case "/choose":
			path, err := choose()
			if err != nil {
				send(status{Error: "Paste the folder path · Вставьте путь к папке"})
				return
			}
			send(status{Path: path})
		case "/show":
			if cur.Stage == "done" {
				if err := open(cur.Path); err != nil {
					send(status{Error: err.Error()})
					return
				}
			}
			send(cur)
		case "/remove", "/quit":
			if busy {
				send(cur)
				return
			}
			if h.URL.Path == "/remove" {
				if cur.Stage != "done" {
					http.Error(w, "", 403)
					return
				}
				if err := recycle(); err != nil {
					send(status{Error: err.Error()})
					return
				}
			}
			send(status{Stage: "closed"})
			select {
			case exit <- struct{}{}:
			default:
			}
		case "/state", "/start", "/cancel", "/reset":
			send(cur)
		default:
			http.NotFound(w, h)
		}
	})
	srv := &http.Server{Handler: mux, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second}
	go srv.Serve(l)
	url := "http://" + addr + "/#" + secret
	if os.Getenv("LIBRECITY_TEST_UI") == "1" && packaged == "" {
		fmt.Println(url)
	} else if err := open(url); err != nil {
		fmt.Println(url)
	}
	tick := time.NewTicker(5 * time.Second)
	defer tick.Stop()
	defer srv.Shutdown(context.Background())
	for {
		select {
		case <-exit:
			return
		case <-tick.C:
			s.Lock()
			idle := s.stop == nil && time.Since(s.last) > 5*time.Minute
			s.Unlock()
			if idle {
				return
			}
		}
	}
}
