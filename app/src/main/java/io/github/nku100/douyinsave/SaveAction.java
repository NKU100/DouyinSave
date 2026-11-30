package io.github.nku100.douyinsave;

import android.content.Context;
import android.content.pm.PackageManager;

import java.lang.annotation.Annotation;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.net.URI;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;

final class SaveAction {
    enum Binding {
        V41_1_0(410101, "X.0y8K"),
        V41_3_0(410301, "X.198b");

        final int versionCode;
        final String actionClass;

        Binding(int versionCode, String actionClass) {
            this.versionCode = versionCode;
            this.actionClass = actionClass;
        }
    }

    private static final String[] PLAY_FIELDS = {
            "play_addr", "play_addr_h264", "play_addr_bytevc1"
    };

    final Method execute;
    private final int versionCode;
    private final Field awemeField;
    private final Field source;
    private final Method type;
    private final Method id;
    private final Method video;
    private final Method urlList;
    private final List<Field> addresses;
    private volatile Boolean supported;

    record Video(String id, List<String> urls) {}

    SaveAction(ClassLoader loader, Binding binding) throws ReflectiveOperationException {
        versionCode = binding.versionCode;
        String target = DouyinSaveModule.TARGET;
        Class<?> action = loader.loadClass(binding.actionClass);
        Class<?> sharePackage = loader.loadClass(target + ".sharer.ui.SharePackage");
        Class<?> aweme = loader.loadClass(target + ".feed.model.Aweme");
        execute = action.getDeclaredMethod("execute", Context.class, sharePackage);
        awemeField = action.getDeclaredField("b");
        source = action.getDeclaredField("g");
        if (awemeField.getType() != aweme || source.getType() != String.class
                || execute.getReturnType() != void.class) {
            throw new NoSuchMethodException("Unexpected native save action signature");
        }
        awemeField.setAccessible(true);
        source.setAccessible(true);
        type = aweme.getMethod("getAwemeType");
        id = aweme.getMethod("getAid");
        video = aweme.getMethod("getVideo");
        Class<?> urlModel = loader.loadClass(target + ".feed.model.VideoUrlModel");
        urlList = urlModel.getMethod("getUrlList");
        var fields = new ArrayList<Field>();
        for (String name : PLAY_FIELDS) {
            Field field = findSerializedField(video.getReturnType(), name);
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

    Video read(Context context, Object action) throws ReflectiveOperationException {
        if (context == null || !supports(context)) {
            return null;
        }
        Object entry = source.get(action);
        if (!"long_press_download".equals(entry) && !"click_download_icon".equals(entry)) {
            return null;
        }
        Object aweme = awemeField.get(action);
        if (aweme == null || !Integer.valueOf(0).equals(type.invoke(aweme))
                || !(id.invoke(aweme) instanceof String aid) || !aid.matches("[0-9]{1,24}")) {
            return null;
        }
        var urls = new LinkedHashSet<String>();
        Object model = video.invoke(aweme);
        if (model != null) {
            for (Field address : addresses) {
                Object value = address.get(model);
                if (value != null && urlList.invoke(value) instanceof Iterable<?> candidates) {
                    for (Object candidate : candidates) {
                        if (candidate instanceof String url && isHttps(url)) {
                            urls.add(url);
                        }
                    }
                }
            }
        }
        return new Video(aid, Collections.unmodifiableList(new ArrayList<>(urls)));
    }

    private boolean supports(Context context) {
        Boolean cached = supported;
        if (cached != null) {
            return cached;
        }
        try {
            supported = context.getPackageManager().getPackageInfo(DouyinSaveModule.TARGET, 0)
                    .getLongVersionCode() == versionCode;
        } catch (PackageManager.NameNotFoundException error) {
            supported = false;
        }
        return supported;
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
