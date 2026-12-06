package eink.weather.net;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.security.SecureRandom;
import java.util.Date;
import java.util.Hashtable;
import java.util.Locale;
import java.util.Vector;

import org.bouncycastle.tls.Certificate;
import org.bouncycastle.tls.CertificateRequest;
import org.bouncycastle.tls.DefaultTlsClient;
import org.bouncycastle.tls.NameType;
import org.bouncycastle.tls.ProtocolVersion;
import org.bouncycastle.tls.ServerName;
import org.bouncycastle.tls.TlsAuthentication;
import org.bouncycastle.tls.TlsClientProtocol;
import org.bouncycastle.tls.TlsCredentials;
import org.bouncycastle.tls.TlsServerCertificate;
import org.bouncycastle.tls.crypto.impl.bc.BcTlsCrypto;
import org.bouncycastle.util.Strings;

/**
 * HTTPS GET with BouncyCastle's own TLS 1.2 / 1.3 client (pure Java, so it runs on Android 2.2's Dalvik, whose
 * platform TLS is 1.0 only). Plain {@code http://} URLs are fetched without TLS.
 */
public final class HttpsFetcher {

    /** Where diagnostics go (logcat on the device, stderr on a desktop). */
    public interface Logger {
        void log(String message);
    }

    public static final class Response {
        public final int status;
        public final Hashtable<String, String> headers;
        public final byte[] body;
        public final String tls;

        Response(int status, Hashtable<String, String> headers, byte[] body, String tls) {
            this.status = status;
            this.headers = headers;
            this.body = body;
            this.tls = tls;
        }
    }

    private static final int MAX_BODY = 4 * 1024 * 1024;

    private final ChainVerifier verifier;
    private final SecureRandom random;
    private final Logger logger;
    private final int timeoutMs;

    public HttpsFetcher(ChainVerifier verifier, SecureRandom random, Logger logger, int timeoutMs) {
        this.verifier = verifier;
        this.random = random;
        this.logger = logger;
        this.timeoutMs = timeoutMs;
    }

    /** GETs {@code url}, following up to 3 redirects; certificates are checked against {@code now}. */
    public Response get(String url, Date now) throws IOException {
        for (int redirects = 0; redirects < 4; redirects++) {
            Response r = getOnce(url, now);
            String location = r.headers.get("location");
            if ((r.status == 301 || r.status == 302 || r.status == 307 || r.status == 308) && location != null) {
                url = location.startsWith("/") ? origin(url) + location : location;
                logger.log("redirect to " + url);
                continue;
            }
            return r;
        }
        throw new IOException("too many redirects");
    }

    private static String origin(String url) {
        int slash = url.indexOf('/', url.indexOf("://") + 3);
        return slash < 0 ? url : url.substring(0, slash);
    }

