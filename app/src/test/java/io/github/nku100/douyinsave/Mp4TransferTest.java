package io.github.nku100.douyinsave;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

import org.junit.Test;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertThrows;

public class Mp4TransferTest {
    private static final byte[] FTYP = box("ftyp", "isom\0\0\0\0isommp42".getBytes(StandardCharsets.US_ASCII));
    private static final byte[] MOOV = box("moov", box("trak", new byte[16]));
    private static final byte[] MDAT = box("mdat", new byte[128 * 1024 + 7]);

    private static byte[] box(String type, byte[] payload) {
        return ByteBuffer.allocate(8 + payload.length).putInt(8 + payload.length)
                .put(type.getBytes(StandardCharsets.US_ASCII)).put(payload).array();
    }

    private static byte[] join(byte[]... boxes) {
        var bytes = new ByteArrayOutputStream();
        for (byte[] box : boxes) {
            bytes.write(box, 0, box.length);
        }
        return bytes.toByteArray();
    }

    private static void checkCopy(byte[] data, long expected) throws IOException {
        var output = new ByteArrayOutputStream();
        assertEquals(data.length, Mp4Transfer.copy(new ByteArrayInputStream(data), output, expected));
        assertArrayEquals(data, output.toByteArray());
    }

    private static void reject(byte[] data, long expected) {
        assertThrows(IOException.class, () -> Mp4Transfer.copy(
                new ByteArrayInputStream(data), new ByteArrayOutputStream(), expected));
    }

    @Test
    public void copiesBothIndexOrdersAndUnknownBoxesWithoutChangingBytes() throws IOException {
        byte[] data = join(FTYP, box("free", new byte[0]), MDAT, MOOV);
        checkCopy(data, data.length);
        checkCopy(join(FTYP, MOOV, MDAT), -1);
    }

    @Test
    public void copiesExtendedSizesAndFinalBoxToEndOfFile() throws IOException {
        byte[] extended = ByteBuffer.allocate(19).putInt(1).putInt(0x6d646174).putLong(19)
                .put(new byte[]{1, 2, 3}).array();
        byte[] last = box("mdat", new byte[]{4, 5});
        ByteBuffer.wrap(last).putInt(0);
        checkCopy(join(FTYP, MOOV, extended, last), -1);
    }

    @Test
    public void rejectsErrorPageBeforeWriting() {
        var output = new ByteArrayOutputStream();
        var input = new ByteArrayInputStream("<html>Not a video</html>".getBytes(StandardCharsets.UTF_8));
        assertThrows(IOException.class, () -> Mp4Transfer.copy(input, output, -1));
        assertEquals(0, output.size());
    }

    @Test
    public void rejectsInconsistentResponseLength() {
        byte[] data = join(FTYP, MDAT, MOOV);
        reject(data, data.length + 1);
        reject(data, data.length - 1);
    }

    @Test
    public void rejectsMissingIndexEvenOnCleanEof() {
        reject(FTYP, -1);
        reject(join(FTYP, MDAT), -1);
    }

    @Test
    public void rejectsMissingOrEmptyMedia() {
        reject(join(FTYP, MOOV), -1);
        reject(join(FTYP, MOOV, box("mdat", new byte[0])), -1);
    }

    @Test
    public void rejectsTruncatedPayloadEvenWithIntactFrontIndex() {
        byte[] cut = join(FTYP, MOOV, Arrays.copyOf(MDAT, 197));
        reject(cut, -1);
        reject(cut, cut.length);
    }

    @Test
    public void rejectsInvalidAndPartialBoxHeaders() {
        byte[] data = join(FTYP, MDAT, MOOV);
        reject(join(data, new byte[]{0, 0, 0, 8}), -1);
        reject(join(data, new byte[]{0, 0, 0, 7, 'f', 'r', 'e', 'e'}), -1);
        reject(join(data, new byte[]{0, 0, 0, 1, 'm', 'd', 'a', 't'}), -1);
        reject(join(data, ByteBuffer.allocate(16).putInt(1).putInt(0x6d646174).putLong(-1).array()), -1);
    }
}
