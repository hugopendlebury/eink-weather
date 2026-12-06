import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.security.SecureRandom;
import java.util.Date;

import eink.weather.net.ChainVerifier;
import eink.weather.net.HttpsFetcher;
import eink.weather.net.Sntp;

/** Desktop smoke test of the device's network code: SNTP, TLS 1.2/1.3 with the bundled roots, and a rejection case. */
public class DesktopCheck {
    public static void main(String[] args) throws Exception {
        String url = args[0];
        ChainVerifier verifier = new ChainVerifier();
        for (File f : new File(args[1]).listFiles()) {
            FileInputStream in = new FileInputStream(f);
            try {
                verifier.addAnchorPem(in);
            } finally {
                in.close();
            }
        }
        System.out.println("anchors: " + verifier.anchorCount());

        Date now;
        try {
            long t = Sntp.query("pool.ntp.org", 5000);
            System.out.println("SNTP: " + new Date(t) + " (clock offset " + (t - System.currentTimeMillis()) + " ms)");
            now = new Date(t);
        } catch (IOException e) {
            System.out.println("SNTP failed: " + e);
            now = new Date();
        }

        HttpsFetcher.Logger log = new HttpsFetcher.Logger() {
            public void log(String message) {
                System.out.println("  " + message);
            }
        };
        HttpsFetcher fetcher = new HttpsFetcher(verifier, new SecureRandom(), log, 20000);
        HttpsFetcher.Response r = fetcher.get(url, now);
        System.out.println("GET " + url + " -> " + r.status + ", " + r.body.length + " bytes, "
                + r.headers.get("content-type"));

        // must fail: a host whose chain does not end in the bundled (Let's Encrypt) roots
        expectFailure(fetcher, "https://data.ecmwf.int/", now, "untrusted root");
        // must fail: certificates checked against a date after the leaf expires
        expectFailure(fetcher, url, new Date(now.getTime() + 400L * 24 * 3600 * 1000), "expired");
        System.out.println("OK");
    }

    private static void expectFailure(HttpsFetcher fetcher, String url, Date now, String what) throws Exception {
        try {
            fetcher.get(url, now);
        } catch (IOException e) {
            System.out.println("rejected (" + what + "): " + e.getMessage());
            return;
        }
        throw new AssertionError("expected " + what + " to be rejected: " + url);
    }
}
