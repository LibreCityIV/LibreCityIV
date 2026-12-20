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
		var raw []byte
		raw, err = os.ReadFile(filepath.Join(directory, "original"))
		if err == nil {
			err = r.overlay(context.Background(), filepath.Join(directory, "output"), raw, exe, "", func(action string, n int) {
				progressText.Store(fmt.Sprintf("%s:%d", action, n))
			})
		}
	}
	progressText.Store("")
	if err != nil {
		return javaString(e, err.Error())
	}
	return javaString(e, "")
}
func main() {}
