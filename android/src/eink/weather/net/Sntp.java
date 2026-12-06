package eink.weather.net;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;

/** A minimal SNTP (RFC 4330) client: the device clock resets when the battery runs flat, certificates need the date. */
public final class Sntp {

    private static final long SECONDS_1900_TO_1970 = 2208988800L;

    private Sntp() {
    }

    /** Current time in ms since 1970 from {@code server}, corrected for half the round trip. */
    public static long query(String server, int timeoutMs) throws IOException {
        DatagramSocket socket = new DatagramSocket();
        try {
            socket.setSoTimeout(timeoutMs);
            byte[] buf = new byte[48];
            buf[0] = 0x1b; // LI 0, version 3, mode 3 (client)
            InetAddress address = InetAddress.getByName(server);
            long sent = System.currentTimeMillis();
            socket.send(new DatagramPacket(buf, buf.length, address, 123));
            DatagramPacket reply = new DatagramPacket(buf, buf.length);
            socket.receive(reply);
            long received = System.currentTimeMillis();
            if (reply.getLength() < 48 || (buf[0] & 0x7) != 4 || buf[1] == 0) {
                throw new IOException("bad SNTP reply");
            }
            long transmit = timestamp(buf, 40);
            return transmit + (received - sent) / 2;
        } finally {
            socket.close();
        }
    }

    private static long timestamp(byte[] b, int off) {
        long seconds = 0;
        long fraction = 0;
        for (int i = 0; i < 4; i++) {
            seconds = (seconds << 8) | (b[off + i] & 0xff);
            fraction = (fraction << 8) | (b[off + 4 + i] & 0xff);
        }
        return (seconds - SECONDS_1900_TO_1970) * 1000L + fraction * 1000L / 0x100000000L;
    }
}
