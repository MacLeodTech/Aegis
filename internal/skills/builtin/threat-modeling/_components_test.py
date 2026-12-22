#!/usr/bin/env python3
"""Tests for components.py: expand, renumber and summary regeneration.

    python3 _components_test.py
"""
import contextlib
import io
import os
import tempfile
import unittest

import components

ARCH = """## Key Components

| Component | Type |
|---|---|
| Engine | Process |
| Tool Registry | Process |
"""

ANALYSIS = """## Summary

| Component | S | T | Total | T1 | T2 | T3 |
|---|---|---|---|---|---|---|
<!-- PENDING: summary -->

<!-- PENDING: component-sections -->
"""


class ComponentsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.path = os.path.join(self.dir, "2-stride-analysis.md")
        components.write(os.path.join(self.dir, "0.1-architecture.md"), ARCH)
        components.write(self.path, ANALYSIS)

    def run_cmd(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()):
            components.main(list(argv) + [self.dir])
        return components.read(self.path)

    def fill(self, slug, category):
        text = components.read(self.path).replace(
            "<!-- PENDING: component-%s-t2 -->" % slug,
            "| T1 | %s | x | a.go:1 | Internal Network | m | r | Low |" % category)
        components.write(self.path, text)

    def test_expand_is_idempotent(self):
        first = self.run_cmd("expand")
        self.assertIn("<!-- PENDING: component-tool-registry-t3 -->", first)
        self.assertEqual(first, self.run_cmd("expand"))

    def test_renumber_makes_ids_file_global(self):
        self.run_cmd("expand")
        self.fill("engine", "Spoofing")
        self.fill("tool-registry", "Tampering")
        text = self.run_cmd("renumber")
        self.assertIn("| T1 | Spoofing", text)
        self.assertIn("| T2 | Tampering", text)

    def test_summary_regenerates_an_early_filled_table(self):
        self.run_cmd("expand")
        self.fill("engine", "Spoofing")
        components.write(self.path, components.read(self.path).replace(
            "<!-- PENDING: summary -->", "| Engine | 9 | 9 | 18 | 0 | 18 | 0 |"))
        text = self.run_cmd("summary")
        self.assertNotIn("| 18 |", text)
        self.assertIn("| Engine | 1 | 0 | 1 | 0 | 1 | 0 |", text)
        self.assertIn("| Tool Registry | 0 | 0 | 0 | 0 | 0 | 0 |", text)
        self.assertEqual(text.rstrip("\n"), self.run_cmd("summary").rstrip("\n"))


if __name__ == "__main__":
    unittest.main()
