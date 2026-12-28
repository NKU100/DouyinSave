"""Douyin channel, binding, album and native acceptance policy."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZipFile

from module_ci import device
from module_ci.contract import Fault, digest, fingerprint, references
from module_ci.records import input_digest, proposal
from module_ci.redroid import SERIAL
from scripts import acceptance, compatibility, hosted_smoke, regression
from scripts.smoke import HOST, SaveValidationError

HISTORY = Path('compatibility')
CACHE = Path('build/regression-cache')
CHECKER = Path('compat-checker/build')
TOOLS = Path('build-tools/37.0.0')
HOST_APK = 'douyin.apk'


def resolve(ctx, data):
    report = ctx.file('candidate.json')
    source = ['--url', data['url']] if data['source'] == 'explicit' else ['--download']
    subprocess.run([sys.executable, '-m', 'scripts.compatibility', 'inspect', *source,
                    '--report', report, '--apk', ctx.file(HOST_APK),
                    '--build-tools', Path(os.environ['ANDROID_HOME']) / TOOLS], check=True)
    metadata = json.loads(report.read_text())
    return dict(url=compatibility.validate_url(metadata['url']), sourcePolicy=ctx.write('bundle.json', {
        'apks': [ctx.ref(HOST_APK)], 'metadata': metadata}))


def metadata_for(ctx, candidate):
    meta = ctx.read(candidate['bundle'])['metadata']
    identity = candidate['identity']
    if (meta['version_code'] != identity['versionCode'] or meta['version_name'] != candidate['versionName']
            or identity['apkFiles'] != [dict(role='base', sha256=meta['sha256'])]):
        raise ValueError('Downloader and checker measured different APKs')
    compatibility.validate_url(meta['url'])
    return meta


def validation_inputs(ctx):
    return dict(sources=input_digest(Path('.'), [
        'app/src', 'app/build.gradle.kts', 'build.gradle.kts', 'settings.gradle.kts', 'gradlew', 'gradle',
        'compat-checker/src', 'compat-checker/build.gradle.kts', 'compat-checker/settings.gradle.kts',
        'ci', 'scripts', '.github/workflows/compatibility.yml', '.github/workflows/build.yml']),
        consent=os.getenv('RUNTIME_CONSENT') == 'true', hostedSoftwareDrawing=True,
        scenario=os.getenv('RUNTIME_SCENARIO', 'default'))


def inspect_bindings(apk, output):
    native = CHECKER / 'dexkit'
    if sys.platform == 'darwin':
        native = Path(os.environ['MODULE_CI_DARWIN_JNI'])
    subprocess.run(['java', '-Xmx3g', '-Djava.library.path=' + str(native.resolve()), '-cp',
                    str(CHECKER / 'install/douyin-compat-checker/lib/*'),
                    'io.github.nku100.douyinsave.CheckBindings', apk, output],
                   check=True, timeout=300)
    result = json.loads(output.read_text())
    if result['status'] not in ('matched', 'incompatible'):
        raise ValueError('Invalid JVM binding response')
    return result


def check(ctx, data):
    metadata = metadata_for(ctx, data['candidate'])
    subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'ci/tests'], check=True)
    subprocess.run(['./gradlew', '--no-daemon', '-p', 'compat-checker', 'test', 'installDist'], check=True)
    host = ctx.file(HOST_APK)
    candidate = inspect_bindings(host, ctx.file('candidate-bindings.json'))
    fixtures = ctx.file('fixtures')
    local = None if os.getenv('GITHUB_ACTIONS') else Path('build/local-fixtures')
    versions = regression.prepare(fixtures, Path(os.environ['ANDROID_HOME']) / TOOLS, local=local, cache=CACHE)
    pinned = {row['version_code']: row for row in json.loads(regression.FIXTURES.read_text())}
    missing = sorted(set(pinned) - set(versions))
    if any('url' in pinned[v] for v in missing):
        raise Fault('unavailable', 'HISTORICAL_APK_MISSING')
    cases = []
    for code in versions:
        item = pinned[code]
        bindings = (candidate if item['sha256'] == metadata['sha256'] else
                    inspect_bindings(fixtures / f'douyin-{code}.apk', ctx.file(f'bindings-{code}.json')))
        cases.append(dict(versionCode=code, sha256=item['sha256'], **bindings))
        print(f"JVM {code}: {bindings['status']}", flush=True)
    passed = all(row['status'] == 'matched' for row in cases)
    required = sorted({row['sha256'] for row in cases} | {metadata['sha256']})
    report = dict(apkSha256=metadata['sha256'], candidate=candidate, regression=cases,
                  localOnly=missing, required=required)
    if summary := os.getenv('GITHUB_STEP_SUMMARY'):
        with Path(summary).open('a') as out:
            print(f"JVM 候选 {metadata['version_name']} 检查结果为 {candidate['status']}。", file=out)
            print('本轮固定样本 ' + '、'.join(map(str, versions)) + '。', file=out)
            if missing:
                print('仅本地存档，未在本轮验证 ' + '、'.join(map(str, missing)) + '。', file=out)
    return dict(candidate=candidate['status'], regression='passed' if passed else 'failed',
                checkKey=fingerprint([candidate, required]), reason='BINDINGS_' + candidate['status'].upper(),
                report=ctx.write('check.json', report))


def lookup(ctx, data):
    meta = metadata_for(ctx, data['candidate'])
    key = data['reuseKey']
    if not acceptance.reusable(HISTORY, meta, key):
        return dict(hit=False)
    path = acceptance.record_path(HISTORY, acceptance.identity(meta, key))
    row = json.loads(path.read_text())
    return dict(hit=True, recordId=path.stem, proof=ctx.write('reuse.json', row))


def build(ctx, data):
    if os.getenv('MODULE_RUN_ID'):
        raise ValueError('This project does not publish externally reusable hosted modules')
    meta = metadata_for(ctx, data['candidate'])
    if ctx.read(data['checkReport'])['apkSha256'] != meta['sha256']:
        raise ValueError('Build is not for the checked candidate')
    subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'scripts'], check=True)
    subprocess.run(['./gradlew', '--no-daemon', '-PhostedSoftwareDrawing=true',
                    ':app:testDebugUnitTest', ':app:lintDebug', ':app:assembleDebug',
                    ':app:assembleDebugAndroidTest', ':app:assembleRelease'], check=True)
    root = Path('app/build/outputs/apk')
    module = root / 'debug/app-debug.apk'
    for path, expected in [(module, True), (root / 'release/app-release-unsigned.apk', False)]:
        with ZipFile(path) as archive:
            hosted = any(b'Test software window ' in archive.read(name) for name in archive.namelist()
                         if name.startswith('classes') and name.endswith('.dex'))
            if hosted != expected:
                raise ValueError('Hosted drawing profile not isolated from production')
    ctx.file('module').mkdir(exist_ok=True)
    shutil.copyfile(module, ctx.file('module/app-debug.apk'))
    shutil.copyfile(root / 'androidTest/debug/app-debug-androidTest.apk', ctx.file('module/test.apk'))
    sdk = Path(os.environ['ANDROID_HOME'])
    device.compile_probe(Path(device.__file__).parent / 'assets/UiHierarchy.java', ctx.file('module/ui.jar'), sdk)
    device.compile_probe(Path('scripts/RuntimeNetworkProbe.java'), ctx.file('module/network.jar'), sdk)
    tools = {name: ctx.ref('module/' + path) for name, path in
             [('test', 'test.apk'), ('ui', 'ui.jar'), ('network', 'network.jar')]}
    return dict(module=ctx.ref('module/app-debug.apk'), tools=ctx.write('module/tools.json', tools))


def runtime_files(ctx, state):
    return ['module']


def report_files(ctx, state):
    return []


def metadata(ctx, state):
    meta = metadata_for(ctx, state['candidate'])
    folder = Path('work/module-ci/badge')
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'candidate.json').write_text(json.dumps(meta) + '\n')
    return dict(artifact_prefix='douyinsave', badge_artifact='douyinsave-badge-' + os.environ['GITHUB_RUN_ATTEMPT'])


def checked_fixture(path, expected):
    if path.is_symlink() or not path.is_file() or digest(path) != expected:
        raise ValueError('Runtime sample differs from the signed JVM input')
    return path


def restore(ctx, state):
    meta = metadata_for(ctx, state['candidate'])
    check_report = ctx.read(state['check']['report'])
    pinned = {row['version_code']: row for row in json.loads(regression.FIXTURES.read_text())}
    files = {}
    for item in [meta, *(pinned[case['versionCode']] for case in check_report['regression'])]:
        code, expected = item['version_code'], item['sha256']
        if expected in files:
            continue
        path = ctx.file(HOST_APK if not files else f'fixtures/douyin-{code}.apk')
        path.parent.mkdir(parents=True, exist_ok=True)
        cached = CACHE / f'douyin-{code}.apk'
        if cached.is_file() and not cached.is_symlink() and digest(cached) == expected:
            shutil.copyfile(cached, path)
        else:
            compatibility.download(item['url'], path)
        files[expected] = checked_fixture(path, expected)
    if sorted(files) != check_report['required']:
        raise ValueError('Android and JVM regression coverage differ')
    ctx.samples = files


def android_regression(module, test, samples, code):
    try:
        subprocess.run(['bash', 'scripts/probe-binding.sh', module, test, *samples],
                       check=True, timeout=900, env={**os.environ, 'DOUYINSAVE_CHECK_MEDIA': 'true',
                                                   'DOUYINSAVE_CANDIDATE_CODE': str(code)})
    except subprocess.CalledProcessError as error:
        reason = {21: 'MEDIASTORE_REGRESSION_FAILED', 22: 'ANDROID_BINDING_FAILED'}
        raise Fault('unavailable', reason.get(error.returncode, 'ANDROID_PROBE_UNAVAILABLE')) from None


@contextmanager
def open_device(ctx, environment, state):
    aid = os.environ.pop('RUNTIME_TARGET', '')
    if not re.fullmatch(r'[0-9]{1,24}', aid):
        raise Fault('unavailable', 'MISSING_RUNTIME_TARGET')
    tools = ctx.read(state['build']['tools'])
    module = ctx.verify(state['build']['module'])
    for ref in references(tools):
        ctx.verify(ref)
    args = SimpleNamespace(output=ctx.file('private'), adb='/usr/bin/adb', expect_long_press=True)
    smoke = ctx.smoke = hosted_smoke.HostedSmoke(args, environment, SERIAL, aid)
    try:
        smoke.verify_device()
        android_regression(module, ctx.verify(tools['test']), ctx.samples.values(),
                           state['candidate']['identity']['versionCode'])
        device.install(ctx, environment, state)
        for name, remote in [('ui', 'ui-hierarchy'), ('network', 'runtime-network')]:
            environment.adb(['push', str(ctx.verify(tools[name])), f'/data/local/tmp/{remote}.jar'], 'push-' + name)
        version = re.search(r'versionCode=(\d+)', smoke.shell('dumpsys', 'package', HOST))
        if not version or int(version[1]) != state['candidate']['identity']['versionCode']:
            raise ValueError('Installed host version differs from the checked APK')
        yield device.Device(environment, ctx, state, smoke.module_state)
    finally:
        smoke.finish(print_report=False)


def failure(smoke, error):
    return dict(result='failed', stage=smoke.stage,
                validationFailure=hosted_smoke.validation_failure(smoke.stage, error),
                signals=hosted_smoke.failure_signals(smoke), network=hosted_smoke.network_status(smoke),
                ui=hosted_smoke.ui_status(smoke), longPress=smoke.long_press_evidence(),
                networkRetries=smoke.network_retries, error=type(error).__name__)


def probe(ctx, data):
    smoke = ctx.smoke
    if data['phase'] == 'off':
        try:
            ctx.before = smoke.native_baseline()
            off = dict(nativeBaseline=smoke.report['nativeBaseline'],
                       count=smoke.long_press_entries['native baseline'])
            return dict(observations=ctx.write('baseline.json', off))
        except Exception as error:
            ctx.write('status.json', failure(smoke, error))
            raise Fault('unavailable', 'NATIVE_BASELINE_UNAVAILABLE') from None
    meta = metadata_for(ctx, data['candidate'])
    identity = dict(versionCode=meta['version_code'], apkSha256=meta['sha256'],
                    moduleSha256=data['module']['sha256'], android=dict(media=True, apks=sorted(ctx.samples)))
    try:
        smoke.save_video(ctx.before)
        smoke.stage = 'long-press hook verification'
        evidence = smoke.long_press_evidence()
        if not evidence['softwareWindowApplied']:
            raise RuntimeError('Expected the hosted software drawing profile')
        if not evidence['hookMatched'] or (evidence['entryCounts']['native baseline'] == 0
                                          and not evidence['entryRestored']):
            raise SaveValidationError('Missing long-press evidence')
        status = dict(result='passed', nativeBaseline=smoke.report['nativeBaseline'],
                      videoSha256=digest(smoke.output / 'video.mp4'), duration=smoke.report['duration'],
                      longPress=evidence, directDetailFallback=bool(smoke.report.get('directDetailFallback')))
    except Exception as error:
        status = failure(smoke, error)
    return dict(observations=ctx.write('status.json', {**identity, **status}))


def evidence_files(ctx):
    if ctx.file('observations.json').exists():
        return []
    return ['status.json'] if ctx.file('status.json').exists() else []


def judge(ctx, data):
    meta = metadata_for(ctx, data['candidate'])
    observed = ctx.read(data['enabled'])
    before = ctx.read(data['baseline'])
    if (observed['apkSha256'] != meta['sha256'] or observed['versionCode'] != meta['version_code']
            or observed['moduleSha256'] != data['module']['sha256']
            or observed['android'] != dict(media=True, apks=ctx.read(data['checkReport'])['required'])):
        raise ValueError('Device evidence does not match the verified module, APK and Android probes')
    if observed['result'] == 'passed':
        acceptance.checked_evidence(observed, meta['version_code'])
        if (before['nativeBaseline'] != observed['nativeBaseline'] or observed['duration'] <= 0
                or observed['longPress']['entryCounts']['native baseline'] != before['count']):
            raise ValueError('Mismatched native baseline or invalid duration')
        verdict, reason = 'verified', 'SAVE_VERIFIED'
    elif acceptance.confirmed_failure(observed, dict(versionCode=meta['version_code'], apkSha256=meta['sha256'])):
        verdict, reason = 'rejected', 'SAVE_FAILED'
    else:
        verdict, reason = 'unavailable', 'INSUFFICIENT_RUNTIME_EVIDENCE'
    return dict(verdict=verdict, reason=reason, proof=ctx.write('save-proof.json', observed))


def record(ctx, data):
    meta, proof = metadata_for(ctx, data['candidate']), ctx.read(data['proof'])

    def update(folder):
        if data['action'] == 'register':
            acceptance.register(folder, meta, proof, data['reuseKey'], int(os.environ['GITHUB_RUN_ID']),
                                int(os.environ['GITHUB_RUN_ATTEMPT']))
        else:
            acceptance.invalidate(folder, meta, proof, data['reuseKey'])

    return dict(changes=proposal(ctx, HISTORY, update))


def outcome(ctx, state):
    return dict(validation_outcome=state['verdict'].upper())
