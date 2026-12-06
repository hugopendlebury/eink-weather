import java.io.File;
import java.io.FileInputStream;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.util.Collections;

import com.android.apksig.ApkSigner;

/** Signs an APK with apksig: v1 (JAR) signing with SHA-1 digests, which is what Android 2.2 verifies, plus v2. */
public class ApkSign {
    public static void main(String[] args) throws Exception {
        File in = new File(args[0]);
        File out = new File(args[1]);
        char[] password = args[3].toCharArray();
        KeyStore ks = KeyStore.getInstance("PKCS12");
        FileInputStream f = new FileInputStream(args[2]);
        try {
            ks.load(f, password);
        } finally {
            f.close();
        }
        PrivateKey key = (PrivateKey) ks.getKey(args[4], password);
        X509Certificate cert = (X509Certificate) ks.getCertificate(args[4]);
        ApkSigner.SignerConfig signer = new ApkSigner.SignerConfig.Builder("EINK", key,
                Collections.singletonList(cert)).build();
        new ApkSigner.Builder(Collections.singletonList(signer))
                .setInputApk(in)
                .setOutputApk(out)
                .setMinSdkVersion(8)
                .setV1SigningEnabled(true)
                .setV2SigningEnabled(true)
                .build()
                .sign();
    }
}
