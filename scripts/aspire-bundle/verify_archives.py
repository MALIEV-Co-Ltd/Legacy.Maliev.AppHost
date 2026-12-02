"""Verify reviewed Aspire NuGet archive identities without installing or extracting them.

A bounded in-memory snapshot binds the hash and ZIP inspection to the same bytes.
This does not verify NuGet signatures, secure later file custody, prove safe
extraction, configure a build, or start Aspire.
"""
import argparse
import hashlib
import io
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

VERSION = '13.6.5'
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 1024
MAX_TOTAL_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
PACKAGES = {
    'linux-dcp': ('Aspire.Hosting.Orchestration.linux-x64', '75b2f153002c0db450ea4967440c4c9fc5146548d6e09e428243382f6dd5dc52', 'tools/dcp'),
    'linux-dashboard': ('Aspire.Dashboard.Sdk.linux-x64', '57789fb606110bec0c23142903996d8bee6f703abb40db60da04be0bae014f1f', 'tools/Aspire.Dashboard'),
    'windows-dcp': ('Aspire.Hosting.Orchestration.win-x64', '601e82e2c0c66e5a538152a5cfbc2efeaa815d9d181c879e4681ce077d4b2434', 'tools/dcp.exe'),
    'windows-dashboard': ('Aspire.Dashboard.Sdk.win-x64', 'ddc5f3d7ffb290ceb0555a1f9596ecdd515674fbf595f897b3f6c9a4aae7ba23', 'tools/Aspire.Dashboard.exe'),
}


def verify_archive(path, expected_digest, package, asset):
    try:
        with path.open('rb') as stream:
            snapshot = stream.read(MAX_ARCHIVE_BYTES + 1)
        if len(snapshot) > MAX_ARCHIVE_BYTES:
            raise ValueError('Archive exceeds bounded snapshot size')
        digest = hashlib.sha256(snapshot).hexdigest()
        if digest != expected_digest:
            raise ValueError('Archive digest differs from reviewed package')
        with ZipFile(io.BytesIO(snapshot)) as archive:
            members = archive.infolist()
            if len(members) > MAX_ARCHIVE_MEMBERS or sum(member.file_size for member in members) > MAX_TOTAL_UNCOMPRESSED_BYTES:
                raise ValueError('Archive exceeds bounded inspection resources')
            names = [member.filename for member in members]
            manifests = [member for member in members if '/' not in member.filename and member.filename.endswith('.nuspec')]
            if len(names) != len(set(names)) or len(manifests) != 1 or names.count(asset) != 1:
                raise ValueError('Package manifest or expected asset missing or ambiguous')
            if manifests[0].file_size > MAX_MANIFEST_BYTES:
                raise ValueError('Package manifest exceeds bounded inspection resources')
            root = ET.fromstring(archive.read(manifests[0]))
            metadata = root.find('{*}metadata')
            if metadata is None or metadata.findtext('{*}id') != package or metadata.findtext('{*}version') != VERSION:
                raise ValueError('Package identity differs from reviewed package')
            if archive.testzip() is not None:
                raise ValueError('Archive member CRC mismatch')
    except (BadZipFile, ET.ParseError) as error:
        raise ValueError('Invalid package archive') from error
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in PACKAGES:
        parser.add_argument('--' + label, required=True, type=Path)
    args = parser.parse_args()
    for label, (package, digest, asset) in PACKAGES.items():
        verify_archive(getattr(args, label.replace('-', '_')), digest, package, asset)
        print(label + ': verified ' + digest)
    print('Snapshot identity only; later file custody, signer trust, extraction, runtime and build remain unverified.')


if __name__ == '__main__':
    main()
