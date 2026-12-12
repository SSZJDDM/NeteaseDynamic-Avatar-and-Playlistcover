#!/usr/bin/env bash
# 网易云动态头像 & 歌单封面 —— Android 构建脚本（无需 Gradle）
# 依赖：JDK 17+、Android SDK（build-tools 35+ 与 android-34 平台，或合并布局的 SDK）、python3
# 用法：ANDROID_SDK_ROOT=/path/to/sdk bash build_apk.sh
set -e
cd "$(dirname "$0")"

SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-}}"
if [ -z "$SDK" ]; then
  echo "请先设置 ANDROID_SDK_ROOT（或 ANDROID_HOME）指向 Android SDK 目录" >&2
  exit 1
fi

BT="${ANDROID_BUILD_TOOLS:-}"
if [ -z "$BT" ]; then
  for candidate in "$SDK/build-tools/35.0.0" "$SDK/build-tools/34.0.0" "$SDK"; do
    if [ -e "$candidate/aapt2" ] || [ -e "$candidate/aapt2.exe" ]; then BT="$candidate"; break; fi
  done
fi
ANDROID_JAR="${ANDROID_JAR:-}"
if [ -z "$ANDROID_JAR" ]; then
  for candidate in "$SDK/platforms/android-34/android.jar" "$SDK/android.jar"; do
    if [ -f "$candidate" ]; then ANDROID_JAR="$candidate"; break; fi
  done
fi

resolve() {
  for ext in "" ".exe" ".bat"; do
    if [ -e "$BT/$1$ext" ]; then echo "$BT/$1$ext"; return; fi
  done
}
AAPT2="$(resolve aapt2)"
D8="$(resolve d8)"
ZIPALIGN="$(resolve zipalign)"
APKSIGNER="$(resolve apksigner)"
for pair in "aapt2:$AAPT2" "d8:$D8" "zipalign:$ZIPALIGN" "apksigner:$APKSIGNER" "android.jar:$ANDROID_JAR"; do
  if [ -z "${pair#*:}" ]; then echo "缺少 ${pair%%:*}，请检查 Android SDK 与 ANDROID_BUILD_TOOLS" >&2; exit 1; fi
done

rm -rf build/classes build/dex build/base.apk build/unaligned.apk build/aligned.apk
mkdir -p build/classes build/dex

echo "== aapt2 compile"
"$AAPT2" compile --dir res -o build/res.zip

echo "== aapt2 link"
"$AAPT2" link -o build/base.apk -I "$ANDROID_JAR" \
  --manifest AndroidManifest.xml -R build/res.zip -A assets \
  --min-sdk-version 24 --target-sdk-version 34 \
  --version-code 4 --version-name "1.1.0" --auto-add-overlay

echo "== javac"
find java -name "*.java" > build/sources.txt
javac -nowarn -source 8 -target 8 -cp "$ANDROID_JAR" -d build/classes @build/sources.txt 2>&1 | grep -v "^Note" || true

echo "== d8"
find build/classes -name "*.class" > build/classes.txt
"$D8" --lib "$ANDROID_JAR" --min-api 24 --output build/dex @build/classes.txt

echo "== package"
python - <<'PY'
import os, shutil, zipfile
shutil.copyfile("build/base.apk", "build/unaligned.apk")
with zipfile.ZipFile("build/unaligned.apk", "a", zipfile.ZIP_DEFLATED) as z:
    z.write("build/dex/classes.dex", "classes.dex")
print("packaged", os.path.getsize("build/unaligned.apk"))
PY

echo "== align"
"$ZIPALIGN" -f 4 build/unaligned.apk build/aligned.apk

echo "== sign"
if [ ! -f build/debug.keystore ]; then
  keytool -genkeypair -v -keystore build/debug.keystore -storepass android -keypass android \
    -alias navatar -keyalg RSA -keysize 2048 -validity 3650 \
    -dname "CN=Navatar, OU=Dev, O=SSZJDDM, L=CN, ST=CN, C=CN" >/dev/null 2>&1
fi
"$APKSIGNER" sign --ks build/debug.keystore --ks-pass pass:android --key-pass pass:android \
  --v1-signing-enabled true --v2-signing-enabled true \
  --out build/NeteaseAvatar.apk build/aligned.apk

ls -la build/NeteaseAvatar.apk
echo BUILD_OK
