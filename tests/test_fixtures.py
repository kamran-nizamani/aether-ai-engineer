from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'evaluation'))
from audit import run
from evaluate import measure
from fixtures import validate_fixtures
from prepare import copy_package, prepare, validate_case
from selective import compare


class FixtureTest(unittest.TestCase):
    def test_invalid_snapshot_cannot_score_as_abstention(self):
        checks = (
            lambda root, rows, neg: measure(rows, root),
            lambda root, rows, neg: run(root, rows, neg),
            lambda root, rows, neg: compare(root, rows, neg),
        )
        with TemporaryDirectory() as temp:
            root = Path(temp)
            rows = [{'id': 'toy', 'issue': 'shipping price', 'expected_files': ['price.py']}]
            negatives = [{'id': 'unrelated', 'snapshot': 'toy', 'issue': 'largest planet'}]
            for check in checks:
                with self.assertRaisesRegex(ValueError, 'Missing or invalid snapshot'):
                    check(root, rows, negatives)
            source = root / 'toy'
            source.mkdir()
            for check in checks:
                with self.assertRaisesRegex(ValueError, 'No eligible Python sources'):
                    check(root, rows, negatives)
            hidden = source / '.git'
            hidden.mkdir()
            (hidden / 'price.py').touch()
            for check in checks:
                with self.assertRaisesRegex(ValueError, 'No eligible Python sources'):
                    check(root, rows, negatives)
            (source / 'other.py').touch()
            for check in checks:
                with self.assertRaisesRegex(ValueError, 'Missing expected source'):
                    check(root, rows, negatives)
            (source / 'price.py').write_text('def shipping_price(): return 1\n')
            self.assertEqual(compare(root, rows, negatives)['lexical']['false_reviews'], 0)
            self.assertTrue(compare(root, rows, negatives)['lexical']['positives'][0]['review'])
            with self.assertRaisesRegex(ValueError, 'Invalid relative path'):
                validate_fixtures(root, [{**rows[0], 'expected_files': ['../price.py']}])
            with self.assertRaisesRegex(ValueError, 'Missing or invalid snapshot'):
                run(root, rows, [{**negatives[0], 'snapshot': 'missing'}])

    def test_manifest_rejects_unsafe_or_unpinned_paths(self):
        base = {'id': 'toy', 'repo': 'example/source', 'revision': 'a' * 40, 'package': 'src/pkg'}
        validate_case(base)
        for key, value in [('id', '../toy'), ('repo', '../source'), ('repo', 'https://example.com'),
                           ('revision', 'main'), ('package', '/pkg'), ('package', 'src/../pkg'),
                           ('package', 'C:/pkg')]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_case({**base, key: value})

    def test_prepare_does_not_overwrite_existing_output(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            marker = root / 'keep'
            marker.write_text('keep')
            with self.assertRaisesRegex(ValueError, 'already exists'):
                prepare(root, [], [])
            self.assertEqual(marker.read_text(), 'keep')
            path = root / 'link'
            path.symlink_to(root / 'missing')
            with self.assertRaisesRegex(ValueError, 'Destination is a symlink'):
                prepare(path, [], [])

    def test_copy_uses_pinned_git_bytes_and_ignores_symlinks(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            pkg = root / 'repo' / 'src' / 'pkg'
            pkg.mkdir(parents=True)
            repo = root / 'repo'

            def git(*args):
                return subprocess.check_output(
                    ['git', '-c', 'core.hooksPath=/dev/null',
                     '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                     '-C', str(repo), *args], stderr=subprocess.STDOUT,
                ).decode().strip()

            git('init', '--quiet')
            (pkg / 'price.py').write_bytes(b'value = 1\n')
            (pkg / 'data.txt').write_text('ignored')
            (pkg / 'other.py').symlink_to('price.py')
            git('add', '.')
            git('commit', '-qm', 'synthetic fixture')
            revision = git('rev-parse', 'HEAD')
            (pkg / 'price.py').write_bytes(b'value = 2\n')
            git('commit', '-qam', 'change after pin')
            output = root / 'fixtures' / 'toy'
            output.parent.mkdir()
            case = {'id': 'toy', 'repo': 'example/source', 'revision': revision,
                    'package': 'src/pkg', 'expected_files': ['price.py']}
            copy_package(repo, case, output)
            self.assertEqual({path.name for path in output.iterdir()}, {'price.py'})
            self.assertEqual((output / 'price.py').read_bytes(), b'value = 1\n')
            validate_fixtures(output.parent, [case])
