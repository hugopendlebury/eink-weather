package eink.weather;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.SecureRandom;
import java.util.Date;

import android.content.Context;
import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.net.wifi.WifiManager;

import eink.weather.net.ChainVerifier;
import eink.weather.net.HttpsFetcher;
import eink.weather.net.Sntp;

/** One refresh: Wi-Fi on, network time, HTTPS download with the bundled TLS stack, save, Wi-Fi back off. */
final class Updater {
    static final String IMAGE = "weather.png";

    interface Done {
        void done(Bitmap bitmap, String error);
    }

    private final Context context;
    private final Config config;
    private final Log log;

    Updater(Context context, Config config, Log log) {
        this.context = context.getApplicationContext();
        this.config = config;
        this.log = log;
    }

    /**
     * Runs on a background thread and calls {@code done} there, only after Wi-Fi is back as it was, so a refresh started
     * from {@code done} can't have Wi-Fi switched off underneath it.
     */
    void run(Done done) {
        final Bitmap[] result = new Bitmap[1];
        final String[] error = new String[1];
        attempt(new Done() {
            public void done(Bitmap bitmap, String message) {
                result[0] = bitmap;
                error[0] = message;
            }
        });
        done.done(result[0], error[0]);
    }

    private void attempt(Done done) {
        WifiManager wifi = (WifiManager) context.getSystemService(Context.WIFI_SERVICE);
        WifiManager.WifiLock wifiLock = wifi.createWifiLock("EinkWeather");
        boolean switchedOn = false;
        try {
            wifiLock.acquire();
            if (!wifi.isWifiEnabled()) {
                log.log("switching Wi-Fi on");
                wifi.setWifiEnabled(true);
                switchedOn = true;
            }
            if (!waitForNetwork(90)) {
                done.done(null, "no network after 90 s");
                return;
            }
            Date now = networkTime();
            ChainVerifier verifier = loadAnchors();
            HttpsFetcher fetcher = new HttpsFetcher(verifier, seededRandom(), log, 30000);

            IOException last = null;
            for (int attempt = 1; attempt <= 3; attempt++) {
                try {
                    long start = System.currentTimeMillis();
                    HttpsFetcher.Response r = fetcher.get(config.url, now);
                    log.log("GET " + config.url + " -> " + r.status + ", " + r.body.length + " bytes in "
                            + (System.currentTimeMillis() - start) + " ms");
                    if (r.status != 200) {
                        throw new IOException("HTTP " + r.status);
                    }
                    Bitmap bitmap = BitmapFactory.decodeByteArray(r.body, 0, r.body.length);
                    if (bitmap == null) {
                        throw new IOException("not an image");
                    }
                    save(r.body);
                    done.done(bitmap, null);
                    return;
                } catch (IOException e) {
                    last = e;
                    log.log("attempt " + attempt + " failed: " + e);
                    sleep(attempt * 10000L);
                }
            }
            done.done(null, String.valueOf(last));
        } catch (Throwable t) {
            log.log("refresh failed: " + t);
            done.done(null, String.valueOf(t));
        } finally {
            if (switchedOn && config.wifiOffAfter) {
                log.log("switching Wi-Fi off");
                wifi.setWifiEnabled(false);
            }
            if (wifiLock.isHeld()) {
                wifiLock.release();
            }
        }
    }

    private boolean waitForNetwork(int seconds) {
        ConnectivityManager cm = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
        for (int i = 0; i < seconds; i++) {
            NetworkInfo info = cm.getActiveNetworkInfo();
            if (info != null && info.isConnected()) {
                return true;
            }
            sleep(1000);
        }
        return false;
    }

    /** SNTP time; else the device clock, but never earlier than the build date (the clock resets to 2011 when flat). */
    private Date networkTime() {
        try {
            long t = Sntp.query(config.ntp, 5000);
            log.log("SNTP time " + new Date(t) + ", device clock off by " + (System.currentTimeMillis() - t) / 1000 + " s");
            return new Date(t);
        } catch (IOException e) {
            long t = Math.max(System.currentTimeMillis(), BuildInfo.BUILD_TIME_MS);
            log.log("SNTP failed (" + e + "), using " + new Date(t));
            return new Date(t);
        }
    }

    private ChainVerifier loadAnchors() throws IOException {
        ChainVerifier verifier = new ChainVerifier();
        AssetManager assets = context.getAssets();
        for (String name : assets.list("roots")) {
            InputStream in = assets.open("roots/" + name);
            try {
                verifier.addAnchorPem(in);
            } finally {
                in.close();
            }
        }
        return verifier;
    }

    /** Android's SecureRandom self-seeds, but add kernel entropy explicitly: it costs nothing. */
    private static SecureRandom seededRandom() {
        SecureRandom random = new SecureRandom();
        byte[] seed = new byte[32];
        FileInputStream in = null;
        try {
            in = new FileInputStream("/dev/urandom");
            int off = 0;
            while (off < seed.length) {
                int n = in.read(seed, off, seed.length - off);
                if (n < 0) {
                    break;
                }
                off += n;
            }
            random.setSeed(seed);
        } catch (IOException ignored) {
            // the self-seeded generator is still used
        } finally {
            if (in != null) {
                try {
                    in.close();
                } catch (IOException ignored) {
                    // nothing to do
                }
            }
        }
        return random;
    }

    private void save(byte[] png) throws IOException {
        File tmp = new File(context.getFilesDir(), IMAGE + ".tmp");
        FileOutputStream out = new FileOutputStream(tmp);
        try {
            out.write(png);
        } finally {
            out.close();
        }
        if (!tmp.renameTo(new File(context.getFilesDir(), IMAGE))) {
            throw new IOException("could not save image");
        }
    }

    static Bitmap loadSaved(Context context) {
        File f = new File(context.getFilesDir(), IMAGE);
        return f.exists() ? BitmapFactory.decodeFile(f.getPath()) : null;
    }

    static long savedAge(Context context) {
        File f = new File(context.getFilesDir(), IMAGE);
        return f.exists() ? System.currentTimeMillis() - f.lastModified() : Long.MAX_VALUE;
    }

    private static void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
