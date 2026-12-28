package io.github.nku100.douyinsave;

import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import android.util.Log;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;

import dalvik.system.DexClassLoader;

/** Checks the module on an emulator without installing or starting Douyin. */
public final class CompatibilityProbe extends Instrumentation {
    private boolean checkMedia;

    @Override
    public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        checkMedia = arguments != null && "true".equals(arguments.getString("media"));
        start();
    }

    @Override
    public void onStart() {
        Bundle result = new Bundle();
        try {
            var context = getTargetContext();
            if (checkMedia) {
                MediaStoreProbe.run(getContext(), context);
                result.putString("stream", "DOUYINSAVE_MEDIA_PASSED\n");
                finish(Activity.RESULT_OK, result);
                return;
            }
            var apk = new File(context.getFilesDir(), "candidate.apk");
            var module = new File(context.getApplicationInfo().sourceDir);
            var record = new File(context.getCacheDir(), "binding-probe");
            Files.deleteIfExists(record.toPath());
            var loader = new DexClassLoader(apk.getAbsolutePath(),
                    context.getCodeCacheDir().getAbsolutePath(), null, context.getClassLoader());
            var scanned = SaveAction.resolve(apk, module, record, loader, () -> System.loadLibrary("dexkit"));
            var restored = SaveAction.resolve(apk, module, record, loader, () -> {
                throw new IllegalStateException("The validated binding was not reused");
            });
            if (!scanned.execute.equals(restored.execute)) {
                throw new IllegalStateException("Cached save action differs from scan");
            }
            LongPressSaveVisibility.resolve(loader);
            result.putString("stream", "DOUYINSAVE_BINDING_MATCHED\n");
            finish(Activity.RESULT_OK, result);
        } catch (IOException | ReflectiveOperationException | RuntimeException | LinkageError error) {
            Log.e("DouyinSaveProbe", "Module regression failed", error);
            result.putString("stream", (checkMedia ? "DOUYINSAVE_MEDIA_FAILED" : "DOUYINSAVE_BINDING_FAILED")
                    + "\n" + Log.getStackTraceString(error));
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}
