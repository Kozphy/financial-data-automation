"""Verify source distribution policy and interpreter-specific dependencies."""
import tomllib
import unittest
from pathlib import Path

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


class PackagePolicy(unittest.TestCase):
    def test_rights_notice(self):
        self.assertEqual(PROJECT["license"], "LicenseRef-All-Rights-Reserved")
        self.assertEqual(PROJECT["license-files"], ["LICENSE"])
        notice = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("All rights reserved", notice)
        self.assertIn("Third-party", notice)

    def test_python312_core(self):
        self.assertIn("3.12", SpecifierSet(PROJECT["requires-python"]))
        deps = PROJECT["dependencies"].copy()
        for extra, requirements in PROJECT["optional-dependencies"].items():
            if extra != "finance-check":
                deps.extend(requirements)
        self.assertNotIn("numpy-financial", {Requirement(d).name.lower().replace("_", "-") for d in deps})

    def test_optional_reference_marker(self):
        req, = map(Requirement, PROJECT["optional-dependencies"]["finance-check"])
        self.assertEqual(req.name, "numpy-financial")
        self.assertIn("1.1.0", req.specifier)
        self.assertIsNotNone(req.marker)
        self.assertFalse(req.marker.evaluate({"python_version": "3.12"}))
        self.assertTrue(req.marker.evaluate({"python_version": "3.13"}))
