package io.github.nku100.douyinsave;

import android.content.Context;
import android.util.Log;

import io.github.libxposed.api.XposedModule;

public final class DouyinSaveModule extends XposedModule {
    static final String TARGET = "com.ss.android.ugc.aweme";
    static final String TAG = "DouyinSave";

    private boolean hooked;
    private String processName;

    @Override
    public void onModuleLoaded(ModuleLoadedParam param) {
        processName = param.getProcessName();
    }

    @Override
    public synchronized void onPackageReady(PackageReadyParam param) {
        if (hooked || !TARGET.equals(processName) || !TARGET.equals(param.getPackageName())
                || !param.isFirstPackage()) {
            return;
        }

        var writer = new VideoSaver();
        for (SaveAction.Binding profile : SaveAction.Binding.values()) {
            hooked |= installBinding(param.getClassLoader(), profile, writer);
        }
        if (!hooked) {
            Log.i(TAG, "No supported native save action found");
        }
    }

    private boolean installBinding(ClassLoader loader, SaveAction.Binding profile, VideoSaver writer) {
        try {
            var binding = new SaveAction(loader, profile);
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
            Log.i(TAG, "Native save hook installed for " + profile.versionCode);
            return true;
        } catch (ClassNotFoundException ignored) {
            return false;
        } catch (ReflectiveOperationException | RuntimeException | LinkageError error) {
            Log.w(TAG, "Native save binding unavailable for " + profile.versionCode, error);
            return false;
        }
    }
}
