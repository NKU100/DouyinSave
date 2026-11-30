package io.github.nku100.douyinsave;

import android.content.Context;
import android.util.Log;

import java.io.File;
import java.util.Objects;

import io.github.libxposed.api.XposedModule;

public final class DouyinSaveModule extends XposedModule {
    static final String TARGET = "com.ss.android.ugc.aweme";
    static final String TAG = "DouyinSave";

    private boolean attempted;
    private String processName;

    @Override
    public void onModuleLoaded(ModuleLoadedParam param) {
        processName = param.getProcessName();
    }

    @Override
    public synchronized void onPackageReady(PackageReadyParam param) {
        if (attempted || !TARGET.equals(processName) || !TARGET.equals(param.getPackageName())
                || !param.isFirstPackage()) {
            return;
        }
        attempted = true;

        try {
            var module = Objects.requireNonNull(getModuleApplicationInfo());
            System.load(new File(module.nativeLibraryDir, "libdexkit.so").getAbsolutePath());
            ClassLoader loader = param.getClassLoader();
            var match = SaveActionMatcher.resolve(param.getApplicationInfo().sourceDir, loader);
            var binding = new SaveAction(loader, match);
            var writer = new VideoSaver();
            hook(binding.execute).setExceptionMode(ExceptionMode.PROTECTIVE).intercept(chain -> {
                try {
                    Context context = (Context) chain.getArg(0);
                    var video = binding.read(context, chain.getThisObject());
                    if (video != null) {
                        writer.save(context.getApplicationContext(), video);
                        return null;
                    }
                } catch (ReflectiveOperationException | RuntimeException error) {
                    Log.w(TAG, "Could not read native video save action", error);
                }
                return chain.proceed();
            });
            Log.i(TAG, "Matched native save action " + binding.execute.getDeclaringClass().getName());
        } catch (ReflectiveOperationException | RuntimeException | LinkageError error) {
            Log.w(TAG, "Native save binding unavailable", error);
        }
    }
}
