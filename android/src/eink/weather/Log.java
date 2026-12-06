package eink.weather;

import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

import eink.weather.net.HttpsFetcher;

/**
 * Logs to logcat and to {@code eink_weather.log} on the reader's storage, so it can be read over USB without adb.
 */
final class Log implements HttpsFetcher.Logger {
    private static final String TAG = "EinkWeather";
    private static final long MAX_BYTES = 128 * 1024;
    private final SimpleDateFormat format = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US);

    public synchronized void log(String message) {
        android.util.Log.i(TAG, message);
        File f = new File(Config.storageRoot(), "eink_weather.log");
        try {
            if (f.length() > MAX_BYTES) {
                File old = new File(Config.storageRoot(), "eink_weather.log.1");
                old.delete();
                f.renameTo(old);
            }
            FileWriter w = new FileWriter(f, true);
            try {
                w.write(format.format(new Date()) + " " + message + "\n");
            } finally {
                w.close();
            }
        } catch (IOException ignored) {
            // storage not mounted (e.g. while the reader is in USB data transfer mode)
        }
    }
}
