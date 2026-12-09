#!/usr/bin/env python3
"""Exercise the patch-selection step from the actual workflow."""

import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / "workflows/build.yml"


class PatchSelectionTest(unittest.TestCase):
    def run_step(self, marker, ref, base_ref, git_status=0):
        workflow = WORKFLOW.read_text()
        step = workflow.split("    - name: Apply patches\n", 1)[1]
        script = step.split("      run: |\n", 1)[1].split("\n    - name:", 1)[0]
        script = textwrap.dedent(script).replace("${{ matrix.patch_tag || 'riscv64' }}", "arm")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".github").mkdir()
            if marker is not None:
                (root / ".github/patch-source").write_text(marker)
            git = root / "git"
            git.write_text(f'#!/bin/bash\nprintf "%s\\n" "$*"\nexit {git_status}\n')
            git.chmod(0o755)
            env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}",
                       GITHUB_REF=ref, GITHUB_BASE_REF=base_ref)
            return subprocess.run(["bash", "-e", "-c", script], cwd=root, env=env,
                                  text=True, capture_output=True)

    def test_release_source_uses_release_patch_for_pr_and_push(self):
        for ref, base in [("refs/pull/306/merge", "fix/release-source"),
                          ("refs/pull/1/merge", "main"),
                          ("refs/heads/fix/release-source", ""),
                          ("refs/heads/releases/v2.338.2", "")]:
            with self.subTest(ref=ref):
                result = self.run_step("release\n", ref, base)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), "apply patches/runner-sdk8-arm.patch")

    def test_main_source_uses_main_patch_for_pr_and_push(self):
        for ref, base in [("refs/pull/1/merge", "main"), ("refs/heads/main", ""),
                          ("refs/pull/1/merge", "releases/v2.338.2")]:
            with self.subTest(ref=ref):
                result = self.run_step(None, ref, base)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), "apply patches/runner-main-sdk8-arm.patch")

    def test_invalid_marker_and_patch_failure_are_errors(self):
        for marker in ("invalid\n", ""):
            with self.subTest(marker=marker):
                result = self.run_step(marker, "refs/heads/main", "")
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("apply ", result.stdout)
        result = self.run_step("release\n", "refs/heads/main", "", git_status=1)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
