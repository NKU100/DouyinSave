package io.github.nku100.douyinsave;

import android.app.Activity;
import android.content.pm.ActivityInfo;
import android.util.Log;

import java.util.Arrays;

import io.github.libxposed.api.XposedInterface.ExceptionMode;

final class SmokeDrawing {
    private SmokeDrawing() {}

    static void install(DouyinSaveModule module) {
        try {
            for (var attach : Activity.class.getDeclaredMethods()) {
                if (!attach.getName().equals("attach")) {
                    continue;
                }
                int index = Arrays.asList(attach.getParameterTypes()).indexOf(ActivityInfo.class);
                if (index < 0) {
                    continue;
                }
                module.hook(attach).setExceptionMode(ExceptionMode.PROTECTIVE).intercept(chain -> {
                    if (!(chain.getArg(index) instanceof ActivityInfo info)
                            || !DouyinSaveModule.TARGET.equals(info.packageName)) {
                        return chain.proceed();
                    }
                    int flags = info.flags;
                    try {
                        info.flags &= ~ActivityInfo.FLAG_HARDWARE_ACCELERATED;
                        Log.i(DouyinSaveModule.TAG, "Test software window " + info.name);
                        return chain.proceed();
                    } finally {
                        info.flags = flags;
                    }
                });
            }
        } catch (RuntimeException | LinkageError error) {
            Log.w(DouyinSaveModule.TAG, "Could not install software drawing for hosted smoke", error);
        }
    }
}
