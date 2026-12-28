package io.github.nku100.douyinsave;

import android.app.Application;
import android.app.Instrumentation;
import android.content.Context;
import android.util.Log;
import android.view.View;

import java.io.File;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicBoolean;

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
        SmokeDrawing.install(this);

        try {
            var module = Objects.requireNonNull(getModuleApplicationInfo());
            var host = param.getApplicationInfo();
            ClassLoader loader = param.getClassLoader();
            var binding = SaveAction.resolve(new File(host.sourceDir), new File(module.sourceDir),
                    new File(host.dataDir, "cache/douyinsave-binding"), loader,
                    () -> System.load(new File(module.nativeLibraryDir, "libdexkit.so").getAbsolutePath()));
            var writer = new VideoSaver();
            hook(binding.execute).setExceptionMode(ExceptionMode.PROTECTIVE).intercept(chain -> {
                try {
                    if (chain.getArg(0) instanceof Context context) {
                        var video = binding.read(chain.getThisObject());
                        if (video != null) {
                            writer.save(context.getApplicationContext(), video);
                            return null;
                        }
                    }
                } catch (ReflectiveOperationException | RuntimeException error) {
                    Log.w(TAG, "Could not read native video save action", error);
                }
                return chain.proceed();
            });
            Log.i(TAG, "Matched native save action " + binding.execute.getDeclaringClass().getName());
            installLongPressVisibility(loader);
        } catch (ReflectiveOperationException | RuntimeException | LinkageError error) {
            Log.w(TAG, "Native save binding unavailable", error);
        }
    }

    private void installLongPressVisibility(ClassLoader loader) {
        try {
            var binding = LongPressSaveVisibility.resolve(loader);
            var startup = Instrumentation.class.getMethod("callApplicationOnCreate", Application.class);
            var installed = new AtomicBoolean();
            hook(startup).setExceptionMode(ExceptionMode.PROTECTIVE).intercept(chain -> {
                if (chain.getArg(0) instanceof Application app && TARGET.equals(app.getPackageName())
                        && installed.compareAndSet(false, true)) {
                    try {
                        hook(binding.visibility).setExceptionMode(ExceptionMode.PROTECTIVE).intercept(call -> {
                            Object original = call.proceed();
                            try {
                                if (binding.canRestore(call.getArg(0), original)) {
                                    Log.i(TAG, "Restored native long-press save entry");
                                    return View.VISIBLE;
                                }
                            } catch (ReflectiveOperationException | RuntimeException error) {
                                Log.w(TAG, "Could not inspect the native long-press video", error);
                            }
                            return original;
                        });
                        Log.i(TAG, "Matched native long-press visibility LPPSaveVideoModule");
                    } catch (RuntimeException | LinkageError error) {
                        Log.w(TAG, "Could not install the native long-press visibility hook", error);
                    }
                }
                return chain.proceed();
            });
        } catch (ReflectiveOperationException | RuntimeException | LinkageError error) {
            Log.w(TAG, "Could not match native long-press visibility", error);
        }
    }
}
