#!/usr/bin/env python3
"""Exercise the patch-selection step with real git patches."""

import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / "workflows/build.yml"


class PatchSelectionTest(unittest.TestCase):
    def run_step(self, release_version, runner_version, ref, base_ref, runtime="linux-arm", patch_tag="arm", omit_patch=False):
        workflow = WORKFLOW.read_text()
        step = workflow.split("    - name: Apply patches\n", 1)[1]
        script = step.split("      run: |\n", 1)[1].split("\n    - name:", 1)[0]
        script = textwrap.dedent(script)
        script = script.replace("${{ matrix.runtime }}", runtime)
        script = script.replace("${{ matrix.patch_tag || 'riscv64' }}", patch_tag)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src").mkdir()
            (root / "patches").mkdir()
            if release_version is not None:
                (root / "releaseVersion").write_text(release_version)
            if runner_version is not None:
                (root / "src/runnerversion").write_text(runner_version)
            (root / "choice.txt").write_text("base\n")
            for prefix, result in (("runner-main-sdk8", "main"), ("runner-sdk8", "release")):
                patch = "--- a/choice.txt\n+++ b/choice.txt\n@@ -1 +1 @@\n-base\n+" + result + "\n"
                if not omit_patch:
                    (root / "patches" / f"{prefix}-{patch_tag}.patch").write_text(patch)
            env = dict(os.environ, GITHUB_REF=ref, GITHUB_BASE_REF=base_ref)
            result = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=root, env=env,
                                    text=True, capture_output=True)
            return result, (root / "choice.txt").read_text()

    def test_release_source_on_stacked_pr_uses_release_patch(self):
        result, choice = self.run_step("2.338.2\n", "2.338.2\n", "refs/pull/306/merge", "fix/release-source")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(choice, "release\n")

    def test_patch_family_follows_source_not_ref(self):
        contexts = [("refs/heads/main", ""), ("refs/heads/releases/v2.338.2", ""),
                    ("refs/pull/1/merge", "main"), ("refs/pull/2/merge", "fix/release-source")]
        runtimes = [("linux-arm", "arm"), ("linux-ppc64le", "ppc64le"),
                    ("linux-s390x", "s390x"), ("linux-riscv64", "riscv64")]
        for release_version, runner_version, expected in (
            ("<Update to ./src/runnerversion when creating release>\n", "2.338.0\n", "main\n"),
            ("2.338.2\n", "2.338.2\n", "release\n"),
        ):
            for ref, base in contexts:
                for runtime, tag in runtimes:
                    with self.subTest(expected=expected, ref=ref, base=base, runtime=runtime):
                        result, choice = self.run_step(release_version, runner_version, ref, base, runtime, tag)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(choice, expected)

    def test_invalid_or_missing_metadata_fails_without_applying_patch(self):
        for release_version, runner_version in (("2.338.2\n", "2.338.3\n"), ("\n", "\n"),
                                                (None, "2.338.2\n"), ("2.338.2\n", None)):
            with self.subTest(release_version=release_version, runner_version=runner_version):
                result, choice = self.run_step(release_version, runner_version, "refs/pull/1/merge", "main")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(choice, "base\n")

    def test_patch_failure_propagates(self):
        result, choice = self.run_step("2.338.2\n", "2.338.2\n", "refs/heads/releases/v2.338.2", "", omit_patch=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(choice, "base\n")


if __name__ == "__main__":
    unittest.main()
