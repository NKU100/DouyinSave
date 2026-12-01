package io.github.nku100.douyinsave;

import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import android.util.Log;

import java.io.File;

import dalvik.system.DexClassLoader;

/** Runs the production binding as a static regression on an APK file without installing or starting Douyin. */
public final class CompatibilityProbe extends Instrumentation {
    @Override
    public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        start();
    }

    @Override
    public void onStart() {
        Bundle result = new Bundle();
        try {
            var context = getTargetContext();
            var apk = new File(context.getFilesDir(), "candidate.apk");
            System.loadLibrary("dexkit");
            var loader = new DexClassLoader(apk.getAbsolutePath(),
                    context.getCodeCacheDir().getAbsolutePath(), null, context.getClassLoader());
            SaveAction.resolve(apk.getAbsolutePath(), loader);
            LongPressSaveVisibility.resolve(loader);
            result.putString("stream", "DOUYINSAVE_BINDING_MATCHED\n");
            finish(Activity.RESULT_OK, result);
        } catch (ReflectiveOperationException | RuntimeException | LinkageError error) {
            Log.e("DouyinSaveProbe", "Could not resolve the candidate binding", error);
            result.putString("stream", "DOUYINSAVE_BINDING_FAILED\n" + Log.getStackTraceString(error));
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}
