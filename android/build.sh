#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
SDK=$ANDROID_HOME
NDK=$(find "$SDK/ndk/28.2.13676358/toolchains/llvm/prebuilt" -mindepth 1 -maxdepth 1 -type d | head -1)
export PATH="$SDK/build-tools/36.0.0:$PATH"
JAR="$SDK/platforms/android-36/android.jar"
OUT="$PWD/build/android"
APK="$PWD/dist/LibreCityIV-Android-arm64.apk"
LIB="$OUT/lib/arm64-v8a"
mkdir -p "$LIB" "$OUT/assets" "$OUT/dex" dist
cp site/index.html "$OUT/assets/"
CGO_ENABLED=1 CC="$NDK/bin/aarch64-linux-android28-clang" GOOS=android GOARCH=arm64 \
 go build -buildmode=c-shared -trimpath -ldflags "-s -w" -o "$LIB/libprepare.so" .
aapt2 compile --dir android/res -o "$OUT/res.zip"
aapt2 link -o "$OUT/app.apk" --manifest android/AndroidManifest.xml -I "$JAR" -A "$OUT/assets" "$OUT/res.zip"
javac -encoding UTF-8 --release 8 -classpath "$JAR" -d "$OUT/classes" android/src/iv/librecity/*.java
jar cf "$OUT/app.jar" -C "$OUT/classes" .
d8 --min-api 28 --lib "$JAR" --output "$OUT/dex" "$OUT/app.jar"
(cd "$OUT/dex" && zip -q "$OUT/app.apk" classes.dex)
(cd "$OUT" && zip -0q app.apk lib/arm64-v8a/libprepare.so)
zipalign -P 16 -f 4 "$OUT/app.apk" "$OUT/aligned.apk"
(
umask 077
mkdir -p private
if [ ! -f private/preview.jks ]; then
 openssl rand -hex 32 > private/preview.key
 keytool -genkeypair -alias preview -keystore private/preview.jks -storepass:file private/preview.key \
  -keyalg RSA -keysize 3072 -validity 3650 -dname "CN=LibreCity IV Preview"
fi
apksigner sign --ks private/preview.jks --ks-pass file:private/preview.key --out "$APK" "$OUT/aligned.apk"
)
apksigner verify --verbose "$APK"
