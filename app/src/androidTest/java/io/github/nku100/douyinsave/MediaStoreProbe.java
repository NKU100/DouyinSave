package io.github.nku100.douyinsave;

import android.content.ContentUris;
import android.content.Context;
import android.provider.MediaStore;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.concurrent.ThreadLocalRandom;

final class MediaStoreProbe {
    private MediaStoreProbe() {}

    static void run(Context test, Context target) throws IOException {
        byte[] video = read(test.getAssets().open("black.mp4"));
        byte[] audio = read(test.getAssets().open("silence.m4a"));
        // The front index survives the cut, so checking only the track count would miss it.
        byte[] truncated = Arrays.copyOf(video, video.length - 1);
        check(target, truncated, video, true);
        check(target, audio, video, true);
        check(target, truncated, audio, false);
    }

    private static void check(Context context, byte[] first, byte[] second, boolean expectSaved)
            throws IOException {
        String id = Long.toString(ThreadLocalRandom.current().nextLong(1_000_000_000_000_000_000L, Long.MAX_VALUE));
        var urls = Arrays.asList("https://fixture.invalid/first", "https://fixture.invalid/second");
        var requests = new ArrayList<String>();
        var resolver = context.getContentResolver();
        // Use the API 29 URI option for both the query and cleanup of still-pending inserts.
        @SuppressWarnings("deprecation")
        var files = MediaStore.setIncludePending(MediaStore.Files.getContentUri("external"));
        String selection = "owner_package_name=? AND _display_name LIKE ?";
        String[] args = {context.getPackageName(), "%Douyin_" + id + "_%"};
        try {
            boolean saved = VideoSaver.download(resolver, new SaveAction.Video(id, urls), url -> {
                requests.add(url);
                return new Response(url, url.equals(urls.get(0)) ? first : second);
            });
            if (saved != expectSaved || !requests.equals(urls)) {
                throw new IOException("Unexpected save result or fallback order: " + requests);
            }
            String[] columns = {"_id", "is_pending", "relative_path"};
            try (var rows = resolver.query(files, columns, selection, args, null)) {
                if (rows == null || rows.getCount() != (expectSaved ? 1 : 0)) {
                    throw new IOException("Expected " + (expectSaved ? 1 : 0) + " MediaStore items, got "
                            + (rows == null ? "no cursor" : rows.getCount()));
                }
                if (expectSaved) {
                    rows.moveToFirst();
                    var item = ContentUris.withAppendedId(files, rows.getLong(0));
                    if (rows.getInt(1) != 0) {
                        throw new IOException("Fallback video is still pending after publication");
                    }
                    if (!"Movies/Douyin/".equals(rows.getString(2))) {
                        throw new IOException("Unexpected fallback video directory: " + rows.getString(2));
                    }
                    byte[] actual = read(resolver.openInputStream(item));
                    if (!Arrays.equals(second, actual)) {
                        throw new IOException("Fallback video content mismatch, expected " + second.length
                                + " bytes, read " + actual.length + ", matches first response="
                                + Arrays.equals(first, actual));
                    }
                }
            }
        } finally {
            resolver.delete(files, selection, args);
        }
    }

    private static byte[] read(InputStream stream) throws IOException {
        if (stream == null) {
            throw new IOException("Missing test media");
        }
        try (stream) {
            var result = new ByteArrayOutputStream();
            byte[] buffer = new byte[1024];
            int count;
            while ((count = stream.read(buffer)) != -1) {
                result.write(buffer, 0, count);
            }
            return result.toByteArray();
        }
    }

    private static final class Response extends HttpURLConnection {
        private final byte[] data;

        Response(String url, byte[] data) throws IOException {
            super(new URL(url));
            this.data = data;
        }

        @Override public int getResponseCode() { return HTTP_OK; }
        @Override public long getContentLengthLong() { return -1; }
        @Override public InputStream getInputStream() { return new ByteArrayInputStream(data); }
        @Override public boolean usingProxy() { return false; }
        @Override public void connect() {}
        @Override public void disconnect() {}
    }
}
