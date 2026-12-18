"""Exercise the release scripts with a fake Docker CLI and no network access."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest


class ReleaseChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.files = [f"{name}.{suffix}" for suffix in ("tar", "image.txt")
                      for name in ("backend", "frontend", "projects")]
        for index, service in enumerate(("backend", "frontend", "projects"), 1):
            digest = "sha256:" + str(index) * 64
            manifest = json.dumps({"manifests": [{"digest": digest}]}).encode()
            with tarfile.open(self.root / f"{service}.tar", "w") as archive:
                info = tarfile.TarInfo("index.json")
                info.size = len(manifest)
                archive.addfile(info, io.BytesIO(manifest))
            (self.root / f"{service}.image.txt").write_bytes(b"image-id local:test\n")
        (self.root / "SHA256SUMS").write_text("".join(
            f"{hashlib.sha256((self.root/name).read_bytes()).hexdigest()}  {name}\n"
            for name in self.files), encoding="ascii")
        docker = self.root / "docker"
        docker.write_text("#!/bin/sh\ntouch docker-called\nexit 1\n")
        docker.chmod(0o700)

    def publish(self):
        script = Path(__file__).resolve().with_name("publish-docker-hub.sh")
        return subprocess.run(
            ["sh", str(script), ".", "example/app", "jenkins-1-" + "a"*40, "proof"],
            cwd=self.root, capture_output=True, text=True, timeout=15,
            env=dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                     DOCKERHUB_USERNAME="example", DOCKERHUB_TOKEN="unused",
                     COSIGN_PASSWORD="unused", COSIGN_PRIVATE_KEY="SHA256SUMS",
                     COSIGN_PUBLIC_KEY="SHA256SUMS"))

    def rejected(self, message):
        result = self.publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertFalse((self.root / "docker-called").exists())
        self.assertFalse((self.root / "proof").exists())

    def test_legacy_bundle_is_not_publishable(self):
        for name in ("projects.tar", "projects.image.txt"):
            (self.root / name).unlink()
        self.rejected("Incomplete release")

    def test_empty_metadata_blocks_release(self):
        (self.root / "frontend.image.txt").write_bytes(b"")
        self.rejected("Incomplete release")

    def test_tampered_archive_blocks_release(self):
        (self.root / "backend.tar").write_bytes(b"changed")
        self.rejected("checksum mismatch")

    @unittest.skipUnless(os.name == "posix", "Requires the Linux Jenkins shell")
    def test_simulated_push_uses_distinct_tags_and_verifies_each_digest(self):
        (self.root / "docker").write_text("""#!/bin/sh
echo "$*" >> calls
case "$1 $2" in
  "image inspect") echo image-id ;;
  "image push")
    case "$3" in
      *:organisations-*) n=1 ;;
      *:frontend-*) n=2 ;;
      *:projects-*) n=3 ;;
      *) exit 2 ;;
    esac
    digest=$(printf %064d 0 | tr 0 "$n")
    echo "${3#*:}: digest: sha256:$digest size: 123"
    ;;
  "run --rm") echo '[]' ;;
esac
""")
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        images = (self.root / "proof/images.tsv").read_text().splitlines()
        self.assertEqual(len(images), 3)
        for i, component in enumerate(("organisations", "frontend", "projects"), 1):
            self.assertIn(f"image push docker.io/example/app:{component}-jenkins-1-" + "a"*40, calls)
            digest = "docker.io/example/app@sha256:" + str(i)*64
            self.assertTrue(images[i-1].endswith("\t" + digest))
            for action in ("sign", "verify"):
                self.assertTrue(any(f" {action} --key " in call and call.endswith(digest) for call in calls))
