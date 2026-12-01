package io.github.nku100.douyinsave;

import android.view.View;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.Arrays;
import java.util.WeakHashMap;
import java.util.stream.Collectors;

final class LongPressSaveVisibility {
    private static final String PANEL = DouyinSaveModule.TARGET + ".feed.long_press_panel.";
    private static final String MODULES = PANEL + "modules.business.homepage.";
    private static final String SAVE_MODULE = MODULES + "LPPSaveVideoModule";

    final Method visibility;
    private final WeakHashMap<Object, Boolean> restored = new WeakHashMap<>();
    private final Field aweme;
    private final Method type;
    private final Method video;
    private final Field ad;
    private final Method paid;
    private final Method limited;

    private LongPressSaveVisibility(Method visibility, Field aweme) throws ReflectiveOperationException {
        this.visibility = visibility;
        this.aweme = aweme;
        aweme.setAccessible(true);
        Class<?> model = aweme.getType();
        type = model.getMethod("getAwemeType");
        video = model.getMethod("getVideo");
        ad = model.getField("isAd");
        paid = model.getMethod("isPaidSeries");
        limited = model.getMethod("isLimitedFreeSeries");
    }

    static LongPressSaveVisibility resolve(ClassLoader loader)
            throws ReflectiveOperationException {
        Class<?> module = Class.forName(SAVE_MODULE, false, loader);
        Class<?> params = Class.forName(PANEL + "model.LongPressPanelParams", false, loader);
        var candidates = Arrays.stream(module.getDeclaredMethods())
                .filter(method -> !Modifier.isStatic(method.getModifiers()))
                .filter(method -> method.getReturnType() == int.class)
                .filter(method -> Arrays.equals(method.getParameterTypes(), new Class<?>[] {params}))
                .collect(Collectors.toList());
        if (candidates.size() != 1) {
            throw new NoSuchMethodException("Ambiguous native long-press visibility");
        }
        var owners = Arrays.stream(params.getDeclaredFields())
                .filter(field -> !Modifier.isStatic(field.getModifiers()))
                .filter(field -> field.getType().getName().equals(DouyinSaveModule.TARGET + ".feed.model.Aweme"))
                .collect(Collectors.toList());
        if (owners.size() != 1) {
            throw new NoSuchFieldException("Ambiguous long-press video");
        }
        return new LongPressSaveVisibility(candidates.get(0), owners.get(0));
    }

    synchronized boolean canRestore(Object params, Object currentVisibility)
            throws ReflectiveOperationException {
        if (params == null || !Integer.valueOf(View.GONE).equals(currentVisibility)) {
            return false;
        }
        Object item = aweme.get(params);
        if (item == null || !Integer.valueOf(0).equals(type.invoke(item)) || ad.getBoolean(item)
                || !Boolean.FALSE.equals(paid.invoke(item)) || !Boolean.FALSE.equals(limited.invoke(item))
                || video.invoke(item) == null) {
            return false;
        }
        // The panel builder may check visibility twice for the same parameters.
        return restored.putIfAbsent(params, true) == null;
    }
}
