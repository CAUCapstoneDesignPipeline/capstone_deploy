import unittest
from pathlib import Path
from unittest.mock import patch

import caller
import publish_image


def env(repo, **extra):
    number, component, branch = caller.CALLERS[repo]
    registry = publish_image.REGISTRY[component][0]
    ref = 'refs/heads/' + branch
    value = {'GITHUB_REPOSITORY': repo, 'GITHUB_REPOSITORY_ID': number, 'GITHUB_REPOSITORY_OWNER_ID': caller.OWNER,
             'GITHUB_REF': ref, 'GITHUB_EVENT_NAME': 'workflow_dispatch', 'COMPONENT': component,
             'GITHUB_WORKFLOW_REF': repo + '/.github/workflows/release.yml@' + ref,
             'GCP_IMAGE_PUBLISH_ENABLED': 'true', 'GITHUB_SHA': 'a' * 40, 'GCP_PROJECT_ID': 'capsnote',
             'GCP_PROJECT_NUMBER': '169516793433', 'GCP_REGION': 'asia-northeast3', 'AR_REPOSITORY': registry,
             'GCP_WIF_PROVIDER': 'projects/169516793433/locations/global/workloadIdentityPools/capsnote-github/providers/github',
             'GCP_IMAGE_SERVICE_ACCOUNT': 'capsnote-prod-publish-be@capsnote.iam.gserviceaccount.com'}
    value.update(extra)
    return value


class PublicationTest(unittest.TestCase):
    def test_each_repository_publishes_only_its_own_image(self):
        with patch.object(caller, 'on_branch', return_value=True):
            for repo, (_, component, _) in caller.CALLERS.items():
                registry, package = publish_image.REGISTRY[component]
                config = publish_image.configuration(env(repo))
                self.assertEqual(config['tag'], 'asia-northeast3-docker.pkg.dev/capsnote/%s/%s:sha-%s' % (registry, package, 'a' * 40))
                self.assertEqual(config['source'], 'https://github.com/' + repo)
                tag = 'refs/tags/v1'
                publish_image.configuration(env(repo, GITHUB_EVENT_NAME='release', GITHUB_REF=tag,
                                                GITHUB_WORKFLOW_REF=repo + '/.github/workflows/release.yml@' + tag))
                for key, value in [('GITHUB_REF', 'refs/heads/other'), ('AR_REPOSITORY', 'capstone-x'), ('GITHUB_EVENT_NAME', 'push'),
                                   ('GITHUB_REPOSITORY_ID', '1'), ('COMPONENT', 'x'), ('GCP_IMAGE_PUBLISH_ENABLED', 'false'),
                                   ('GITHUB_WORKFLOW_REF', repo + '/.github/workflows/ci.yml@refs/heads/main'),
                                   ('GITHUB_SHA', 'main'), ('GCP_REGION', 'us-central1'), ('GCP_PROJECT_NUMBER', 'x')]:
                    with self.subTest(repo=repo, key=key), self.assertRaises(ValueError):
                        publish_image.configuration(env(repo, **{key: value}))

    def test_commit_outside_the_deploy_branch_is_refused(self):
        repo = 'CAUCapstoneDesignPipeline/capstone_code_BE'
        with patch.object(caller, 'on_branch', return_value=False), self.assertRaises(ValueError):
            publish_image.configuration(env(repo))

    def test_metadata_requires_the_released_source_and_a_non_root_user(self):
        repo = 'CAUCapstoneDesignPipeline/capstone_code_FE'
        with patch.object(caller, 'on_branch', return_value=True):
            config = publish_image.configuration(env(repo))
        digest = 'sha256:' + '1' * 64
        image = {'Architecture': 'amd64', 'Os': 'linux', 'Config': {'User': '10001:10001', 'Labels': {
            'org.opencontainers.image.revision': 'a' * 40, 'org.opencontainers.image.source': 'https://github.com/' + repo}}}
        self.assertEqual(publish_image.metadata(config, digest, [image])['image'], config['image'] + '@' + digest)
        for change in ({'Architecture': 'arm64'}, {'Config': dict(image['Config'], User='root')},
                       {'Config': dict(image['Config'], Labels={})}):
            with self.assertRaises(ValueError):
                publish_image.metadata(config, digest, [dict(image, **change)])


class BranchTest(unittest.TestCase):
    def test_on_branch_uses_git_ancestry(self):
        with patch.object(caller.subprocess, 'run') as run:
            run.return_value.returncode = 0
            self.assertTrue(caller.on_branch(Path('source'), 'a' * 40, 'main'))
            self.assertEqual(run.call_args[0][0][-3:], ['--is-ancestor', 'a' * 40, 'refs/remotes/origin/main'])
            run.return_value.returncode = 1
            self.assertFalse(caller.on_branch(Path('source'), 'a' * 40, 'main'))
