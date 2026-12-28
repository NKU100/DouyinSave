plugins {
    application
}

java {
    toolchain.languageVersion.set(JavaLanguageVersion.of(21))
}

val framework = providers.environmentVariable("MODULE_CI_ROOT")
    .orElse(file("../.module-ci").absolutePath).get()
val host = System.getProperty("os.name")
val platform = when {
    host.startsWith("Linux") -> "host"
    host.startsWith("Mac") -> "android-arm64-v8a" // Only the locked JVM API is used on macOS.
    else -> error("Run the compatibility checker on Linux or macOS")
}
val dexkitAar = configurations.create("dexkitAar") {
    isTransitive = false
    isCanBeConsumed = false
}
val prepared = layout.buildDirectory.dir("dexkit")
val prepareDexKit = tasks.register<Exec>("prepareDexKit") {
    val script = file("$framework/module_ci/prepare_dexkit.py")
    val lock = file("$framework/gradle/dexkit-lock.json")
    inputs.files(script, lock)
    inputs.files(dexkitAar)
    commandLine("python3", script.absolutePath, "--lock", lock.absolutePath,
        "--output", prepared.get().asFile.absolutePath, "--platform", platform)
    doFirst { args("--aar", dexkitAar.singleFile.absolutePath) }
}

sourceSets.main {
    java.srcDir("../app/src/main/java")
    java.include("**/HostBindings.java", "**/SaveActionMatcher.java",
        "**/StaticChecks.java", "**/CheckBindings.java")
}
application {
    mainClass.set("io.github.nku100.douyinsave.CheckBindings")
}

dependencies {
    add(dexkitAar.name, "org.luckypray:dexkit:${libs.versions.dexkit.get()}@aar")
    implementation(files(prepared.map { it.file("dexkit.jar") }).builtBy(prepareDexKit))
    implementation("org.jetbrains.kotlin:kotlin-stdlib:2.2.21")
    implementation("com.google.flatbuffers:flatbuffers-java:23.5.26")
    implementation("com.android.tools.smali:smali-dexlib2:3.0.10")
    implementation("com.google.code.gson:gson:2.11.0")
    testImplementation(libs.junit)
}
