"""Who may start a release: the three product repositories, through their own release.yml.

A published GitHub Release (tag v*) deploys the tagged commit, which must belong to the repository's deploy
branch. A manual dispatch on the deploy branch may also change configuration, apply a reviewed manifest or
roll back. Workload identity federation enforces the same claims independently; this is the early, readable check.
"""
import subprocess

from contract import DIGEST, SHA, match, require

OWNER = '324880339'
TOOL_REPOSITORY = 'CAUCapstoneDesignPipeline/capstone_deploy'
# repository -> (numeric id, component, deploy branch)
CALLERS = {'CAUCapstoneDesignPipeline/capstone_code_BE': ('1397266620', 'be', 'main'),
           'CAUCapstoneDesignPipeline/capstone_code_FE': ('1397258129', 'web', 'main'),
           'CAUCapstoneDesignPipeline/capstone_code_AI': ('1397258740', 'ai', 'develop')}
WORKFLOW = '/.github/workflows/release.yml@'
TAG = r'refs/tags/v[0-9A-Za-z][0-9A-Za-z._-]{0,62}'
OPERATIONS = {'be': ('deploy', 'config', 'rollback', 'manifest'), 'web': ('deploy', 'config', 'rollback', 'manifest'),
              'ai': ('deploy', 'config', 'rollback')}


def caller(env):
    """(component, deploy branch) of an approved repository running its release workflow on an allowed ref."""
    repo = env.get('GITHUB_REPOSITORY')
    require(repo in CALLERS, 'Unapproved caller')
    number, component, branch = CALLERS[repo]
    require(env.get('GITHUB_REPOSITORY_ID') == number and env.get('GITHUB_REPOSITORY_OWNER_ID') == OWNER,
            'Wrong numeric identity')
    ref, event = env.get('GITHUB_REF'), env.get('GITHUB_EVENT_NAME')
    require((event == 'release' and match(TAG, ref)) or (event == 'workflow_dispatch' and ref == 'refs/heads/' + branch),
            'Published release tag or deploy-branch dispatch only')
    require(env.get('GITHUB_WORKFLOW_REF') == repo + WORKFLOW + ref, 'Wrong caller workflow')
    require(env.get('COMPONENT') == component, 'Caller may only select its own component')
    return component, branch


def on_branch(source, sha, branch):
    """True when sha is the deploy branch tip or one of its ancestors in a full checkout of the caller."""
    require(match(SHA, sha), 'Invalid source SHA')
    result = subprocess.run(['git', '-C', str(source), 'merge-base', '--is-ancestor', sha, 'refs/remotes/origin/' + branch],
                            capture_output=True)
    return result.returncode == 0


def identity(env, root):
    """(component, operation) for a release job; root is the checkout of this tool."""
    component, branch = caller(env)
    require(env.get('GCP_DEPLOY_ENABLED') == 'true', 'Deployment disabled')
    operation = env.get('OPERATION')
    require(operation in OPERATIONS[component], 'Invalid operation')
    require(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' or operation == 'deploy', 'A published release only deploys')
    require(match(SHA, env.get('DEPLOY_TOOL_SHA')), 'Immutable tool required')
    actual = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    require(actual == env['DEPLOY_TOOL_SHA'], 'Tool checkout mismatch')
    if operation == 'deploy':
        require(match(SHA, env.get('SOURCE_SHA')) and env.get('SOURCE_SHA') == env.get('GITHUB_SHA'), 'Deploy only the released commit')
        require(match(DIGEST, env.get('IMAGE_DIGEST')), 'Immutable digest required')
        require(on_branch(root / 'source', env['SOURCE_SHA'], branch), 'Released commit is not on the deploy branch')
    return component, operation
