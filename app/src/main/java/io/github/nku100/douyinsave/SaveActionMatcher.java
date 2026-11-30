package io.github.nku100.douyinsave;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;

import org.luckypray.dexkit.DexKitBridge;
import org.luckypray.dexkit.query.FindMethod;
import org.luckypray.dexkit.query.enums.StringMatchType;
import org.luckypray.dexkit.query.matchers.MethodMatcher;
import org.luckypray.dexkit.result.FieldData;
import org.luckypray.dexkit.result.MethodData;

final class SaveActionMatcher {
    private static final String AWEME = DouyinSaveModule.TARGET + ".feed.model.Aweme";
    private static final String SHARE_PACKAGE = DouyinSaveModule.TARGET + ".sharer.ui.SharePackage";

    record Target(Method execute, Field aweme, Field source) {}

    private SaveActionMatcher() {}

    static Target resolve(String apkPath, ClassLoader loader) throws ReflectiveOperationException {
        try (var dex = DexKitBridge.create(apkPath)) {
            dex.setThreadNum(2);
            var hooks = dex.findMethod(FindMethod.create().matcher(MethodMatcher.create()
                    .paramTypes("android.content.Context", SHARE_PACKAGE)
                    .returnType("void", StringMatchType.Equals)
                    .usingStrings(Collections.singletonList("DownloadAction#execute"), StringMatchType.Equals)));
            var candidate = unique(hooks, "native save method");
            if (Modifier.isStatic(candidate.getModifiers())) {
                throw new NoSuchMethodException("Native save action is static");
            }

            var videoPaths = dex.findMethod(FindMethod.create().matcher(MethodMatcher.create()
                    .declaredClass(candidate.getClassName(), StringMatchType.Equals)
                    .paramTypes(SHARE_PACKAGE)
                    .returnType("void", StringMatchType.Equals)
                    .usingStrings(Collections.singletonList("DownloadAction#downloadVideo"), StringMatchType.Equals)));
            var videoPath = unique(videoPaths, "native video download path");
            FieldData aweme = unique(readFields(candidate, AWEME), "native save Aweme field");

            // The source marker is still a verified field name for the supported builds.
            var sourceFields = readFields(videoPath, "java.lang.String");
            sourceFields.removeIf(field -> !field.getFieldName().equals("g"));
            var source = unique(sourceFields, "native save source field");
            return new Target(candidate.getMethodInstance(loader), aweme.getFieldInstance(loader),
                    source.getFieldInstance(loader));
        }
    }

    private static List<FieldData> readFields(MethodData method, String type) {
        var fields = new LinkedHashMap<String, FieldData>();
        for (var access : method.getUsingFields()) {
            var field = access.getField();
            if (access.getUsingType().isRead() && field.getClassName().equals(method.getClassName())
                    && field.getTypeName().equals(type) && !Modifier.isStatic(field.getModifiers())) {
                fields.put(field.getDescriptor(), field);
            }
        }
        return new ArrayList<>(fields.values());
    }

    private static <T> T unique(List<T> candidates, String role) throws NoSuchMethodException {
        if (candidates.size() != 1) {
            throw new NoSuchMethodException(role + " candidates: " + candidates.size());
        }
        return candidates.get(0);
    }
}
