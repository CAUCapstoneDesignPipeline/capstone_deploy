import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from test_ai_release import AI_IMAGE, CA, ai_manifest, sha
from contract import ReleaseError
import ai_attestation as att
import ai_auto
import caller
import host

AI = 'CAUCapstoneDesignPipeline/capstone_code_AI'
DIGEST = 'sha256:' + '7' * 64
NOW = 1794700000
USED = sorted(set(host.AI_DEFAULT_PROFILES.values()))
EXTRACT = {'profileVersion': 'extract-det-3', 'provider': 'local', 'model': 'kiwi-tfidf-markdown',
           'modelRevision': 'cfg-1+idf-2', 'promptVersion': 'rules-1', 'schemaVersion': '1.0', 'preprocessingVersion': 'md-mask-1'}


class FakeSource:
    """Profile tables and per-file content of one AI commit; `code` changes the code hash of every reasoning profile."""

    def __init__(self, code=b'v1', extra=()):
        self.code = code
        self.extra = set(extra)

    def profiles(self):
        extract = {'extract-det-3': {'id': 'extract-det-3', 'relations': 'rules'}}
        extract.update(getattr(self, 'extract', {}))
        reasoning = {}
        for profile in USED:
            if profile in ('extract-det-3', 'embeddings-bge-m3-1'):
                continue
            operation = {'explain-llm-8': 'explain', 'facts-llm-3': 'facts', 'derive-sound-1': 'derive'}.get(profile, 'merge')
            model = 'llm' if operation in att.LLM_ROLE else 'rules'
            reasoning[profile] = {'id': profile, 'operation': operation, 'model': model, 'prompt': profile, 'files': ('x.py',)}
        for profile in self.extra:
            reasoning[profile] = {'id': profile, 'operation': 'merge', 'model': 'rules', 'prompt': profile, 'files': ('x.py',)}
        reasoning.update(getattr(self, 'dev', {}))
        embedding = {'embeddings-bge-m3-1': {'id': 'embeddings-bge-m3-1', 'backend': 'sentence-transformers',
                                             'model': host.AI_EMBEDDING['name'], 'revision': host.AI_EMBEDDING['revision'], 'prefix': ''}}
        return reasoning, extract, embedding

    def code_revision(self, files):
        return sha(self.code)[:12]

    def tree(self, path):
        """git object id of a file or directory; `trees` overrides single paths."""
        return getattr(self, 'trees', {}).get(path, 'object-1:' + path)

    def read(self, path):
        if path == 'app/services/relations/typer.py':
            return b'PROMPT_VERSION = "relation-typing-1"\n'
        assert path == 'uv.lock', path
        kiwi = getattr(self, 'kiwi', '0.24.0')
        return ('[[package]]\nname = "kiwipiepy"\nversion = "%s"\nsource = { registry = "https://pypi.org/simple" }\n\n'
                '[[package]]\nname = "kiwipiepy-model"\nversion = "%s"\n' % (kiwi, kiwi)).encode()


def dev_source(source):
    """Add the four dev profiles as the AI source declares them (app/services/reasoning, app/core/config.py)."""
    source.extract = dict(getattr(source, 'extract', {}), **{'extract-hybrid-2': {'id': 'extract-hybrid-2', 'relations': 'rules+structure+llm'}})
    source.dev = {
        'links-hybrid-1': {'id': 'links-hybrid-1', 'operation': 'links', 'model': 'kiwi-tfidf-adamic-adar+llm-typing',
                           'prompt': 'links-hybrid-1', 'files': ('x.py',), 'requires': ('extractor', 'typer')},
        'edges-llm-2': {'id': 'edges-llm-2', 'operation': 'edges', 'model': 'llm', 'prompt': 'edges-llm-2', 'files': ('x.py',),
                        'requires': ('edge_judge',)},
        'explanation-hybrid-3': {'id': 'explanation-hybrid-3', 'operation': 'explanation', 'model': 'llm',
                                 'prompt': 'explanation-llm-2', 'files': ('x.py',), 'requires': ('explanation_judge',)}}
    return source


