package io.github.nku100.douyinsave;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;

final class BindingCache {
    private final Path path;
    private final String host;
    private final String module;

    BindingCache(File record, File hostApk, File moduleApk) throws IOException {
        path = record.toPath();
        host = identity(hostApk);
        module = identity(moduleApk);
    }

    private static String identity(File apk) throws IOException {
        // Android replaces installed APKs on update. stat avoids parsing the entire ZIP directory.
        var attrs = Files.readAttributes(apk.toPath(), "unix:dev,ino,size,ctime,lastModifiedTime");
        if (attrs.size() != 5) {
            throw new IOException("Incomplete APK file identity");
        }
        return apk.getAbsolutePath() + ":" + attrs.get("dev") + ":" + attrs.get("ino")
                + ":" + attrs.get("size") + ":" + attrs.get("ctime") + ":" + attrs.get("lastModifiedTime");
    }

    SaveActionMatcher.Target read() throws IOException {
        if (!Files.isRegularFile(path) || Files.size(path) > 8192) {
            return null;
        }
        var fields = Files.readAllLines(path, StandardCharsets.UTF_8);
        if (fields.size() != 5 || !host.equals(fields.get(0)) || !module.equals(fields.get(1))) {
            return null;
        }
        return new SaveActionMatcher.Target(fields.get(2), fields.get(3), fields.get(4));
    }

    void write(SaveActionMatcher.Target target) throws IOException {
        Files.createDirectories(path.getParent());
        Path temp = Files.createTempFile(path.getParent(), "douyinsave-", ".tmp");
        try {
            Files.write(temp, Arrays.asList(host, module, target.owner(), target.method(), target.aweme()),
                    StandardCharsets.UTF_8);
            Files.move(temp, path, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally {
            Files.deleteIfExists(temp);
        }
    }
}
