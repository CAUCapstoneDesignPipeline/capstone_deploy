#!/usr/bin/env python3
"""Every third-party action is pinned to a full commit; the release workflow keeps its trust boundaries."""
from pathlib import Path
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2] / '.github'
PINNED = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[a-f0-9]{40}')


def steps(document):
    if 'jobs' in document:
        for job in document['jobs'].values():
            yield from job.get('steps', [])
    else:
        yield from document['runs']['steps']


def main():
    problems = []
    files = sorted(ROOT.glob('workflows/*.yml')) + sorted(ROOT.glob('actions/*/action.yml'))
    for path in files:
        for step in steps(yaml.safe_load(path.read_text())):
            uses = step.get('uses')
            if uses and not uses.startswith('./') and not PINNED.fullmatch(uses):
                problems.append('%s: unpinned action %s' % (path.name, uses))
    release = yaml.safe_load((ROOT / 'workflows/release.yml').read_text())
    for name, job in release['jobs'].items():
        token = job.get('permissions', {}).get('id-token') == 'write'
        if token and name != 'tool' and job.get('environment') not in ('image-publish', 'production', 'ai-production'):
            problems.append('release.yml: %s requests an identity token outside a protected environment' % name)
        if name == 'ai-schema' and (token or 'environment' in job):
            problems.append('release.yml: ai-schema runs AI code and must stay without credentials')
    if problems:
        sys.exit('\n'.join(problems))
    print('%d workflow files checked' % len(files))


if __name__ == '__main__':
    main()