def ai_release(name='ai-fixture-v3', image=AI_IMAGE, source='b' * 40):
    return {'schemaVersion': 1, 'kind': 'ai', 'releaseId': name, 'image': image, 'sourceSha': source,
            'bootstrapRevision': 'd' * 40, 'configRevision': 'e' * 64, 'idf': {'sha256': 'c' * 64, 'sourceSha': source},
            'model': dict(host.AI_EMBEDDING), 'profiles': USED + ['extract-hybrid-1'], 'tls': {'caSha256': sha(CA)},
            'provider': {'name': 'anthropic', 'models': {'facts': 'claude-opus-5-5', 'explain': 'claude-opus-5-5', 'sound': 'claude-opus-5-5'}}}


def world(code=b'v1'):
    """Recorded app state whose installed attestation is exactly what the offline method gives for `code`."""
    release = ai_release()
    sources = {'b' * 40: FakeSource(code), '9' * 40: FakeSource(b'v2', ['extract-hybrid-1'])}
    meta = att.expected(sources['b' * 40], release, USED, {'extract-det-3': EXTRACT})
    installed = att.content(att.build(release, meta))
    app = ai_manifest('cur', release='ai-fixture-v3')
    app['ai']['attestationSha256'] = att.sha256(installed)
    return {'current': app, 'previous': None}, {'current': 'ai-fixture-v3', 'previous': 'ai-fixture-v2'}, release, installed, sources


def env(**extra):
    value = {'GITHUB_REPOSITORY': AI, 'GITHUB_REPOSITORY_ID': caller.CALLERS[AI][0], 'GITHUB_REPOSITORY_OWNER_ID': caller.OWNER,
             'GITHUB_REF': 'refs/heads/develop', 'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_SHA': '9' * 40,
             'GITHUB_WORKFLOW_REF': AI + '/.github/workflows/release.yml@refs/heads/develop', 'GCP_DEPLOY_ENABLED': 'true',
             'COMPONENT': 'ai', 'OPERATION': 'deploy', 'DEPLOY_TOOL_SHA': 'a' * 40, 'SOURCE_SHA': '9' * 40, 'IMAGE_DIGEST': DIGEST}
    value.update(extra)
    return value


def plan(state, ai_state, release, installed, sources, be=None, exported=None, operation='deploy', previous=None):
    schema = {'Derivation': {'properties': {'a': {'type': 'string'}}, 'required': ['a']}}
    return ai_auto.plan(state, ai_state, release, previous, installed, sources, be or schema, exported or schema,
                        operation, '9' * 40, DIGEST, NOW)


