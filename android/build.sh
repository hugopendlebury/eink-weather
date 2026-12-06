#!/usr/bin/env bash
# Builds the PRS-T1 weather APK (Android 2.2 / API 8) without Gradle or an installed Android SDK.
#
#   ./build.sh            -> build/eink-weather.apk
#   ./build.sh desktop    -> also runs the TLS client on this machine's JVM against $URL (a smoke test)
#
# Needs: a JDK (17+), curl, unzip, python3. Everything else is downloaded once into .tools/ and checked by SHA-256.
set -euo pipefail
cd "$(dirname "$0")"

BC=1.87
R8=9.5.34
AAPT2=9.5.3-16666295
APKSIG=9.5.3
URL="${URL:-https://hugopendlebury.github.io/eink-weather/weather.png}"

TOOLS=.tools
OUT=build
mkdir -p "$TOOLS" "$OUT"

case "$(uname -s)" in
  Darwin) AAPT2_OS=osx; AAPT2_SHA=a43df4c45549e8a877a8d61b130ee255669eec8a36064f2fc8cd58206457f2a3 ;;
  Linux) AAPT2_OS=linux; AAPT2_SHA=fa1014cb1431622d292ef55ba870e75882ea19987bec541698b912f446a2d08f ;;
  *) echo "unsupported OS" >&2; exit 1 ;;
esac

MAVEN=https://repo1.maven.org/maven2
GOOGLE=https://dl.google.com/dl/android/maven2

# name|url|sha256
DOWNLOADS=(
  "bcprov.jar|$MAVEN/org/bouncycastle/bcprov-jdk15to18/$BC/bcprov-jdk15to18-$BC.jar|0f1ae1e90adbdf1804f53c5bd3b5e43085ae367c0bd82f1035911a810d9e796d"
  "bctls.jar|$MAVEN/org/bouncycastle/bctls-jdk15to18/$BC/bctls-jdk15to18-$BC.jar|2366fc66e2a6ee121cb903e6bb63fdd0546aa57c95a4b20066f05ac35c3c6cfb"
  "bcutil.jar|$MAVEN/org/bouncycastle/bcutil-jdk15to18/$BC/bcutil-jdk15to18-$BC.jar|103a4bd0665d328ead3e52488f52e21a3ab01f0c0937c3c4ffdf8eefb8c93df3"
  "bcpkix.jar|$MAVEN/org/bouncycastle/bcpkix-jdk15to18/$BC/bcpkix-jdk15to18-$BC.jar|c7dd4f507217399a0c7bb9737e4521077ce80a445f2752d83988ae08ece9a91d"
  "r8.jar|$GOOGLE/com/android/tools/r8/$R8/r8-$R8.jar|4707833a0187bc2715a0f7da0193954a27e411bfdf2f4ebdd320d35fdb630a35"
  "apksig.jar|$GOOGLE/com/android/tools/build/apksig/$APKSIG/apksig-$APKSIG.jar|7ae2e5980c77d853e3513074ee7c822bbdcdcde1668889d17faa7fe8bc8aa821"
  "aapt2-$AAPT2_OS.jar|$GOOGLE/com/android/tools/build/aapt2/$AAPT2/aapt2-$AAPT2-$AAPT2_OS.jar|$AAPT2_SHA"
  "android-2.2.zip|https://dl.google.com/android/repository/android-2.2_r03.zip|7c9ea1bd7cb225504bd085d7c93ae27d52bd88d29b621d28108f82fef68177c0"
)

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }

for entry in "${DOWNLOADS[@]}"; do
  IFS='|' read -r name url want <<<"$entry"
  if [[ ! -f "$TOOLS/$name" ]]; then
    echo "downloading $name"
    curl -fsSL -o "$TOOLS/$name.part" "$url"
    mv "$TOOLS/$name.part" "$TOOLS/$name"
  fi
  got=$(sha256 "$TOOLS/$name")
  if [[ "$want" != SHA_* && "$got" != "$want" ]]; then
    echo "checksum mismatch for $name: $got" >&2; exit 1
  fi
done

# API 8 android.jar (only the stubs we compile against) and the aapt2 binary
if [[ ! -f "$TOOLS/android.jar" ]]; then
  unzip -p "$TOOLS/android-2.2.zip" '*/android.jar' > "$TOOLS/android.jar"
fi
if [[ ! -x "$TOOLS/aapt2" ]]; then
  unzip -o -q "$TOOLS/aapt2-$AAPT2_OS.jar" aapt2 -d "$TOOLS" && chmod +x "$TOOLS/aapt2"
fi

BCJARS="$TOOLS/bcprov.jar:$TOOLS/bctls.jar:$TOOLS/bcutil.jar:$TOOLS/bcpkix.jar"
# BouncyCastle's jars are signed; their META-INF would be copied into (and invalidate) the shrunk output
for j in bcprov bctls bcutil bcpkix; do
  if [[ ! -f "$TOOLS/$j-nometa.jar" ]]; then
    cp "$TOOLS/$j.jar" "$TOOLS/$j-nometa.jar" && zip -q -d "$TOOLS/$j-nometa.jar" 'META-INF/*' >/dev/null
  fi
