# Original source archive release

The source-code archive is generated from an exact commit with git archive.
It is distinct from offline geospatial data bundles, desktop installers, and
runtime build artifacts.

Git LFS objects are not downloaded during archive generation. The archive preserves
exactly the LFS pointer blobs tracked by the commit; the corresponding large binary
payloads remain separate external assets and are not represented as included data.

## Automated release contract

The workflow .github/workflows/source-archive-release.yml runs on the main
branch when the workflow is first merged, and can also be manually dispatched
from main. It:

1. Verifies the checked-out commit exactly matches GITHUB_SHA.
2. Fails closed if Git submodules are introduced without explicit archive logic.
3. Generates a deterministic gzip-compressed tar archive from the exact commit.
4. Writes a sorted list of all files actually present in the archive.
5. Writes a JSON manifest with repository, commit, ref, archive name, file count,
   source-date epoch, and SHA-256 values.
6. Verifies tar integrity, extracted file-list equality, and local SHA-256 values.
7. Publishes the archive, manifest, file list, and checksum sidecar as a
   GitHub prerelease tied to a commit-specific source tag.
8. Reads the published release back from GitHub, verifies that the source tag
   resolves to the exact commit, downloads the published archive and all sidecars,
   re-runs SHA-256 verification, safely extracts the remote archive, and compares
   its extracted file inventory with the published source-file manifest.

The workflow does not bundle external offline datasets or desktop installers.
Those remain separately versioned and checksum-verified release products.

## Local verification

For a published release, download the archive, SOURCE-FILES.txt,
SOURCE-ARCHIVE-MANIFEST.json, and SHA256SUMS.txt into one directory:

    sha256sum -c SHA256SUMS.txt
    tar -tzf <exact-archive-filename-from-manifest>.tar.gz

The manifest's commit identifies the exact source revision. Verify that revision
against the repository before using the archive as a reproducible build input.