    private Response getOnce(String url, final Date now) throws IOException {
        boolean https;
        if (url.startsWith("https://")) {
            https = true;
        } else if (url.startsWith("http://")) {
            https = false;
        } else {
            throw new IOException("unsupported URL " + url);
        }
        String rest = url.substring(https ? 8 : 7);
        int slash = rest.indexOf('/');
        String authority = slash < 0 ? rest : rest.substring(0, slash);
        String path = slash < 0 ? "/" : rest.substring(slash);
        final String host;
        int port;
        int colon = authority.lastIndexOf(':');
        if (colon > 0) {
            host = authority.substring(0, colon);
            port = Integer.parseInt(authority.substring(colon + 1));
        } else {
            host = authority;
            port = https ? 443 : 80;
        }

        Socket socket = new Socket();
        try {
            socket.connect(new InetSocketAddress(host, port), timeoutMs);
            socket.setSoTimeout(timeoutMs);
            InputStream in;
            OutputStream out;
            String tls = "none";
            if (https) {
                TlsClientProtocol protocol = new TlsClientProtocol(socket.getInputStream(), socket.getOutputStream());
                final BcTlsCrypto crypto = new BcTlsCrypto(random);
                final String[] negotiated = {"?"};
                DefaultTlsClient client = new DefaultTlsClient(crypto) {
                    @Override
                    public void notifyHandshakeComplete() throws IOException {
                        super.notifyHandshakeComplete();
                        negotiated[0] = context.getServerVersion() + " cipher 0x"
                                + Integer.toHexString(context.getSecurityParametersConnection().getCipherSuite());
                    }

                    @Override
                    protected ProtocolVersion[] getSupportedVersions() {
                        return ProtocolVersion.TLSv13.downTo(ProtocolVersion.TLSv12);
                    }

                    @Override
                    protected Vector getSNIServerNames() {
                        Vector names = new Vector();
                        names.addElement(new ServerName(NameType.host_name, Strings.toByteArray(host)));
                        return names;
                    }

                    @Override
                    public TlsAuthentication getAuthentication() {
                        return new TlsAuthentication() {
                            public void notifyServerCertificate(TlsServerCertificate serverCertificate) throws IOException {
                                Certificate chain = serverCertificate.getCertificate();
                                byte[][] der = new byte[chain.getLength()][];
                                for (int i = 0; i < der.length; i++) {
                                    der[i] = chain.getCertificateAt(i).getEncoded();
                                }
                                verifier.verify(der, host, now);
                            }

                            public TlsCredentials getClientCredentials(CertificateRequest request) {
                                return null;
                            }
                        };
                    }
                };
                long start = System.currentTimeMillis();
                protocol.connect(client);
                tls = negotiated[0] + ", handshake " + (System.currentTimeMillis() - start) + " ms";
                logger.log("TLS to " + host + ": " + tls);
                in = protocol.getInputStream();
                out = protocol.getOutputStream();
            } else {
                in = socket.getInputStream();
                out = socket.getOutputStream();
            }

            String request = "GET " + path + " HTTP/1.1\r\n"
                    + "Host: " + authority + "\r\n"
                    + "User-Agent: eink-weather/1 (Sony PRS-T1)\r\n"
                    + "Accept-Encoding: identity\r\n"
                    + "Connection: close\r\n\r\n";
            out.write(request.getBytes("US-ASCII"));
            out.flush();
            return readResponse(in, tls);
        } finally {
            try {
                socket.close();
            } catch (IOException ignored) {
                // nothing to do
            }
        }
    }

    private static Response readResponse(InputStream in, String tls) throws IOException {
        String statusLine = readLine(in);
        String[] parts = statusLine.split(" ");
        if (parts.length < 2 || !parts[0].startsWith("HTTP/")) {
            throw new IOException("bad status line: " + statusLine);
        }
        int status = Integer.parseInt(parts[1]);
        Hashtable<String, String> headers = new Hashtable<String, String>();
        String line;
        while ((line = readLine(in)).length() > 0) {
            int colon = line.indexOf(':');
            if (colon > 0) {
                headers.put(line.substring(0, colon).trim().toLowerCase(Locale.US), line.substring(colon + 1).trim());
            }
        }
        byte[] body;
        String te = headers.get("transfer-encoding");
        String cl = headers.get("content-length");
        if (te != null && te.toLowerCase(Locale.US).indexOf("chunked") >= 0) {
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            while (true) {
                String size = readLine(in);
                int semi = size.indexOf(';');
                int n = Integer.parseInt((semi >= 0 ? size.substring(0, semi) : size).trim(), 16);
                if (n == 0) {
                    break;
                }
                if (buf.size() + n > MAX_BODY) {
                    throw new IOException("response too large");
                }
                buf.write(readExactly(in, n));
                readLine(in);
            }
            body = buf.toByteArray();
        } else if (cl != null) {
            int n = Integer.parseInt(cl.trim());
            if (n > MAX_BODY) {
                throw new IOException("response too large");
            }
            body = readExactly(in, n);
        } else {
            body = ChainVerifier.readAll(in);
        }
        return new Response(status, headers, body, tls);
    }

    private static byte[] readExactly(InputStream in, int n) throws IOException {
        byte[] b = new byte[n];
        int off = 0;
        while (off < n) {
            int r = in.read(b, off, n - off);
            if (r < 0) {
                throw new IOException("connection closed after " + off + " of " + n + " bytes");
            }
            off += r;
        }
        return b;
    }

    private static String readLine(InputStream in) throws IOException {
        StringBuilder sb = new StringBuilder();
        int c;
        while ((c = in.read()) >= 0) {
            if (c == '\n') {
                break;
            }
            if (c != '\r') {
                sb.append((char) c);
            }
            if (sb.length() > 8192) {
                throw new IOException("header line too long");
            }
        }
        if (c < 0 && sb.length() == 0) {
            throw new IOException("connection closed");
        }
        return sb.toString();
    }
}