done
BCIN=("$TOOLS/bcprov-nometa.jar" "$TOOLS/bctls-nometa.jar" "$TOOLS/bcutil-nometa.jar" "$TOOLS/bcpkix-nometa.jar")

# --- desktop smoke test of the pure-Java network code ----------------------------------------------
if [[ "${1:-}" == "desktop" ]]; then
  rm -rf "$OUT/desktop" && mkdir -p "$OUT/desktop"
  javac -d "$OUT/desktop" -cp "$BCJARS" $(find src/eink/weather/net -name '*.java') tools/DesktopCheck.java
  java -cp "$OUT/desktop:$BCJARS" DesktopCheck "$URL" assets/roots
  exit 0
fi

# --- compile -----------------------------------------------------------------------------------------
rm -rf "$OUT/classes" "$OUT/dex" && mkdir -p "$OUT/classes" "$OUT/dex"
BUILD_TIME=$(date +%s)000
sed "s/BUILD_TIME_MS = 0L/BUILD_TIME_MS = ${BUILD_TIME}L/" src/eink/weather/BuildInfo.java.in > "$OUT/BuildInfo.java"
javac -source 8 -target 8 -Xlint:-options -nowarn -encoding UTF-8 \
  -bootclasspath "$TOOLS/android.jar" -cp "$TOOLS/android.jar:$BCJARS" \
  -d "$OUT/classes" $(find src -name '*.java') "$OUT/BuildInfo.java" 2>&1 | grep -v '^Note:' || true
[[ -f "$OUT/classes/eink/weather/WeatherActivity.class" ]] || { echo "javac failed" >&2; exit 1; }
(cd "$OUT/classes" && jar cf ../app-classes.jar .)

# --- R8: shrink BouncyCastle, repackage it away from Android 2.2's own org.bouncycastle, dex for API 8 ----
java -cp "$TOOLS/r8.jar" com.android.tools.r8.R8 --release --min-api 8 \
  --lib "$TOOLS/android.jar" --pg-conf proguard.pro \
  --output "$OUT/dex" "$OUT/app-classes.jar" "${BCIN[@]}"

# Same shrink as class files, plus the desktop check program, to (1) check every platform reference exists in the
# API 8 android.jar and (2) run the shrunk, repackaged TLS code on this JVM (R8 must not have broken it).
rm -rf "$OUT/cf" && mkdir -p "$OUT/cf/check"
javac --release 8 -nowarn -cp "$OUT/classes" -d "$OUT/cf/check" tools/DesktopCheck.java
(cd "$OUT/cf/check" && jar cf ../check.jar .)
printf -- '-keep class DesktopCheck { public static void main(java.lang.String[]); }\n' > "$OUT/cf/check.pro"
java -cp "$TOOLS/r8.jar" com.android.tools.r8.R8 --release --classfile \
  --lib "$TOOLS/android.jar" --pg-conf proguard.pro --pg-conf "$OUT/cf/check.pro" \
  --output "$OUT/cf/shrunk.jar" "$OUT/app-classes.jar" "$OUT/cf/check.jar" \
  "${BCIN[@]}"
python3 tools/check_api.py "$OUT/cf/shrunk.jar" "$TOOLS/android.jar"
if [[ "${SKIP_NET_TEST:-0}" != 1 ]]; then
  java -cp "$OUT/cf/shrunk.jar" DesktopCheck "$URL" assets/roots
fi

# --- package -----------------------------------------------------------------------------------------
"$TOOLS/aapt2" link -o "$OUT/unsigned.apk" -I "$TOOLS/android.jar" --manifest AndroidManifest.xml \
  --min-sdk-version 8 --target-sdk-version 8 -A assets
(cd "$OUT/dex" && zip -q -u ../unsigned.apk classes.dex)

KEYSTORE="${KEYSTORE:-$HOME/.android/eink-weather.keystore}"
if [[ ! -f "$KEYSTORE" ]]; then
  mkdir -p "$(dirname "$KEYSTORE")"
  keytool -genkeypair -keystore "$KEYSTORE" -storetype PKCS12 -storepass eink-weather -keypass eink-weather \
    -alias eink -keyalg RSA -keysize 2048 -validity 36500 -dname "CN=eink-weather" >/dev/null
fi
mkdir -p "$OUT/tools"
javac -nowarn -cp "$TOOLS/apksig.jar" -d "$OUT/tools" tools/ApkSign.java
java -cp "$TOOLS/apksig.jar:$OUT/tools" ApkSign "$OUT/unsigned.apk" "$OUT/eink-weather.apk" "$KEYSTORE" eink-weather eink
ls -la "$OUT/eink-weather.apk"
