#!/bin/sh
# build_hasp.sh — hasp full artifact pipeline (reproducible)
# Requires: docker, JDK 17 (e.g. brew install openjdk@17), and an Android SDK
# rooted at $ANDROID_SDK with build-tools (android-14 dir) + platforms/android-34
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_SDK:-$HOME/android-sdk}"
BT="$SDK/bt/android-14"
PLATFORM="$SDK/plat/android-34"
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@17}"
export PATH="$JAVA_HOME/bin:$PATH"
OUT="$ROOT/build"
rm -rf "$OUT"; mkdir -p "$OUT/so" "$OUT/classes" "$OUT/dex" "$OUT/res" "$OUT/pkg"

# ---- 1. native lib (arm64 linux) -------------------------------------
# jni headers from temurin image (tar to host), compile via gcc:14
docker run --rm eclipse-temurin:17-jdk \
  sh -c 'cd "$JAVA_HOME" && tar czf - include' | tar xzf - -C "$OUT"
mv "$OUT/include" "$OUT/jni"
docker run --rm -v "$ROOT:/w:ro" -v "$OUT:/o" gcc:14 \
  gcc -O2 -shared -fPIC -fstack-protector-strong -Wall \
  -I/o/jni -I/o/jni/linux -o /o/so/libhasp.so /w/src/hasp_native.c
docker run --rm -v "$OUT/so:/s" gcc:14 strip --strip-unneeded /s/libhasp.so
file "$OUT/so/libhasp.so"

# ---- 2. java -> class -----------------------------------------------
javac -bootclasspath "$PLATFORM/android.jar" -source 8 -target 8 \
  -d "$OUT/classes" $(find "$ROOT/apk/src" -name '*.java') 2>/dev/null

# ---- 3. class -> dex --------------------------------------------------
"$BT/d8" --release --lib "$PLATFORM/android.jar" --min-api 24 \
  --output "$OUT/dex" $(find "$OUT/classes" -name '*.class')

# ---- 4. resources + manifest binary ---------------------------------
"$BT/aapt2" compile --dir "$ROOT/apk/res" -o "$OUT/res/res.zip" 2>/dev/null || {
  mkdir -p "$ROOT/apk/res/values"
  printf '<?xml version="1.0" encoding="utf-8"?>\n<resources><string name="app_name">HaspVault</string></resources>\n' > "$ROOT/apk/res/values/strings.xml"
  "$BT/aapt2" compile --dir "$ROOT/apk/res" -o "$OUT/res/res.zip"
}
"$BT/aapt2" link -o "$OUT/pkg/base.apk" -I "$PLATFORM/android.jar" \
  --manifest "$ROOT/apk/AndroidManifest.xml" "$OUT/res/res.zip"

# ---- 5. assemble: dex + native lib into the apk ----------------------
cd "$OUT/pkg"
rm -rf staged
mkdir -p staged/lib/arm64-v8a
unzip -q -o base.apk -d staged
cp "$OUT/dex/classes.dex" staged/classes.dex
cp "$OUT/so/libhasp.so" staged/lib/arm64-v8a/libhasp.so
( cd staged && zip -q -X -r ../hasp-unsigned.apk . )

# ---- 6. zipalign + sign (test keystore, placeholder pass) ------------
if [ ! -f "$ROOT/hasp-test-keystore.jks" ]; then
  keytool -genkeypair -keystore "$ROOT/hasp-test-keystore.jks" \
    -storepass hasptest -keypass hasptest -alias hasp \
    -keyalg RSA -keysize 2048 -validity 3650 \
    -dname "CN=hasp-test,OU=forge,O=pentest,L=Tokyo,C=JP" >/dev/null 2>&1
fi
"$BT/zipalign" -f 4 hasp-unsigned.apk hasp-aligned.apk
"$BT/apksigner" sign --ks "$ROOT/hasp-test-keystore.jks" \
  --ks-pass pass:hasptest --key-pass pass:hasptest hasp-aligned.apk
cp hasp-aligned.apk "$ROOT/hasp.apk"
"$BT/apksigner" verify --print-certs "$ROOT/hasp.apk" | head -3
echo "APK: $ROOT/hasp.apk ($(wc -c < "$ROOT/hasp.apk") bytes)"
