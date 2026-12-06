# Keep the entry points named in AndroidManifest.xml; everything else (most of BouncyCastle) is shrunk away.
-keep public class eink.weather.WeatherActivity { public *; protected *; }
-keep public class eink.weather.AlarmReceiver { public *; }

# Android 2.2 has its own, older org.bouncycastle classes on the boot classpath, and the boot copy would win.
# Renaming and moving every remaining class into one package of ours avoids the clash.
-repackageclasses 'eink.weather.z'
-allowaccessmodification

# BouncyCastle refers to optional classes (JNDI, java.util.logging handlers, ...) that are not on Android.
# tools/check_api.py checks every reference the shrunk code still makes against the API 8 android.jar instead.
-dontwarn **
-dontnote **
-ignorewarnings

-keepattributes SourceFile,LineNumberTable
