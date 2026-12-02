import hashlib
import subprocess
import sys
import warnings
import tempfile
import unittest
from unittest.mock import patch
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

    def test_file_mutated_after_read_cannot_change_verified_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive, digest = self.make_archive(root)
            replacement_dir = root / 'replacement'
            replacement_dir.mkdir()
            replacement, _ = self.make_archive(replacement_dir, version='13.6.4')
            replacement_bytes = replacement.read_bytes()
            original_zip = zipfile.ZipFile

            def replace_before_inspection(source, *args, **kwargs):
                archive.write_bytes(replacement_bytes)
                return original_zip(source, *args, **kwargs)

            with patch.object(verify_archives, 'ZipFile', side_effect=replace_before_inspection):
                result = verify_archives.verify_archive(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')
            self.assertEqual(result, digest)
            self.assertEqual(archive.read_bytes(), replacement_bytes)

    def test_oversized_archive_is_rejected_before_unbounded_read(self):
        with tempfile.TemporaryDirectory() as directory:
            archive, digest = self.make_archive(Path(directory))
            with patch.object(verify_archives, 'MAX_ARCHIVE_BYTES', 128, create=True):
                with self.assertRaises(ValueError):
                    verify_archives.verify_archive(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')

    def test_cli_rejects_unreviewed_archive_even_when_all_paths_exist(self):
        with tempfile.TemporaryDirectory() as directory:
            archive, _ = self.make_archive(Path(directory))
            script = Path(verify_archives.__file__)
            result = subprocess.run([sys.executable, '-B', str(script), '--linux-dcp', str(archive),
                '--linux-dashboard', str(archive), '--windows-dcp', str(archive), '--windows-dashboard', str(archive)],
                capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('verified ', result.stdout)

    def test_corrupted_member_crc_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive, _ = self.make_archive(Path(directory))
            contents = archive.read_bytes()
            original = b'synthetic executable; never run'
            self.assertEqual(contents.count(original), 1)
            contents = contents.replace(original, b'synthetic executable; never RuN')
            archive.write_bytes(contents)
            digest = hashlib.sha256(contents).hexdigest()
            with self.assertRaises(ValueError):
                verify_archives.verify_archive(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')

    def test_duplicate_asset_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive, _ = self.make_archive(Path(directory))
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', UserWarning)
                with zipfile.ZipFile(archive, 'a') as package:
                    package.writestr('tools/dcp', b'other synthetic executable')
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                verify_archives.verify_archive(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')

    def test_archive_with_excessive_total_expansion_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive, digest = self.make_archive(Path(directory))
            with patch.object(verify_archives, 'MAX_TOTAL_UNCOMPRESSED_BYTES', 1, create=True):
                with self.assertRaises(ValueError):
                    verify_archives.verify_archive(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')

    def test_archive_with_oversized_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive, digest = self.make_archive(Path(directory))
            with patch.object(verify_archives, 'MAX_MANIFEST_BYTES', 1, create=True):
                with self.assertRaises(ValueError):
                    verify_archives.verify_archive(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')

    def test_archive_with_excessive_members_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive, digest = self.make_archive(Path(directory))
            with patch.object(verify_archives, 'MAX_ARCHIVE_MEMBERS', 1, create=True):
                with self.assertRaises(ValueError):
                    verify_archives.verify_archive(archive, digest, 'Aspire.Hosting.Orchestration.linux-x64', 'tools/dcp')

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
