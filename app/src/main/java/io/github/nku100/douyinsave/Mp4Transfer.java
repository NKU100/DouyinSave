package io.github.nku100.douyinsave;

import java.io.DataInputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;

final class Mp4Transfer {
    private Mp4Transfer() {}

    static long copy(InputStream input, OutputStream output, long expected) throws IOException {
        var stream = new DataInputStream(input);
        byte[] header = new byte[16];
        var sizes = ByteBuffer.wrap(header);
        byte[] buffer = new byte[64 * 1024];
        boolean movie = false;
        boolean media = false;
        long written = 0;
        int first;
        while ((first = stream.read()) != -1) {
            header[0] = (byte) first;
            stream.readFully(header, 1, 7);
            String type = new String(header, 4, 4, StandardCharsets.US_ASCII);
            long size = Integer.toUnsignedLong(sizes.getInt(0));
            // ISO BMFF size 1 introduces a 64-bit size. Size 0 extends to EOF.
            boolean toEnd = size == 0;
            int prefix = 8;
            if (size == 1) {
                stream.readFully(header, 8, 8);
                size = sizes.getLong(8);
                prefix = 16;
            }
            if (written == 0 && (!"ftyp".equals(type) || size < prefix + 8)) {
                throw new IOException("Response is not MP4");
            }
            if (!toEnd && (size < prefix || size > Long.MAX_VALUE - written
                    || (expected >= 0 && size > expected - written))) {
                throw new IOException("Invalid MP4 box size");
            }
            output.write(header, 0, prefix);
            long payload = 0;
            while (toEnd || payload < size - prefix) {
                int limit = toEnd ? buffer.length : (int) Math.min(buffer.length, size - prefix - payload);
                int count = stream.read(buffer, 0, limit);
                if (count == -1) {
                    if (toEnd) {
                        break;
                    }
                    throw new EOFException("Truncated MP4 box");
                }
                output.write(buffer, 0, count);
                payload += count;
            }
            written += prefix + payload;
            movie |= "moov".equals(type) && payload >= 8;
            media |= "mdat".equals(type) && payload > 0;
            if (toEnd) {
                break;
            }
        }
        if (!movie || !media || (expected >= 0 && written != expected)) {
            throw new IOException("Incomplete video response");
        }
        return written;
    }
}
