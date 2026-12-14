#!/usr/bin/env python3
"""Retry a reduced build only for additional projects named by build diagnostics."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def missing(log, remaining):
    # Never run log text or resolve unpinned remotes. Choose only known manifest paths.
    matches = set()
    for line in log.splitlines():
        if not re.search('missing|not found|does not exist|no such|cannot|unknown|error|failed', line, re.I):
            continue
        for module in re.findall(r'undefined module "([\w.+-]+)"', line):
            for path in remaining:
                name = Path(path).name
                if path.startswith('external/') and (module == name or module.startswith(name + '-')):
                    matches.add(path)
        for name in re.findall(r'[\w.-]+(?:/[\w.+-]+)+', line):
            path = Path(name)
            for part in [path, *path.parents]:
                if str(part) in remaining:
                    matches.add(str(part))
                    break
    return sorted(matches)


def run(root, reports, comparison):
    remaining = set((reports / 'projects.txt').read_text().splitlines())
    remaining -= set((reports / 'native-projects.txt').read_text().splitlines())
    fallback = [
        ('test/', 'tools/', 'packages/', 'frameworks/', 'cts', 'device/generic/', 'device/sample'),
        ('external/',),
    ]
    for attempt in range(12):
        disk = shutil.disk_usage(root).free // (1024 ** 2)
        print(f'::notice::Soong attempt {attempt + 1}: {disk} MiB free', flush=True)
        if disk < 6144:
            sys.exit('error: low space before build')
        dest = comparison.with_name(f'pass-{attempt}')
        proc = subprocess.Popen([HERE / 'build-platform.sh', root, dest], stdout=subprocess.PIPE,
                                text=True, errors='replace', stderr=subprocess.STDOUT)
        errors = []
        for line in proc.stdout:
            print(line, end='', flush=True)
            if re.search('error|missing|no such|panic|cannot be nil|does not exist|not found', line, re.I):
                errors.append(line)
        if proc.wait() == 0:
            dest.rename(comparison)
            return
        extra = missing(''.join(errors), remaining)
        # A file absent from an already selected toolchain cannot be supplied
        # by syncing unrelated applications or test suites.
        if any('module source path "prebuilts/clang/' in e for e in errors):
            sys.exit(proc.returncode)
        # Some Go plugins and defaults have no project path in diagnostics.
        # Expand only for unresolved Soong graph inputs, never compiler/ABI failures.
        graph_missing = any(re.search(r'unrecognized module type|undefined module|missing dependencies|'
                                      r'unknown module|does not exist|module .* not found|rule_builder paths cannot be nil', e)
                            for e in errors)
        if not extra and graph_missing and fallback and disk > 30000:
            group = fallback.pop(0)
            extra = sorted(path for path in remaining if path.startswith(group)
                           and not path.startswith(('external/chromium-webview', 'external/linux-firmware',
                                                    'external/noto-fonts', 'test/mlts/models')))
        elif len(extra) > 25:
            sys.exit(proc.returncode)
        if extra and any('cannot be nil' in e for e in errors):
            for e in [e for e in errors if 'panic' in e.lower()][:2]:
                print('::notice::' + e[:220], flush=True)
        if not extra or attempt == 11:
            sys.exit(proc.returncode)
        print('::notice::Adding pinned inputs: ' + ', '.join(extra), flush=True)
        with (reports / 'extra-projects.txt').open('a') as log:
            print(*extra, sep='\n', file=log)
        subprocess.run(['repo', 'sync', '-c', '--no-tags', '--no-clone-bundle', '--fail-fast',
                        '-j4', '--retry-fetches=2', *extra], cwd=root, check=True)
        remaining.difference_update(extra)


if __name__ == '__main__':
    run(*map(Path, sys.argv[1:]))
