package io.github.nku100.douyinsave;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.net.Uri;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.util.Log;
import android.widget.Toast;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;

final class VideoSaver {
    private static final String TAG = DouyinSaveModule.TAG;
    private final Set<String> active = ConcurrentHashMap.newKeySet();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final java.util.concurrent.ExecutorService worker = Executors.newSingleThreadExecutor();

    interface ConnectionFactory {
        HttpURLConnection open(String url) throws IOException;
    }

    void save(Context context, SaveAction.Video video) {
        if (video.urls().isEmpty()) {
            toast(context, "此视频没有可保存的播放地址");
            return;
        }
        if (!active.add(video.id())) {
            toast(context, "此视频正在保存");
            return;
        }

        worker.execute(() -> {
            try {
                boolean saved = download(context.getContentResolver(), video,
                        url -> (HttpURLConnection) new URL(url).openConnection());
                toast(context, saved ? "视频已保存至相册" : "视频保存失败，请重试");
            } finally {
                active.remove(video.id());
            }
        });
        toast(context, "正在保存视频");
    }

    static boolean download(ContentResolver resolver, SaveAction.Video video, ConnectionFactory connections) {
        String name = "Douyin_" + video.id() + "_" + System.currentTimeMillis() + ".mp4";
        for (String url : video.urls()) {
            try {
                long bytes = write(resolver, connections.open(url), name);
                Log.i(TAG, "Saved video " + video.id() + " (" + bytes + " bytes) " + name);
                return true;
            } catch (IOException | RuntimeException error) {
                // Playback URLs carry signed query parameters. Some network errors include the URL.
                Log.w(TAG, "Save attempt failed: " + error.getClass().getSimpleName());
            }
        }
        return false;
    }

    private static long write(ContentResolver resolver, HttpURLConnection connection, String name) throws IOException {
        Uri destination = null;
        boolean published = false;
        try {
            connection.setConnectTimeout(10_000);
            connection.setReadTimeout(20_000);
            connection.setRequestProperty("Referer", "https://www.douyin.com/");
            connection.setRequestProperty("Accept-Encoding", "identity");
            String agent = System.getProperty("http.agent");
            if (agent != null) {
                connection.setRequestProperty("User-Agent", agent);
            }
            if (connection.getResponseCode() != HttpURLConnection.HTTP_OK) {
                throw new IOException("Expected a complete video response");
            }

            ContentValues values = new ContentValues();
            values.put(MediaStore.Video.Media.DISPLAY_NAME, name);
            values.put(MediaStore.Video.Media.MIME_TYPE, "video/mp4");
            values.put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/Douyin");
            values.put(MediaStore.Video.Media.IS_PENDING, 1);
            destination = resolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values);
            if (destination == null) {
                throw new IOException("Could not create video in MediaStore");
            }

            long bytes;
            try (var input = connection.getInputStream();
                 var output = resolver.openOutputStream(destination)) {
                if (output == null) {
                    throw new IOException("Could not open MediaStore output");
                }
                bytes = Mp4Transfer.copy(input, output, connection.getContentLengthLong());
            }

            verifyVideo(resolver, destination, bytes);
            values.clear();
            values.put(MediaStore.Video.Media.IS_PENDING, 0);
            if (resolver.update(destination, values, null, null) != 1) {
                throw new IOException("Could not publish video in MediaStore");
            }
            published = true;
            return bytes;
        } finally {
            connection.disconnect();
            if (!published && destination != null) {
                try {
                    resolver.delete(destination, null, null);
                } catch (RuntimeException error) {
                    Log.w(TAG, "Could not remove pending MediaStore item", error);
                }
            }
        }
    }

    private static void verifyVideo(ContentResolver resolver, Uri uri, long bytes) throws IOException {
        try (var file = resolver.openFileDescriptor(uri, "r")) {
            if (file == null) {
                throw new IOException("Could not reopen MediaStore file");
            }
            long size = file.getStatSize();
            if (size >= 0 && size != bytes) {
                throw new IOException("Incomplete MediaStore file");
            }
            var extractor = new MediaExtractor();
            try {
                extractor.setDataSource(file.getFileDescriptor());
                for (int index = 0; index < extractor.getTrackCount(); index++) {
                    String mime = extractor.getTrackFormat(index).getString(MediaFormat.KEY_MIME);
                    if (mime != null && mime.startsWith("video/")) {
                        extractor.selectTrack(index);
                        if (extractor.getSampleSize() > 0) {
                            return;
                        }
                        extractor.unselectTrack(index);
                    }
                }
                throw new IOException("MP4 has no video samples");
            } finally {
                extractor.release();
            }
        }
    }

    private void toast(Context context, String message) {
        main.post(() -> Toast.makeText(context, message, Toast.LENGTH_SHORT).show());
    }
}
