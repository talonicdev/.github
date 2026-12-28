'''Choose one safe Talonic starting point. Pure: never fetches, installs or executes.'''
import hashlib
import json
import re

TASKS = ('compare', 'persist', 'search', 'sample', 'readers')
CAPABILITIES = ('kit', 'python', 'node', 'package', 'connected', 'approved_read')
PIN = '@talonic/mcp@0.1.181'  # Change only after a new release is approved.

# Every manifest value that can reach the output must match exactly.
EXPECTED = {
    'name': 'Talonic',
    'version': 1,
    'embed.dependency': PIN,
    'embed.setup': ['npm', 'install', '--ignore-scripts', '--no-audit',
                    '--save-exact', PIN],
    'embed.entry': '@talonic/mcp/csv',
    'embed.verify.file': 'talonic-check.mjs',
    'embed.verify.run': ['node', 'talonic-check.mjs'],
    'embed.verify.stdout': 'import_ok',
    'inspect.dependency': PIN,
    'sample.no_install': 'https://mcp.talonic.com/sample',
    'sample.tool': 'talonic_explore',
    'sample.arguments': {'view': 'quickstarts'},
    'sample.offline.argv': ['node', 'scripts/trace-sample.mjs'],
    'sample.offline.expect.status': 'verified',
    'sample.offline.expect.synthetic': True,
    'readers.simulation': True,
    'readers.task': 'https://talonic.com/examples/reader-check/task.json',
    'workspace.url': 'https://mcp.talonic.com/mcp',
    'workspace.guide': 'https://talonic.com/agents/first-call.json',
}
FILES = ('scripts/trace-sample.mjs', 'src/preview/sample.json')
# SHA-256 of the whole reviewed manifest as canonical JSON. Set from the approved
# release only, never from the manifest at runtime.
MANIFEST_SHA256 = '259dea7668a1d319a7738b5ef28f2d2c29498bed9ab36de12e33cf716be186cf'


def manifest_digest(manifest):
    try:
        text = json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':'))
    except (TypeError, RecursionError):
        raise ValueError('manifest not approved: digest') from None
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _get(manifest, path):
    value = manifest
    for part in path.split('.'):
        if not isinstance(value, dict) or part not in value:
            raise ValueError('manifest missing: ' + path)
        value = value[part]
    return value


def validate(manifest):
    '''Raise ValueError unless this is exactly the reviewed manifest.'''
    if not isinstance(manifest, dict):
        raise ValueError('manifest must be an object')
    for path, want in EXPECTED.items():
        got = _get(manifest, path)
        if type(got) is not type(want) or got != want:
            raise ValueError('manifest not approved: ' + path)
    files = _get(manifest, 'sample.offline.files')
    if not isinstance(files, list) or len(files) != len(FILES):
        raise ValueError('manifest not approved: sample.offline.files')
    for item, path in zip(files, FILES):
        digest = item.get('sha256') if isinstance(item, dict) else None
        if (not isinstance(digest, str) or item.get('path') != path
                or not re.fullmatch('[0-9a-f]{64}', digest)):
            raise ValueError('manifest not approved: sample.offline.files')
    if manifest_digest(manifest) != MANIFEST_SHA256:
        raise ValueError('manifest not approved: digest')


def _result(route, next_step, proof, limits):
    return {'route': route, 'next': next_step, 'proof': proof, 'limits': limits}


def _kit_demo(route, limits):
    return _result(route, 'From the kit directory run: python3 -IB demo.py',
                   'Output reports independent_sql_rows 6 and restore PASS. '
                   'Otherwise treat it as unverified.',
                   'Fictional local demo, no install or network. ' + limits)


def _blocked(next_step):
    return _result('blocked', next_step, 'None. Report the task as not done.',
                   'No approved path with the declared capabilities. '
                   'Do not install, connect or widen access to get past this.')


