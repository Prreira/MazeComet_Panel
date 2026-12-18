#!/bin/bash
# Cria painel-ecra.apk (precisa de: aapt, android-sdk-platform-23, dalvik-exchange, zipalign, apksigner, JDK)
set -e
cd "$(dirname "$0")"
SDK=/usr/lib/android-sdk/platforms/android-23/android.jar
rm -rf build && mkdir -p build/classes
aapt package -f -M AndroidManifest.xml -S res -I "$SDK" -F build/base.apk
javac -source 8 -target 8 -Xlint:-options -encoding UTF-8 -bootclasspath "$SDK" -d build/classes $(find src -name '*.java')
dalvik-exchange --dex --output=build/classes.dex build/classes
(cd build && aapt add base.apk classes.dex > /dev/null)
zipalign -f 4 build/base.apk build/alinhado.apk
[ -f chave.jks ] || keytool -genkeypair -keystore chave.jks -storepass painelecra -keypass painelecra -alias painel \
    -keyalg RSA -keysize 2048 -validity 20000 -dname "CN=Painel Ecra" > /dev/null 2>&1
apksigner sign --ks chave.jks --ks-pass pass:painelecra --key-pass pass:painelecra --ks-key-alias painel \
    --out painel-ecra.apk build/alinhado.apk
echo "OK: $(ls -la painel-ecra.apk)"
