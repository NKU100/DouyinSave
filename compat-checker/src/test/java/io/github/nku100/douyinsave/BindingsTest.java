package io.github.nku100.douyinsave;

import static org.junit.Assert.*;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.zip.ZipOutputStream;

import org.junit.Test;

public class BindingsTest {
    @Test public void checkerCanRunWithoutBootClasspathOrModule() {
        for (var type : List.of("android.content.Context", "io.github.nku100.douyinsave.DouyinSaveModule",
                "io.github.nku100.douyinsave.BindingCache")) {
            assertThrows(ClassNotFoundException.class, () -> Class.forName(type));
        }
    }

    @Test public void duplicateOrAbsentVisibilityMethodsFailClosed() throws Exception {
        assertThrows(NoSuchMethodException.class, () -> StaticChecks.one(List.of(), x -> true, "method"));
        assertThrows(NoSuchMethodException.class, () -> StaticChecks.one(List.of(1, 2), x -> true, "method"));
        assertEquals(Integer.valueOf(2), StaticChecks.one(List.of(1, 2), x -> x == 2, "method"));
    }

    @Test public void damagedApkIsNotAConfirmedMismatch() throws Exception {
        Path file = Files.createTempFile("invalid", ".apk");
        try {
            try (var zip = new ZipOutputStream(Files.newOutputStream(file))) {
                zip.finish();
            }
            assertThrows(java.io.IOException.class, () -> new StaticChecks(file));
        } finally {
            Files.delete(file);
        }
    }
}
