"""Compile the actual native admission/activation statements with inert API shims.

This inspects the request passed to ActivateAudioInterfaceAsync, not source tokens
or a separately reimplemented selector. Windows routing, ABI and audio are NOT
exercised. A host C++17 compiler is required for these checks (no silent skip).
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def production_boundary(source):
    """Keep production statement order and reject missing/ambiguous anchors."""
    def region(start, end):
        if source.count(start) != 1 or source.count(end) != 1:
            raise ValueError('Production boundary anchors changed; inspect the fixture.')
        return source[source.index(start):source.index(end)]

    return '\n'.join([
        region('struct Handle {', 'class Completion final'),
        region('static std::uint64_t number(', 'static bool write_bytes('),
        region('static int capture(', '    HANDLE activationWaits[]'),
        '    return 0;\n}\n',
    ])


class NativeActivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = shutil.which(os.environ.get('CXX', 'cl' if os.name == 'nt' else 'g++'))
        if cls.compiler is None:
            raise RuntimeError('A host C++17 compiler is required for inert activation checks.')
        cls.source = (ROOT / 'native/capture.cpp').read_text()
        cls.fixture = (ROOT / 'native/tests/activation_fixture.cpp').read_text()
        if cls.fixture.count('// INSERT_PRODUCTION_SOURCE') != 1:
            raise ValueError('Ambiguous fixture insertion point.')

    def execute_boundary(self, source):
        assert self.compiler is not None
        boundary = production_boundary(source)
        translation = self.fixture.replace('// INSERT_PRODUCTION_SOURCE', boundary)
        # Respect the configured scratch root; never retain audio or launch native capture.
        with tempfile.TemporaryDirectory(prefix='captions-inert-', dir=os.environ.get('TMPDIR')) as directory:
            cpp = Path(directory) / 'activation.cpp'
            exe = Path(directory) / ('activation.exe' if os.name == 'nt' else 'activation')
            cpp.write_text(translation)
            if Path(self.compiler).stem.lower() == 'cl':
                command = [self.compiler, '/nologo', '/std:c++17', '/W4', '/WX', '/EHsc',
                           '/I' + str(ROOT / 'native'), str(cpp), '/Fe:' + str(exe),
                           '/Fo:' + str(Path(directory) / 'activation.obj')]
            else:
                command = [self.compiler, '-std=c++17', '-Wall', '-Wextra', '-Werror',
                           '-I', str(ROOT / 'native'), str(cpp), '-o', str(exe)]
            build = subprocess.run(command, cwd=directory,
                                   capture_output=True, text=True, timeout=30)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=5)
        return result

    def test_selected_identity_and_include_mode_reach_actual_activation_call(self):
        result = self.execute_boundary(self.source)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('9 rejected sources made zero calls', result.stdout)
        print(result.stdout.strip())
        print('Production capture.cpp SHA256:', hashlib.sha256(self.source.encode()).hexdigest())

    def test_wrong_worker_target_mutation_is_rejected(self):
        self.assertEqual(self.source.count('TargetProcessId = pid;'), 1)
        mutant = self.source.replace('TargetProcessId = pid;',
                                     'TargetProcessId = static_cast<DWORD>(parent64);')
        result = self.execute_boundary(mutant)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('selected PID did not reach activation', result.stdout)
        print('PASS: wrong-worker-target mutation rejected at activation')

    def test_exclude_tree_mutation_is_rejected(self):
        original = 'ProcessLoopbackMode = PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE;'
        self.assertEqual(self.source.count(original), 1)
        mutant = self.source.replace(original,
            'ProcessLoopbackMode = PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE;')
        result = self.execute_boundary(mutant)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('activation mode was not include-only', result.stdout)
        print('PASS: exclude-tree mutation rejected at activation')

    def test_identity_guard_bypass_mutation_is_rejected(self):
        original = '!captions::same_source({pid, number(argv[2])}, {pid, created(target.value)}, GetCurrentProcessId())'
        self.assertEqual(self.source.count(original), 1)
        # Keep the shim call evaluated so -Werror does not turn the mutation into
        # an unused-function compile failure rather than a behavioral rejection.
        result = self.execute_boundary(self.source.replace(original,
            '(static_cast<void>(GetCurrentProcessId()), false)'))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('rejected source reached activation', result.stdout)
        print('PASS: bypassed-identity-guard mutation rejected for activating a rejected source')