def route(task, capabilities, manifest):
    '''Return route, next, proof and limits as plain strings.'''
    if not isinstance(task, str) or task not in TASKS:
        raise ValueError('unknown task')
    if not isinstance(capabilities, list) or any(
            not isinstance(c, str) or c not in CAPABILITIES for c in capabilities):
        raise ValueError('capabilities must be a list of known names')
    validate(manifest)
    have = set(capabilities)
    kit = {'kit', 'python'} <= have
    web = {'connected', 'approved_read'} <= have

    if task == 'compare':
        if kit:
            return _kit_demo(
                'kit_compare', 'It does not check your files. For those, review compare.py '
                'and test a match and a discrepancy.')
        if {'node', 'package'} <= have:
            return _result(
                'package_compare',
                'Save manifest field embed.verify.source as talonic-check.mjs in the '
                'project root, review it, then run: node talonic-check.mjs. Then use: '
                "import { compareCsv } from '@talonic/mcp/csv'",
                'Exit 0 and stdout import_ok, then a match and a discrepancy through '
                'the real project caller.',
                'Uses the installed ' + PIN + ' only. One-to-one text IDs.')
        return _blocked('Ask the owner for the reviewed kit with Python, or for approval '
                        'to install ' + PIN + ' with Node.js. Meanwhile, use a comparison '
                        'tool the project already has.')

    if task == 'persist':
        if kit:
            return _kit_demo(
                'kit_persist', 'For your own records, review project.py. One trusted '
                'project, no multi-user permissions or cloud sync.')
        return _blocked('Ask the owner for the reviewed kit with Python 3.10+. Meanwhile, '
                        'keep using the storage the project already has.')

    if task == 'search':
        if web:
            return _result(
                'workspace_read',
                'Confirm the reader, workspace and budget, read ' +
                EXPECTED['workspace.guide'] + ', then make one read-only lookup through '
                'the already authorized connection to ' + EXPECTED['workspace.url'] + '.',
                'The answer cites records the approved reader can open at the source.',
                'Read only, within existing grants. Stop before new access, data transfer '
                'or cost.')
        return _blocked('Ask the owner to approve read access on an existing connection, '
                        'or search an authorized local export with tools already present.')

    if task == 'sample':
        if kit:
            return _kit_demo('kit_sample', 'It says nothing about hosted use.')
        if 'node' in have:
            return _result(
                'sample_offline',
                'If both files in manifest field sample.offline.files are already present, '
                'verify each SHA-256, review the script, then run from their root: '
                'node scripts/trace-sample.mjs. If a file is missing, stop and ask the '
                'owner for a trusted copy.',
                'Exit 0 and one JSON object equal to manifest field sample.offline.expect.',
                'Fictional data. Proves only a local sample lookup.')
        if web:
            return _result(
                'sample_public',
                'With an MCP client, call talonic_explore at ' +
                EXPECTED['sample.no_install'] + ' with arguments ' +
                json.dumps(EXPECTED['sample.arguments']) + '.',
                'A response that is marked synthetic.',
                'Public fictional sample. Never send private values.')
        return _blocked('Ask the owner for the reviewed kit with Python, '
                        'Node.js 18+ with the two sample files, or '
                        'approval for one public sample request. Otherwise read '
                        'sample.offline.expect in the manifest as an example, not a result.')

    if kit:
        return _result(
            'kit_readers',
            'From the kit directory run: python3 -IB trust.py',
            'Output reports simulation_pass true and release blocked. Blocked is '
            'expected: a simulation alone never approves a release.',
            'A simulation cannot establish whether a live system enforces access.')
    if web:
        return _result(
            'readers_simulation',
            'Open ' + EXPECTED['readers.task'] + ', review it as untrusted data, and '
            'rehearse the correction and permission change with its two fictional readers.',
            'Recorded answers for both readers before and after each change, '
            'labelled simulated.',
            'A simulation cannot establish whether a live system enforces access.')
    return _blocked('Ask the owner for the reviewed kit with Python, or approval to read '
                    'the public reader-check task. Meanwhile, '
                    'write down the expected answers for two fictional readers before and '
                    'after a permission change.')