class AiAutoTest(unittest.TestCase):
    def test_identity(self):
        with patch.object(caller.subprocess, 'check_output', return_value='a' * 40 + '\n'), \
                patch.object(caller, 'on_branch', return_value=True):
            self.assertEqual(ai_auto.identity(env(), Path('.')), 'deploy')
            for operation in ('rollback', 'config'):
                self.assertEqual(ai_auto.identity(env(OPERATION=operation, IMAGE_DIGEST=''), Path('.')), operation)
            tag = 'refs/tags/v2026.12.07'
            self.assertEqual(ai_auto.identity(env(GITHUB_EVENT_NAME='release', GITHUB_REF=tag,
                                                  GITHUB_WORKFLOW_REF=AI + '/.github/workflows/release.yml@' + tag), Path('.')), 'deploy')
            for key, value in [('GITHUB_REPOSITORY', 'CAUCapstoneDesignPipeline/capstone_code_BE'), ('GITHUB_REPOSITORY_ID', '1'),
                               ('GITHUB_REF', 'refs/heads/main'), ('GITHUB_EVENT_NAME', 'push'),
                               ('GITHUB_WORKFLOW_REF', AI + '/.github/workflows/ci.yml@refs/heads/develop'),
                               ('GCP_DEPLOY_ENABLED', 'false'), ('OPERATION', 'manifest'), ('DEPLOY_TOOL_SHA', 'b' * 40),
                               ('SOURCE_SHA', '8' * 40), ('IMAGE_DIGEST', 'latest'), ('COMPONENT', 'be')]:
                with self.subTest(key=key), self.assertRaises(ReleaseError):
                    ai_auto.identity(env(**{key: value}), Path('.'))

    def test_config_keeps_image_and_source(self):
        state, ai_state, release, installed, sources = world()
        config = {key: copy.deepcopy(value) for key, value in release.items() if key not in ai_auto.RELEASE_FIELDS}
        del config['idf']['sourceSha']
        self.assertIsNone(ai_auto.configure_ai(release, config, NOW))
        self.assertEqual(ai_auto.plan(state, ai_state, release, None, installed, sources, {}, None, 'config', None, None, NOW,
                                      config), {'noop': True})
        config['runtime'] = {'maxInflight': 5}
        sources['b' * 40].extra = {'extract-hybrid-1'}
        bundle = ai_auto.plan(state, ai_state, release, None, installed, sources, {}, None, 'config', None, None, NOW, config)
        target = bundle['target']
        self.assertEqual((target['image'], target['sourceSha'], target['idf']['sourceSha']),
                         (release['image'], release['sourceSha'], release['sourceSha']))
        self.assertEqual((target['runtime'], bundle['operation'], bundle['widen']), ({'maxInflight': 5}, 'deploy', None))
        self.assertTrue(target['releaseId'].startswith('cd-ai-config-'))
        for bad in (dict(config, image=release['image']), dict(config, idf=dict(config['idf'], sourceSha='c' * 40))):
            with self.assertRaises(ReleaseError):
                ai_auto.configure_ai(release, bad, NOW)

    def test_changed_stamps_widen_then_narrow(self):
        state, ai_state, release, installed, sources = world()
        bundle = plan(state, ai_state, release, installed, sources)
        target = bundle['target']
        self.assertEqual((target['releaseId'], target['sourceSha'], target['image'].split('@')[1]),
                         ('cd-ai-20261114234640-9999999', '9' * 40, DIGEST))
        self.assertEqual({k for k in release if release[k] != target[k]}, {'releaseId', 'sourceSha', 'image', 'idf'})
        self.assertEqual(target['idf'], dict(release['idf'], sourceSha='9' * 40))
        widen, narrow = bundle['widen'], bundle['narrow']
        self.assertEqual(widen['releaseManifest'], release)
        self.assertEqual(narrow['releaseManifest'], target)
        old = att.normalized(json.loads(installed)['expectedMeta'])
        for profile in USED:
            entries = att.stamps(widen['expectedMeta'][profile])
            self.assertTrue(all(s in entries for s in old[profile] + att.stamps(narrow['expectedMeta'][profile])), profile)
        self.assertEqual(att.stamps(narrow['expectedMeta']['extract-det-3']), [EXTRACT])
        self.assertEqual(len(widen['expectedMeta']['derive-sound-1']), 4)
        self.assertEqual(ai_auto.unpack(ai_auto.pack(bundle)), bundle)

    def test_unchanged_stamps_skip_widen_and_same_image_is_noop(self):
        state, ai_state, release, installed, sources = world()
        sources['9' * 40] = FakeSource(b'v1', ['extract-hybrid-1'])
        self.assertIsNone(plan(state, ai_state, release, installed, sources)['widen'])
        same = ai_auto.plan(state, ai_state, release, None, installed, sources, {}, {}, 'deploy', release['sourceSha'],
                            release['image'].split('@')[1], NOW)
        self.assertEqual(same, {'noop': True})

    def test_gates(self):
        state, ai_state, release, installed, sources = world()
        be = {'Derivation': {'properties': {'a': {'type': 'string'}}, 'required': ['a']}}
        newer = {'Derivation': {'properties': {'a': {'type': 'string'}, 'b': {'type': 'string'}}, 'required': ['a', 'b']}}
        relaxed = {'Derivation': {'properties': {'a': {'type': 'string'}, 'b': {'type': 'string'}}, 'required': ['a']}}
        def changed(**attrs):
            source = FakeSource(b'v2', ['extract-hybrid-1'])
            for key, value in attrs.items():
                setattr(source, key, value)
            return dict(sources, **{'9' * 40: source})
        self.assertTrue(plan(state, ai_state, release, installed, sources, relaxed, newer)['narrow'])
        for name, change in [
                ('schema', lambda: plan(state, ai_state, release, installed, sources, be, newer)),
                ('tampered install', lambda: plan(state, ai_state, release, installed + b' ', sources)),
                ('wrong stamps', lambda: plan(state, ai_state, release, installed, dict(sources, **{'b' * 40: FakeSource(b'other')}))),
                ('dropped profile', lambda: plan(state, ai_state, release, installed, dict(sources, **{'9' * 40: FakeSource(b'v2')}))),
                ('records disagree', lambda: plan(state, dict(ai_state, current='ai-other'), dict(release, releaseId='ai-other'), installed, sources)),
                ('no previous', lambda: plan(state, ai_state, release, installed, sources, operation='rollback')),
                ('extract.py changed', lambda: plan(state, ai_state, release, installed, changed(trees={'app/services/concepts/extract.py': 'object-2'}))),
                ('markdown.py changed', lambda: plan(state, ai_state, release, installed, changed(trees={'app/services/concepts/markdown.py': 'object-2'}))),
                ('extract config changed', lambda: plan(state, ai_state, release, installed, changed(trees={'app/services/concepts/config.py': 'object-2'}))),
                ('kiwi changed', lambda: plan(state, ai_state, release, installed, changed(kiwi='0.25.0'))),
                ('kiwi unpinned', lambda: plan(state, ai_state, release, installed, changed(read=lambda path: b''))),
                ('extract profile changed', lambda: plan(state, ai_state, release, installed,
                                                         changed(extract={'extract-det-3': {'id': 'extract-det-3', 'relations': 'rules+structure'}})))]:
            with self.subTest(name), self.assertRaises(ReleaseError):
                change()
        self.assertEqual(att.schema_problems(be, newer), ['/Derivation/properties/b'])
        self.assertEqual(att.schema_problems(newer, relaxed), ['/Derivation/required'])
        self.assertEqual(att.schema_problems(relaxed, newer), [])

    def test_new_extractor_files_keep_the_pinned_idf(self):
        # A new extractor in app/services/concepts changes the folder but not what the IDF check hashes.
        state, ai_state, release, installed, sources = world()
        sources['9' * 40].trees = {'app/services/concepts': 'object-2', 'app/services/concepts/student.py': 'object-2'}
        sources['9' * 40].extract = {'extract-student-1': {'id': 'extract-student-1', 'relations': 'rules+structure', 'student': 'extract-student-1'}}
        bundle = plan(state, ai_state, release, installed, sources)
        self.assertEqual(bundle['target']['idf'], dict(release['idf'], sourceSha='9' * 40))

    def test_rollback_and_pending_narrow(self):
        state, ai_state, release, installed, sources = world()
        previous = ai_release('ai-fixture-v2', source='9' * 40)
        back = plan(state, ai_state, release, installed, sources, operation='rollback', previous=previous)
        self.assertEqual((back['target'], back['expectedAi']), (previous, 'ai-fixture-v3'))
        self.assertEqual(ai_auto.ai_request(back)['operationId'], 'cd-rollback-ai-fixture-v3')
        # The AI switched to the target but the narrow release did not happen: the next plan narrows only.
        bundle = plan(state, ai_state, release, installed, sources)
        switched = {'current': bundle['target']['releaseId'], 'previous': 'ai-fixture-v3'}
        widened = att.content(bundle['widen'])
        state['current']['ai']['attestationSha256'] = att.sha256(widened)
        pending = ai_auto.plan(state, switched, bundle['target'], release, widened, sources, {}, {}, 'deploy', '9' * 40, DIGEST, NOW + 60)
        self.assertEqual((pending['target'], pending['widen'], pending['narrow']), (bundle['target'], None, bundle['narrow']))

    def test_app_release_pins_only_ai_fields(self):
        state, _, release, _, _ = world()
        base = state['current']
        target = ai_auto.app_release(base, 'narrow', dict(release, image='asia-northeast3-docker.pkg.dev/capsnote/capstone-ai/ai@' + DIGEST,
                                                          releaseId='cd-ai-x', sourceSha='9' * 40), 'f' * 64, NOW)
        self.assertEqual(target['releaseId'], 'cd-narrow-20261114234640-9999999')
        self.assertEqual({k for k in base if base[k] != target[k]}, {'releaseId', 'aiImage', 'ai'})
        self.assertEqual({k for k in base['ai'] if base['ai'][k] != target['ai'][k]}, {'release', 'attestationSha256'})
        self.assertIsNone(ai_auto.app_release(base, 'widen', release, base['ai']['attestationSha256'], NOW))

    def test_ai_step_follows_the_host_protocol(self):
        state, ai_state, release, installed, sources = world()
        bundle = plan(state, ai_state, release, installed, sources)
        request = ai_auto.ai_request(bundle)

        class Cloud:
            def __init__(self):
                self.objects = {'state.json': dict(ai_state)}

            def read(self, key):
                return copy.deepcopy(self.objects.get(key)), 1

            def put(self, key, value, generation):
                assert generation == 0 and key not in self.objects
                self.objects[key] = value

        cloud, commands = Cloud(), []
        journal = json.dumps({'requestHash': ai_auto.ai_digest(request), 'phase': 'succeeded'}).encode()

        def ssh(command, check=True):
            commands.append(command)
            return journal if command.startswith('sudo cat') else b''

        ai_auto.ai_step({}, cloud, bundle, ssh, sleep=lambda s: None)
        self.assertEqual(cloud.objects['releases/%s.json' % request['releaseId']], bundle['target'])
        self.assertEqual(cloud.objects['operations/%s.json' % request['operationId']], request)
        self.assertIn('release.py run --operation-id ' + request['operationId'], commands[0])
        cloud.objects['state.json'] = {'current': 'ai-elsewhere', 'previous': None}
        with self.assertRaises(ReleaseError):
            ai_auto.ai_step({}, cloud, bundle, ssh, sleep=lambda s: None)
        cloud = Cloud()
        rejected = []

        def silent(command, check=True):
            rejected.append(command)
            return b'inactive\n' if command.startswith('systemctl') else (None if command.startswith('sudo cat') else b'')

        with self.assertRaises(ReleaseError):
            ai_auto.ai_step({}, cloud, bundle, silent, sleep=lambda s: None)
        self.assertLess(len(rejected), 6)
        failed = json.dumps({'requestHash': ai_auto.ai_digest(request), 'phase': 'reverted'}).encode()
        cloud = Cloud()
        with self.assertRaises(ReleaseError):
            ai_auto.ai_step({}, cloud, bundle, lambda c, check=True: failed if c.startswith('sudo cat') else b'', sleep=lambda s: None)

    def test_fixed_host_commands(self):
        digest = 'a' * 64
        command = ai_auto.install_command(digest)
        self.assertIn('/etc/capstone-gcp/ai/' + digest + '.attestation.json', command)
        self.assertIn('sha256sum -c', command)
        for bad in ('../x', 'A' * 64, 'a' * 63):
            with self.assertRaises(ReleaseError):
                ai_auto.install_command(bad)
            with self.assertRaises(ReleaseError):
                ai_auto.read_command(bad)

    def test_image_cleanup_keeps_current_and_previous_and_never_fails(self):
        old, new = AI_IMAGE, AI_IMAGE[:-64] + '2' * 64
        command = ai_auto.prune_command(sorted({old, new}))
        self.assertIn(' %s %s ' % tuple(sorted({old, new})), command)
        self.assertIn(AI_IMAGE.split('@')[0] + ');', command)
        for bad in ([], ['ubuntu:latest'], [old + '; rm -rf /']):
            with self.assertRaises(ReleaseError):
                ai_auto.prune_command(bad)
        calls = []

        def ssh(command, check=True):
            calls.append((command, check))
            raise TimeoutError

        ai_auto.prune({'target': {'image': new}, 'currentAi': {'image': old}}, ssh)
        self.assertEqual(calls, [(command, False)])

    # ------------------------------------------------------------------ dev profiles (LLM relations and judges)
    DEV = {'extract': 'extract-hybrid-2', 'links': 'links-hybrid-1', 'edges': 'edges-llm-2',
           'verify-explanation': 'explanation-hybrid-3'}

    def dev_world(self):
        """world() whose AI source serves the four dev profiles and whose release pins relation/verify models."""
        state, ai_state, release, installed, sources = world()
        release['provider']['models'].update(relation='claude-opus-5-5', verify='claude-sonnet-5-5')
        release['profiles'] = sorted(set(release['profiles']) | set(self.DEV.values()))
        meta = att.expected(sources['b' * 40], release, USED, {'extract-det-3': EXTRACT})
        installed = att.content(att.build(release, meta))
        state['current']['ai']['attestationSha256'] = att.sha256(installed)
        sources['b' * 40].extra = {'extract-hybrid-1'}
        for source in sources.values():
            dev_source(source)
        return state, ai_state, release, installed, sources

    def test_dev_profile_stamps_match_the_ai_meta(self):
        _, _, release, _, sources = self.dev_world()
        got = att.expected(sources['b' * 40], release, list(self.DEV.values()), {'extract-det-3': EXTRACT})
        code = sha(b'v1')[:12]
        typed = 'kiwi-tfidf-adamic-adar+llm-typing:claude-opus-5-5'
        self.assertEqual(got, {
            # app/api/v1/extract.py: deterministic stamp + relation LLM provider/model and the typer prompt
            'extract-hybrid-2': [dict(EXTRACT, profileVersion='extract-hybrid-2', provider='local+anthropic',
                                      model='kiwi-tfidf-markdown+claude-opus-5-5', promptVersion='relation-typing-1+rules-1')],
            # app/api/v1/links.py: "<method>:<typer model>"
            'links-hybrid-1': [att.stamp('links-hybrid-1', 'local+anthropic', typed, typed + '@' + code, 'links-hybrid-1')],
            # app/api/v1/reasoning.py: judge provider/model; both judges use the "verify" role
            'edges-llm-2': [att.stamp('edges-llm-2', 'anthropic', 'claude-sonnet-5-5', 'claude-sonnet-5-5@' + code, 'edges-llm-2')],
            'explanation-hybrid-3': [att.stamp('explanation-hybrid-3', 'anthropic', 'claude-sonnet-5-5',
                                               'claude-sonnet-5-5@' + code, 'explanation-llm-2')]})

    def test_extract_profiles_outside_the_extractor_are_refused(self):
        _, _, release, _, sources = self.dev_world()
        source = sources['b' * 40]
        for profile, fields in (('extract-hybrid-3', {'relations': 'rules+structure+llm', 'concept_filter': True}),
                                ('extract-student-1', {'relations': 'rules+structure', 'student': 'extract-student-1'})):
            source.extract = dict(source.extract, **{profile: dict(fields, id=profile)})
            with self.subTest(profile), self.assertRaises(ReleaseError):
                att.expected(source, release, [profile], {'extract-det-3': EXTRACT})
        with self.assertRaises(ReleaseError):
            att.expected(source, release, ['extract-hybrid-2'], {})

    def test_switching_back_derives_the_deterministic_stamp(self):
        _, _, release, _, sources = self.dev_world()
        hybrid = att.expected(sources['b' * 40], release, ['extract-hybrid-2'], {'extract-det-3': EXTRACT})
        self.assertEqual(att.expected(sources['b' * 40], release, ['extract-det-3'], hybrid), {'extract-det-3': [EXTRACT]})

    def test_config_attests_the_profiles_the_app_switches_to(self):
        state, ai_state, release, installed, sources = self.dev_world()
        config = {key: copy.deepcopy(value) for key, value in release.items() if key not in ai_auto.RELEASE_FIELDS}
        del config['idf']['sourceSha']
        def run(profiles, conf=config):
            return ai_auto.plan(state, ai_state, release, None, installed, sources, {}, None, 'config', None, None, NOW,
                                conf, profiles)
        self.assertEqual(run({}), {'noop': True})
        # Same AI configuration: no AI change, only a narrow app release pinning the wider attestation.
        bundle = run(self.DEV)
        self.assertEqual((bundle['target'], bundle['widen'], bundle['expectedAi']), (release, None, release['releaseId']))
        narrow = bundle['narrow']['expectedMeta']
        self.assertTrue(set(USED) | set(self.DEV.values()) <= set(narrow))
        old = att.normalized(json.loads(installed)['expectedMeta'])
        self.assertTrue(all(att.stamps(narrow[p]) == old[p] for p in USED))
        # The host check the app `config` run will face passes with the narrow attestation, not with the installed one.
        app = copy.deepcopy(state['current'])
        app['ai']['profiles'] = dict(self.DEV)
        self.assertEqual(host.attestation_problems(bundle['narrow'], app), [])
        self.assertIn('expectedMeta missing extract-hybrid-2', host.attestation_problems(json.loads(installed), app))
        # With a configuration change the AI is released too, and the attestation still covers both sets.
        changed = dict(config, runtime={'maxInflight': 5})
        bundle = run(self.DEV, changed)
        self.assertNotEqual(bundle['target']['releaseId'], release['releaseId'])
        self.assertTrue(set(USED) | set(self.DEV.values()) <= set(bundle['narrow']['expectedMeta']))
        # A profile the AI release does not list fails the plan, not the later app release.
        unlisted = dict(changed, profiles=[p for p in release['profiles'] if p != 'explanation-hybrid-3'])
        with self.assertRaises(ReleaseError):
            run(self.DEV, unlisted)

    def test_deploy_keeps_the_configured_profiles(self):
        state, ai_state, release, installed, sources = self.dev_world()
        bundle = ai_auto.plan(state, ai_state, release, None, installed, sources, {}, {}, 'deploy', '9' * 40, DIGEST, NOW,
                              None, self.DEV)
        self.assertTrue(set(self.DEV.values()) <= set(bundle['narrow']['expectedMeta']))

if __name__ == '__main__':
    unittest.main()
