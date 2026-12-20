package main

/*
#include <stdlib.h>
#include <jni.h>
static inline char* asString(JNIEnv *env, jstring input){
 const char* tmp=(*env)->GetStringUTFChars(env,input,NULL);
 char* result=__builtin_strdup(tmp);
 (*env)->ReleaseStringUTFChars(env,input,tmp);
 return result;
}
static inline jstring toJava(JNIEnv *env,char *value){return (*env)->NewStringUTF(env,value);}
*/
import "C"
import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sync/atomic"
	"syscall"
	"unsafe"
)

var progressText atomic.Value

func javaString(e *C.JNIEnv, s string) C.jstring {
	v := C.CString(s)
	defer C.free(unsafe.Pointer(v))
	return C.toJava(e, v)
}
func nativeString(e *C.JNIEnv, s C.jstring) string {
	c := C.asString(e, s)
	defer C.free(unsafe.Pointer(c))
	return C.GoString(c)
}

//export Java_iv_librecity_MainActivity_progress
func Java_iv_librecity_MainActivity_progress(e *C.JNIEnv, _ C.jclass) C.jstring {
	s, _ := progressText.Load().(string)
	return javaString(e, s)
}

//export Java_iv_librecity_MainActivity_prepare
func Java_iv_librecity_MainActivity_prepare(e *C.JNIEnv, _ C.jclass, args, folder, hash C.jstring) C.jstring {
	var r request
	directory := nativeString(e, folder)
	exe := nativeString(e, hash)
	err := json.Unmarshal([]byte(nativeString(e, args)), &r)
	if err == nil {
		err = mobilePlan(r, directory, exe)
	}
	progressText.Store("")
	if err != nil {
		return javaString(e, err.Error())
	}
	return javaString(e, "")
}
func main() {}

func mobilePlan(r request, directory, exe string) error {
	raw, err := os.ReadFile(filepath.Join(directory, "original"))
	if err != nil {
		return err
	}
	var files []entry
	data, err := os.ReadFile(filepath.Join(directory, "inventory.json"))
	if err != nil {
		return err
	}
	if err = json.Unmarshal(data, &files); err != nil {
		return err
	}
	versionPath := filepath.Join(directory, "version.bin")
	version := readVersion(versionPath, exe)
	os.Remove(versionPath)
	if len(r.Addons) > 0 {
		// Resolve only files copied by the Android picker, never paths from the WebView.
		for id := range r.Addons {
			if addonRules[id] == nil {
				return fmt.Errorf("Nexus · invalid ID")
			}
			r.Addons[id] = filepath.Join(directory, "nexus-"+id)
		}
		progressText.Store("imports:0")
		if err = r.readAddons(context.Background(), version, filepath.Join(directory, "imports")); err != nil {
			return err
		}
	}
	record, err := os.ReadFile(filepath.Join(directory, recordName))
	if err != nil && !os.IsNotExist(err) {
		return err
	}
	if err = r.load(record, version); err != nil {
		return err
	}
	r.localIni, _ = os.ReadFile(filepath.Join(directory, "existing.ini"))
	r.localCfg, _ = os.ReadFile(filepath.Join(directory, "existing.cfg"))
	plan, err := r.decide(files, raw, exe, version)
	if err != nil {
		return err
	}
	if plan.Review == nil {
		if len(plan.need) > 0 {
			var st syscall.Statfs_t
			need := uint64(800 * block)
			if plan.need["various"] {
				need += 4500 * block
			}
			if syscall.Statfs(directory, &st) == nil && uint64(st.Bavail)*uint64(st.Bsize) < need {
				return fmt.Errorf("%s %.1f GB", r.t("Free space needed for mods", "Свободное место для модов"), float64(need)/1e9)
			}
		}
		if err = r.stage(context.Background(), plan, directory, "", func(action string, n int) {
			progressText.Store(fmt.Sprintf("%s:%d", action, n))
		}); err != nil {
			return err
		}
	}
	data, err = json.Marshal(plan)
	if err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(directory, "result.json"), data, 0600)
}

//export Java_iv_librecity_MainActivity_search
func Java_iv_librecity_MainActivity_search(e *C.JNIEnv, _ C.jclass, folder, query C.jstring) C.jstring {
	return javaString(e, findModels(nativeString(e, folder), nativeString(e, query)))
}

//export Java_iv_librecity_MainActivity_profile
func Java_iv_librecity_MainActivity_profile(e *C.JNIEnv, _ C.jclass, record C.jstring) C.jstring {
	l, err := readLibrary([]byte(nativeString(e, record)))
	if err != nil {
		l = library{Error: err.Error()}
	} else {
		l.Configs = map[string]string{}
		for name := range l.Saved.Managed {
			if editable(name) {
				l.Configs[name] = ""
			}
		}
	}
	b, _ := json.Marshal(l)
	return javaString(e, string(b))
}
