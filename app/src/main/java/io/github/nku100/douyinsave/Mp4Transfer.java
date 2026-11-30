package io.github.nku100.douyinsave;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

final class Mp4Transfer {
    private Mp4Transfer() {}

    static long copy(InputStream input, OutputStream output, long expected) throws IOException {
        byte[] header = new byte[12];
        new DataInputStream(input).readFully(header);
        if (header[4] != 'f' || header[5] != 't' || header[6] != 'y' || header[7] != 'p') {
            throw new IOException("Response is not MP4");
        }

        output.write(header);
        long written = header.length;
        byte[] buffer = new byte[64 * 1024];
        int count;
        while ((count = input.read(buffer)) != -1) {
            output.write(buffer, 0, count);
            written += count;
        }
        if (written == header.length || (expected >= 0 && written != expected)) {
            throw new IOException("Incomplete video response");
        }
        return written;
    }
}
