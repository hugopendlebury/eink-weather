package eink.weather.net;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

import org.bouncycastle.asn1.ASN1ObjectIdentifier;
import org.bouncycastle.asn1.x509.BasicConstraints;
import org.bouncycastle.asn1.x509.Extension;
import org.bouncycastle.asn1.x509.Extensions;
import org.bouncycastle.asn1.x509.GeneralName;
import org.bouncycastle.asn1.x509.GeneralNames;
import org.bouncycastle.asn1.x509.SubjectPublicKeyInfo;
import org.bouncycastle.asn1.x9.X9ObjectIdentifiers;
import org.bouncycastle.cert.X509CertificateHolder;
import org.bouncycastle.operator.ContentVerifierProvider;
import org.bouncycastle.operator.DefaultDigestAlgorithmIdentifierFinder;
import org.bouncycastle.operator.bc.BcECContentVerifierProviderBuilder;
import org.bouncycastle.operator.bc.BcRSAContentVerifierProviderBuilder;
import org.bouncycastle.util.Arrays;
import org.bouncycastle.util.encoders.Base64;

/**
 * Verifies a server's certificate chain against a small, bundled set of trust anchors.
 *
 * Android 2.2's own trust store is from 2011 and its TLS stack can't be used, so this replaces it:
 * the chain must link (by signature) from the leaf to a certificate signed by, or identical in key to, one of
 * the anchors; every certificate must be valid at {@code now} (taken from the network, not the device clock);
 * every issuer must be a CA; and the leaf's subjectAltName must match the host.
 */
public final class ChainVerifier {

    private final List<X509CertificateHolder> anchors = new ArrayList<X509CertificateHolder>();

    public void addAnchorPem(InputStream in) throws IOException {
        String pem = new String(readAll(in), "US-ASCII");
        int from = 0;
        while (true) {
            int begin = pem.indexOf("-----BEGIN CERTIFICATE-----", from);
            if (begin < 0) {
                break;
            }
            int end = pem.indexOf("-----END CERTIFICATE-----", begin);
            if (end < 0) {
                throw new IOException("unterminated PEM certificate");
            }
            String body = pem.substring(begin + 27, end).replaceAll("\\s", "");
            anchors.add(new X509CertificateHolder(Base64.decode(body)));
            from = end + 25;
        }
    }

    public int anchorCount() {
        return anchors.size();
    }

    /** Throws IOException unless {@code chain} (leaf first, DER encoded) is trusted for {@code host} at {@code now}. */
    public void verify(byte[][] chain, String host, Date now) throws IOException {
        if (chain.length == 0) {
            throw new IOException("server sent no certificate");
        }
        X509CertificateHolder[] certs = new X509CertificateHolder[chain.length];
        for (int i = 0; i < chain.length; i++) {
            certs[i] = new X509CertificateHolder(chain[i]);
        }
        X509CertificateHolder leaf = certs[0];
        if (!hostMatches(leaf, host)) {
            throw new IOException("certificate is not for " + host);
        }
        X509CertificateHolder current = leaf;
        for (int depth = 0; depth < 8; depth++) {
            checkDate(current, now);
            // 1. is current itself an anchor (same key and subject)?  2. signed by an anchor?
            for (X509CertificateHolder anchor : anchors) {
                if (sameKey(current, anchor) && current.getSubject().equals(anchor.getSubject())) {
                    return;
                }
            }
            for (X509CertificateHolder anchor : anchors) {
                if (current.getIssuer().equals(anchor.getSubject()) && signedBy(current, anchor)) {
                    checkDate(anchor, now);
                    return;
                }
            }
            // 3. otherwise walk to the issuer among the certificates the server sent
            X509CertificateHolder issuer = null;
            for (X509CertificateHolder candidate : certs) {
                if (candidate != current && current.getIssuer().equals(candidate.getSubject())
                        && isCa(candidate) && signedBy(current, candidate)) {
                    issuer = candidate;
                    break;
                }
            }
            if (issuer == null) {
                throw new IOException("certificate chain does not lead to a trusted root (stopped at "
                        + current.getSubject() + ", issued by " + current.getIssuer() + ")");
            }
            current = issuer;
        }
        throw new IOException("certificate chain too long");
    }

    private static void checkDate(X509CertificateHolder cert, Date now) throws IOException {
        if (!cert.isValidOn(now)) {
            throw new IOException("certificate " + cert.getSubject() + " not valid on " + now + " (valid "
                    + cert.getNotBefore() + " to " + cert.getNotAfter() + ")");
        }
    }

    private static boolean sameKey(X509CertificateHolder a, X509CertificateHolder b) throws IOException {
        return Arrays.areEqual(a.getSubjectPublicKeyInfo().getEncoded(), b.getSubjectPublicKeyInfo().getEncoded());
    }

    private static boolean isCa(X509CertificateHolder cert) {
        Extensions ext = cert.getExtensions();
        BasicConstraints bc = ext == null ? null : BasicConstraints.fromExtensions(ext);
        return bc != null && bc.isCA();
    }

    private static boolean signedBy(X509CertificateHolder cert, X509CertificateHolder issuer) {
        try {
            SubjectPublicKeyInfo key = issuer.getSubjectPublicKeyInfo();
            ASN1ObjectIdentifier alg = key.getAlgorithm().getAlgorithm();
            ContentVerifierProvider provider;
            if (X9ObjectIdentifiers.id_ecPublicKey.equals(alg)) {
                provider = new BcECContentVerifierProviderBuilder(new DefaultDigestAlgorithmIdentifierFinder()).build(issuer);
            } else {
                provider = new BcRSAContentVerifierProviderBuilder(new DefaultDigestAlgorithmIdentifierFinder()).build(issuer);
            }
            return cert.isSignatureValid(provider);
        } catch (Exception e) {
            return false;
        }
    }

    static boolean hostMatches(X509CertificateHolder leaf, String host) {
        Extensions ext = leaf.getExtensions();
        GeneralNames names = ext == null ? null : GeneralNames.fromExtensions(ext, Extension.subjectAlternativeName);
        if (names == null) {
            return false;
        }
        String h = host.toLowerCase(Locale.US);
        for (GeneralName name : names.getNames()) {
            if (name.getTagNo() != GeneralName.dNSName) {
                continue;
            }
            String pattern = name.getName().toString().toLowerCase(Locale.US);
            if (pattern.equals(h)) {
                return true;
            }
            // one-label wildcard: *.github.io matches user.github.io but not a.b.github.io or github.io
            if (pattern.startsWith("*.")) {
                int dot = h.indexOf('.');
                if (dot > 0 && h.substring(dot).equals(pattern.substring(1))) {
                    return true;
                }
            }
        }
        return false;
    }

    static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
        }
        return out.toByteArray();
    }
}
