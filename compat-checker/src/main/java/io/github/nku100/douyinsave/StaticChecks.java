package io.github.nku100.douyinsave;

import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile;
import com.android.tools.smali.dexlib2.iface.ClassDef;
import com.android.tools.smali.dexlib2.iface.Field;
import com.android.tools.smali.dexlib2.iface.Method;
import com.android.tools.smali.dexlib2.iface.value.StringEncodedValue;

import java.io.IOException;
import java.lang.reflect.Modifier;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.function.Predicate;
import java.util.zip.ZipFile;

/** Read DEX metadata without loading classes or executing code from a host APK. */
final class StaticChecks {
    private static final String AWEME = descriptor(HostBindings.AWEME);
    private static final String PARAMS = descriptor(HostBindings.PANEL_PARAMS);
    private static final String URL_MODEL = descriptor(HostBindings.VIDEO_URL);
    private static final String STRING = "Ljava/lang/String;";
    private final Map<String, ClassDef> classes = new HashMap<>();
    private int dexCount;

    StaticChecks(Path apk) throws IOException {
        try (var zip = new ZipFile(apk.toFile())) {
            var entries = zip.entries();
            while (entries.hasMoreElements()) {
                var entry = entries.nextElement();
                if (!entry.getName().matches("classes(?:[0-9]+)?\\.dex")) continue;
                dexCount++;
                try (var in = zip.getInputStream(entry)) {
                    var dex = new DexBackedDexFile(null, in.readAllBytes());
                    for (var type : dex.getClasses()) {
                        if (classes.putIfAbsent(type.getType(), type) != null) {
                            throw new IOException("Duplicate DEX definition: " + type.getType());
                        }
                    }
                }
            }
        }
        if (classes.isEmpty()) throw new IOException("No APK classes to inspect");
    }

    private static String descriptor(String name) {
        return "L" + name.replace('.', '/') + ";";
    }

    static <T> T one(Iterable<? extends T> items, Predicate<T> matches, String label)
            throws NoSuchMethodException {
        var found = new ArrayList<T>();
        for (T item : items) {
            if (matches.test(item)) found.add(item);
        }
        if (found.size() != 1) throw new NoSuchMethodException(label + " candidates: " + found.size());
        return found.getFirst();
    }

    private ClassDef lookup(String type) throws ClassNotFoundException {
        var value = classes.get(type);
        if (value == null) throw new ClassNotFoundException(type);
        return value;
    }

    private List<ClassDef> hierarchy(String name) {
        var chain = new ArrayList<ClassDef>();
        var seen = new HashSet<String>();
        while (classes.containsKey(name) && seen.add(name)) {
            var type = classes.get(name);
            chain.add(type);
            name = type.getSuperclass();
        }
        return chain;
    }

    private Method getter(String owner, String name, String result) throws NoSuchMethodException {
        for (var layer : hierarchy(owner)) {
            for (var method : layer.getMethods()) {
                if (method.getName().equals(name) && Modifier.isPublic(method.getAccessFlags())
                        && !Modifier.isStatic(method.getAccessFlags()) && method.getParameterTypes().isEmpty()
                        && (result == null || result.equals(method.getReturnType()))) {
                    return method;
                }
            }
        }
        throw new NoSuchMethodException(name);
    }

    private static String serializedName(Field field) {
        for (var annotation : field.getAnnotations()) {
            if (!annotation.getType().equals(descriptor(HostBindings.SERIALIZED))
                    || annotation.getVisibility() != 1) continue;
            for (var value : annotation.getElements()) {
                if (value.getName().equals("value") && value.getValue() instanceof StringEncodedValue text) {
                    return text.getValue();
                }
            }
        }
        return "";
    }

    private void saveMethod(SaveActionMatcher.Target target) throws ReflectiveOperationException {
        var owner = lookup(descriptor(target.owner()));
        var params = List.of("Landroid/content/Context;", descriptor(SaveActionMatcher.SHARE_PACKAGE));
        one(owner.getMethods(), m -> !Modifier.isStatic(m.getAccessFlags()) && m.getName().equals(target.method())
                && m.getReturnType().equals("V") && m.getParameterTypes().equals(params), "save method");
        one(owner.getFields(), f -> !Modifier.isStatic(f.getAccessFlags()) && f.getName().equals(target.aweme())
                && f.getType().equals(AWEME), "save model");
        one(owner.getFields(), f -> !Modifier.isStatic(f.getAccessFlags())
                && f.getName().equals(SaveActionMatcher.SOURCE_FIELD) && f.getType().equals(STRING), "source");
    }

    private String panel() throws ReflectiveOperationException {
        var method = one(lookup(descriptor(HostBindings.SAVE_MODULE)).getMethods(),
                m -> !Modifier.isStatic(m.getAccessFlags()) && m.getReturnType().equals("I")
                        && m.getParameterTypes().equals(List.of(PARAMS)), "visibility");
        var field = one(lookup(PARAMS).getFields(),
                f -> !Modifier.isStatic(f.getAccessFlags()) && f.getType().equals(AWEME), "panel model");
        return method.getName() + "/" + field.getName();
    }

    private List<String> model() throws ReflectiveOperationException {
        getter(AWEME, HostBindings.TYPE, "I");
        getter(AWEME, HostBindings.ID, STRING);
        getter(AWEME, HostBindings.PAID, "Z");
        getter(AWEME, HostBindings.LIMITED, "Z");
        var fields = new ArrayList<Field>();
        for (var type : hierarchy(AWEME)) type.getFields().forEach(fields::add);
        one(fields, f -> f.getName().equals(HostBindings.AD) && Modifier.isPublic(f.getAccessFlags())
                && !Modifier.isStatic(f.getAccessFlags()) && f.getType().equals("Z"), "ad");
        var video = lookup(getter(AWEME, HostBindings.VIDEO, null).getReturnType());
        getter(URL_MODEL, HostBindings.URL_LIST, "Ljava/util/List;");
        var found = new ArrayList<String>();
        var seen = new HashSet<String>();
        for (var type : hierarchy(video.getType())) {
            for (var field : type.getFields()) {
                var name = serializedName(field);
                if (HostBindings.PLAY_FIELDS.contains(name) && seen.add(name)
                        && !Modifier.isStatic(field.getAccessFlags())
                        && hierarchy(field.getType()).stream().anyMatch(t -> t.getType().equals(URL_MODEL))) {
                    found.add(name);
                }
            }
        }
        if (found.isEmpty()) throw new NoSuchFieldException("No video playback fields");
        return HostBindings.PLAY_FIELDS.stream().filter(found::contains).toList();
    }

    record Report(int dexFiles, int classes, SaveActionMatcher.Target target, String panel, List<String> playback) {}

    Report verify(SaveActionMatcher.Target target) throws ReflectiveOperationException {
        saveMethod(target);
        return new Report(dexCount, classes.size(), target, panel(), model());
    }
}
