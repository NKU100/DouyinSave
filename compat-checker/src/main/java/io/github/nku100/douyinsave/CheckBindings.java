package io.github.nku100.douyinsave;

import com.google.gson.Gson;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;

public final class CheckBindings {
    public static void main(String[] args) throws Exception {
        if (args.length != 2) throw new IllegalArgumentException("Expected a verified APK and a report path");
        System.loadLibrary("dexkit");
        var apk = Path.of(args[0]);
        var output = Path.of(args[1]);
        var json = new Gson();
        var metadata = new StaticChecks(apk);
        try {
            var target = SaveActionMatcher.resolve(apk.toString());
            Files.writeString(output, json.toJson(Map.of("status", "matched", "bindings", metadata.verify(target))));
        } catch (ReflectiveOperationException mismatch) {
            Files.writeString(output, json.toJson(Map.of("status", "incompatible",
                    "reason", mismatch.getClass().getSimpleName(), "detail", mismatch.getMessage())));
        }
    }
}
