package io.github.nku100.douyinsave;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.regex.Pattern;

final class OrdinaryVideo {
    private static final Pattern ID = Pattern.compile("[0-9]{1,24}");
    private final Method type;
    private final Method id;
    private final Method video;
    private final Field ad;
    private final Method paid;
    private final Method limited;

    record Item(String id, Object video) {}

    OrdinaryVideo(Class<?> model) throws ReflectiveOperationException {
        type = model.getMethod(HostBindings.TYPE);
        id = model.getMethod(HostBindings.ID);
        video = model.getMethod(HostBindings.VIDEO);
        ad = model.getField(HostBindings.AD);
        paid = model.getMethod(HostBindings.PAID);
        limited = model.getMethod(HostBindings.LIMITED);
    }

    Class<?> videoType() {
        return video.getReturnType();
    }

    Item read(Object item) throws ReflectiveOperationException {
        if (item == null || !Integer.valueOf(0).equals(type.invoke(item)) || ad.getBoolean(item)
                || !Boolean.FALSE.equals(paid.invoke(item)) || !Boolean.FALSE.equals(limited.invoke(item))
                || !(id.invoke(item) instanceof String aid) || !ID.matcher(aid).matches()) {
            return null;
        }
        Object model = video.invoke(item);
        return model == null ? null : new Item(aid, model);
    }
}
