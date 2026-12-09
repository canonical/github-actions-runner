#!/usr/bin/env python3
"""Exercise the patch-selection step with real git patches."""

import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github/workflows/build.yml"
RUNNER_VERSION = (REPO / "src/runnerversion").read_text().strip()
MAIN_RELEASE_VERSION_PLACEHOLDER = "<Update to ./src/runnerversion when creating release>"


def extract_step_script(workflow, step_name):
    """Extract a named inline script from this workflow's step layout."""
    content = workflow.read_text()
    step = content.split(f"    - name: {step_name}\n", 1)[1]
    step = step.split("\n    - ", 1)[0]
    script = step.split("      run: |\n", 1)[1]
    return textwrap.dedent(script)


class PatchSelectionTest(unittest.TestCase):
    def run_step(self, release_version, runner_version=RUNNER_VERSION, ref="refs/pull/306/merge",
                 base_ref="fix/release-source", patch_tag="arm", patch_exists=True):
        script = extract_step_script(WORKFLOW, "Apply patches")
        script = script.replace("${{ matrix.patch_tag || 'riscv64' }}", patch_tag)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src").mkdir()
            (root / "patches").mkdir()
            if release_version is not None:
                (root / "releaseVersion").write_text(release_version + "\n")
            if runner_version is not None:
                (root / "src/runnerversion").write_text(runner_version + "\n")
            (root / "choice.txt").write_text("base\n")
            if patch_exists:
                for prefix, result in (("runner-main-sdk8", "main"), ("runner-sdk8", "release")):
                    patch = "--- a/choice.txt\n+++ b/choice.txt\n@@ -1 +1 @@\n-base\n+" + result + "\n"
                    (root / "patches" / f"{prefix}-{patch_tag}.patch").write_text(patch)
            env = dict(os.environ, GITHUB_REF=ref, GITHUB_BASE_REF=base_ref)
            result = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=root, env=env,
                                    text=True, capture_output=True)
            return result, (root / "choice.txt").read_text()

    def test_patch_selection(self):
        # (case, input overrides, expected patch); None means failure with no changes.
        cases = (
            ("main push", {"release_version": MAIN_RELEASE_VERSION_PLACEHOLDER, "ref": "refs/heads/main",
                           "base_ref": "", "patch_tag": "ppc64le"}, "main"),
            ("main source on release PR", {"release_version": MAIN_RELEASE_VERSION_PLACEHOLDER,
                                           "base_ref": "releases/example"}, "main"),
            ("release push", {"release_version": RUNNER_VERSION, "ref": "refs/heads/releases/example",
                              "base_ref": "", "patch_tag": "riscv64"}, "release"),
            ("stacked release PR", {"release_version": RUNNER_VERSION}, "release"),
            ("release source on main PR", {"release_version": RUNNER_VERSION, "base_ref": "main",
                                           "patch_tag": "s390x"}, "release"),
            ("mismatched versions", {"release_version": RUNNER_VERSION,
                                     "runner_version": RUNNER_VERSION + "-mismatch"}, None),
            ("empty versions", {"release_version": "", "runner_version": ""}, None),
            ("missing releaseVersion", {"release_version": None}, None),
            ("missing runnerversion", {"release_version": RUNNER_VERSION, "runner_version": None}, None),
            ("missing patch", {"release_version": RUNNER_VERSION, "patch_exists": False}, None),
        )
        for name, inputs, expected in cases:
            with self.subTest(case=name):
                result, choice = self.run_step(**inputs)
                if expected is None:
                    self.assertNotEqual(result.returncode, 0)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(choice, (expected or "base") + "\n")


if __name__ == "__main__":
    unittest.main()
