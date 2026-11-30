package io.github.nku100.douyinsave;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

import org.junit.Test;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertThrows;

public class Mp4TransferTest {
    private static final byte[] MP4 = "\0\0\0\u0018ftypisom\0\0\0\0isommp42rest"
            .getBytes(StandardCharsets.ISO_8859_1);

    @Test
    public void copiesMp4WithoutChangingAnyBytes() throws IOException {
        var output = new ByteArrayOutputStream();
        assertEquals(MP4.length, Mp4Transfer.copy(new ByteArrayInputStream(MP4), output, MP4.length));
        assertArrayEquals(MP4, output.toByteArray());
    }

    @Test
    public void rejectsErrorPageBeforeWriting() {
        var output = new ByteArrayOutputStream();
        var input = new ByteArrayInputStream("<html>Not a video</html>".getBytes(StandardCharsets.UTF_8));
        assertThrows(IOException.class, () -> Mp4Transfer.copy(input, output, -1));
        assertEquals(0, output.size());
    }

    @Test
    public void rejectsTruncatedResponse() {
        assertThrows(IOException.class, () -> Mp4Transfer.copy(
                new ByteArrayInputStream(MP4), new ByteArrayOutputStream(), MP4.length + 1));
    }
}
