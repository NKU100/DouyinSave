package io.github.nku100.douyinsave;

import android.content.Context;
import android.util.Log;

import java.io.File;
import java.io.IOException;
import java.lang.annotation.Annotation;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.net.URI;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;

final class SaveAction {
    private static final String[] PLAY_FIELDS = {
            "play_addr", "play_addr_h264", "play_addr_bytevc1"
    };

    final Method execute;
    private final Field awemeField;
    private final Field source;
    private final OrdinaryVideo ordinary;
    private final Method urlList;
    private final List<Field> addresses;

    record Video(String id, List<String> urls) {}

    static SaveAction resolve(File apk, File module, File record, ClassLoader loader, Runnable loadDexKit)
            throws ReflectiveOperationException {
        BindingCache cache = null;
        try {
            cache = new BindingCache(record, apk, module);
            var match = cache.read();
            if (match != null) {
                return new SaveAction(loader, match);
            }
        } catch (IOException | ReflectiveOperationException | RuntimeException | LinkageError error) {
            Log.w(DouyinSaveModule.TAG, "Rechecking unavailable save binding", error);
        }
        loadDexKit.run();
        var target = SaveActionMatcher.resolve(apk.getAbsolutePath());
        var action = new SaveAction(loader, target);
        if (cache != null) {
            try {
                cache.write(target);
            } catch (IOException | RuntimeException error) {
                Log.w(DouyinSaveModule.TAG, "Could not cache save binding", error);
            }
        }
        return action;
    }

    private SaveAction(ClassLoader loader, SaveActionMatcher.Target match) throws ReflectiveOperationException {
        String target = DouyinSaveModule.TARGET;
        Class<?> aweme = loader.loadClass(target + ".feed.model.Aweme");
        Class<?> owner = loader.loadClass(match.owner());
        execute = owner.getDeclaredMethod(match.method(), Context.class,
                loader.loadClass(SaveActionMatcher.SHARE_PACKAGE));
        awemeField = owner.getDeclaredField(match.aweme());
        source = owner.getDeclaredField(SaveActionMatcher.SOURCE_FIELD);
        if (awemeField.getType() != aweme || source.getType() != String.class
                || execute.getReturnType() != void.class || Modifier.isStatic(execute.getModifiers())
                || Modifier.isStatic(awemeField.getModifiers()) || Modifier.isStatic(source.getModifiers())) {
            throw new NoSuchMethodException("Unexpected native save action signature");
        }
        awemeField.setAccessible(true);
        source.setAccessible(true);
        ordinary = new OrdinaryVideo(aweme);
        Class<?> urlModel = loader.loadClass(target + ".feed.model.VideoUrlModel");
        urlList = urlModel.getMethod("getUrlList");
        var fields = new ArrayList<Field>();
        for (String name : PLAY_FIELDS) {
            Field field = findSerializedField(ordinary.videoType(), name);
            if (field != null && urlModel.isAssignableFrom(field.getType())) {
                field.setAccessible(true);
                fields.add(field);
            }
        }
        if (fields.isEmpty()) {
            throw new NoSuchFieldException("No video playback fields");
        }
        addresses = Collections.unmodifiableList(fields);
    }

    Video read(Object action) throws ReflectiveOperationException {
        Object entry = source.get(action);
        if (!"long_press_download".equals(entry) && !"click_download_icon".equals(entry)) {
            return null;
        }
        var item = ordinary.read(awemeField.get(action));
        if (item == null) {
            return null;
        }
        var urls = new LinkedHashSet<String>();
        for (Field address : addresses) {
            Object value = address.get(item.video());
            if (value != null && urlList.invoke(value) instanceof Iterable<?> candidates) {
                for (Object candidate : candidates) {
                    if (candidate instanceof String url && isHttps(url)) {
                        urls.add(url);
                    }
                }
            }
        }
        return new Video(item.id(), Collections.unmodifiableList(new ArrayList<>(urls)));
    }

    private static boolean isHttps(String url) {
        try {
            URI uri = URI.create(url);
            return "https".equalsIgnoreCase(uri.getScheme())
                    && uri.getHost() != null && uri.getUserInfo() == null;
        } catch (IllegalArgumentException error) {
            return false;
        }
    }

    private static Field findSerializedField(Class<?> model, String name)
            throws ReflectiveOperationException {
        for (Class<?> current = model; current != null; current = current.getSuperclass()) {
            for (Field field : current.getDeclaredFields()) {
                for (Annotation annotation : field.getDeclaredAnnotations()) {
                    Class<?> type = annotation.annotationType();
                    if ("com.google.gson.annotations.SerializedName".equals(type.getName())
                            && name.equals(type.getMethod("value").invoke(annotation))) {
                        return field;
                    }
                }
            }
        }
        return null;
    }
}
