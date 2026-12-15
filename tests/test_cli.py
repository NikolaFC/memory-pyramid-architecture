import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pyramid.__main__ import load, review

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'examples' / 'recall.jsonl'


class OfflineTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, '-m', 'pyramid', *args], cwd=ROOT,
                              capture_output=True, text=True)

    def test_demo(self):
        run = self.run_cli('demo')
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        output = json.loads(run.stdout)
        self.assertEqual(len(output['checks']), 5)
        self.assertEqual(output['review'], [{'text': 'Export maps as SVG.',
                         'sources': ['note-3', 'note-4'], 'scope': 'atlas'}])

    def test_scope_and_time(self):
        run = self.run_cli('search', str(DATA), '--query', 'paper', '--scope', 'atlas',
                           '--as-of', '2026-01-02')
        self.assertEqual(run.returncode, 0, run.stderr)
        hits = json.loads(run.stdout)
        self.assertEqual([r['id'] for r in hits], ['a'])
        self.assertEqual(hits[0]['confirmations'], [])

    def test_repeated_source_and_unrelated_scopes(self):
        rows = load(DATA)
        self.assertEqual(review(rows + rows, 'atlas', '2026-03-02'), [])
        self.assertEqual(review(rows, 'studio', '2026-04-03'), [])

    def test_bad_input_is_rejected_without_partial_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'input.jsonl'
            raw = DATA.read_text(encoding='utf8')
            for bad in ['{}', 'null', raw, raw.replace('true', '"false"'),
                        raw.replace('2026-04-02', '2025-01-01')]:
                file.write_text(raw + '\n' + bad if bad in ('{}', 'null', raw) else bad,
                                encoding='utf8')
                before = file.read_bytes()
                run = self.run_cli('review', str(file), '--scope', 'atlas', '--as-of', '2026-04-03')
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertEqual(run.stdout, '')
                self.assertEqual(file.read_bytes(), before)
