import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

import verify_archives


class ArchiveValidationTests(unittest.TestCase):
    def make_archive(self, root, *, package='Aspire.Hosting.Orchestration.linux-x64', version='13.6.5', entry='tools/dcp'):
        path = root / 'package.nupkg'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr(package + '.nuspec', '<package><metadata><id>' + package + '</id><version>' + version + '</version></metadata></package>')
            archive.writestr(entry, b'synthetic executable; never run')
        return path, hashlib.sha256(path.read_bytes()).hexdigest()

    def test_intact_expected_archive_is_accepted_without_extraction(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive, digest = self.make_archive(root)
            validator = getattr(verify_archives, 'verify_archive', None)
            self.assertTrue(callable(validator), 'archive verifier is required')
            validator(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')
            self.assertEqual({p.name for p in root.iterdir()}, {'package.nupkg'})

    def test_wrong_archive_digest_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive, _ = self.make_archive(Path(directory))
            with self.assertRaises(ValueError):
                verify_archives.verify_archive(archive, '0' * 64, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')

    def test_wrong_manifest_or_missing_asset_is_rejected(self):
        for kwargs in ({'version': '13.6.4'}, {'package': 'Other.Package'}, {'entry': 'tools/unrelated'}):
            with self.subTest(kwargs=kwargs), tempfile.TemporaryDirectory() as directory:
                archive, digest = self.make_archive(Path(directory), **kwargs)
                with self.assertRaises(ValueError):
                    verify_archives.verify_archive(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')


if __name__ == '__main__':
    unittest.main()
