package io.github.nku100.douyinsave;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.FileTime;

import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

public class BindingCacheTest {
    @Rule public final TemporaryFolder temp = new TemporaryFolder();
    private final SaveActionMatcher.Target target = new SaveActionMatcher.Target("example.Action", "save", "item");
    private File host;
    private File module;
    private File record;

    @Before
    public void setUp() throws IOException {
        host = temp.newFile("host.apk");
        module = temp.newFile("module.apk");
        record = new File(temp.getRoot(), "cache/binding");
        Files.setLastModifiedTime(host.toPath(), FileTime.fromMillis(1700000000000L));
    }

    private BindingCache open() throws IOException {
        return new BindingCache(record, host, module);
    }

    @Test
    public void restoresOnlyTheCurrentInstallation() throws IOException {
        assertNull(open().read());
        open().write(target);
        assertEquals(target, open().read());
        var update = temp.newFile("new-base.apk");
        assertNull(new BindingCache(record, update, module).read());
    }

    @Test
    public void rejectsModifiedHostAtTheSamePath() throws IOException {
        open().write(target);
        Files.setLastModifiedTime(host.toPath(), FileTime.fromMillis(1700000005000L));
        assertNull(open().read());
    }

    @Test
    public void rejectsReplacedFileAtTheSamePathWithMatchingSizeAndTime() throws IOException {
        open().write(target);
        File replacement = temp.newFile("replacement.apk");
        Files.copy(host.toPath(), replacement.toPath(), StandardCopyOption.REPLACE_EXISTING,
                StandardCopyOption.COPY_ATTRIBUTES);
        assertEquals(host.length(), replacement.length());
        assertEquals(host.lastModified(), replacement.lastModified());
        Files.move(replacement.toPath(), host.toPath(), StandardCopyOption.REPLACE_EXISTING);
        assertNull(open().read());
    }

    @Test
    public void rejectsModuleUpdate() throws IOException {
        open().write(target);
        Files.write(module.toPath(), new byte[]{1});
        assertNull(open().read());
    }

    @Test
    public void canReplaceDamagedRecords() throws IOException {
        open().write(target);
        Files.write(record.toPath(), new byte[]{1, 2, 3});
        assertNull(open().read());
        open().write(target);
        assertEquals(target, open().read());
    }
}
