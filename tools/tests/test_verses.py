"""Several Dhammapada verses shown together: a stanza each, with its number.

The rule is written twice, in tools/sitedata.py (Reflections) and in
practice/js/render-daily-sutta.js (the sutta of the day). The renderer is run
under Node with made-up entries, and both must give the same answer.
"""
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import sitedata  # noqa: E402

FIVE = "For never is hatred\nlaid to rest by hate,"
SIX = "When others do not understand,\nlet us, who do understand this,"
CASES = [  # (reference, text, the numbers shown)
    ("Dhp 5–6", FIVE + "\n\n" + SIX, [5, 6]),
    ("Dhp 5-6", FIVE + "\n\n" + SIX, [5, 6]),
    ("Dhp 5, 8", FIVE + "\n\n" + SIX, [5, 8]),
    ("from Dhp 5–6, 8 (abridged)", "a\n\nb\n\nc", [5, 6, 8]),
    ("Dhp 5–6", FIVE + "\n" + SIX, []),          # no stanza break: an older entry
    ("Dhp 5–7", FIVE + "\n\n" + SIX, []),        # a stanza short: no guess
    ("Dhp 8, 5", FIVE + "\n\n" + SIX, []),
    ("Dhp 5", FIVE, []),
    ("Dhp 5", FIVE + "\n\n" + SIX, []),
    ("Dhp 1–99999999", FIVE + "\n\n" + SIX, []),
    ("AN 8.6", FIVE + "\n\n" + SIX, []),
    ("Snp 5, 8", FIVE + "\n\n" + SIX, []),
    ("", FIVE, []),
]

HARNESS = r"""
const vm = require('vm');
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
(async () => {
  const out = [];
  for (const [ref, text] of input.cases) {
    const el = () => ({ appendChild() {}, remove() {}, parentNode: {}, textContent: '', innerHTML: '', href: '' });
    const nodes = {};
    const entry = { text, ref, url: 'https://suttacentral.net/dhp1-20/en/sujato', translator: 'sujato', rotation: 'in_rotation' };
    const fetch = url => Promise.resolve(url === 'data/daily-sutta.json'
      ? { ok: true, json: () => Promise.resolve({ entries: [entry] }) } : { ok: false });
    vm.runInContext(input.renderer, vm.createContext({ Date, fetch, Promise, encodeURIComponent,
      document: { getElementById: id => nodes[id] = nodes[id] || el(), createElement: el } }));
    for (let i = 0; i < 10; i++) await new Promise(r => setImmediate(r));
    out.push(nodes['sutta-of-day-text'].innerHTML);
  }
  process.stdout.write(JSON.stringify(out));
})();
"""


def numbers(markup):
    return [int(n) for n in re.findall(r'<span class="nb-stanza-n"><span class="visually-hidden">Verse </span>(\d+)</span>', markup)]


def build_module():
    spec = importlib.util.spec_from_file_location("build_reflections_verses", REPO / "tools" / "build-reflections.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReflectionVerseTests(unittest.TestCase):
    def test_the_numbers_come_from_the_reference_and_only_when_they_fit(self):
        for ref, text, wanted in CASES:
            with self.subTest(ref=ref):
                self.assertEqual([n for n, _ in sitedata.verses(text, ref)], wanted)

    def test_a_reflection_shows_each_verse_as_a_stanza(self):
        markup = build_module().passage_lines({"ref": "Dhp 5, 8", "excerpt": FIVE + "\n\n<b>x</b> & y"})
        self.assertEqual(numbers(markup), [5, 8])
        self.assertEqual(markup.count('<span class="nb-stanza">'), 2)
        self.assertIn("For never is hatred<br>\nlaid to rest by hate,</span>", markup)
        self.assertIn("&lt;b&gt;x&lt;/b&gt; &amp; y", markup)

    def test_any_other_passage_is_laid_out_as_before(self):
        markup = build_module().passage_lines({"ref": "AN 8.6", "excerpt": "one \n\ntwo"})
        self.assertEqual(markup, "one<br>\ntwo")


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class DailyVerseTests(unittest.TestCase):
    def render(self, cases):
        renderer = (REPO / "practice" / "js" / "render-daily-sutta.js").read_text(encoding="utf-8")
        run = subprocess.run(["node", "-e", HARNESS], input=json.dumps({"renderer": renderer, "cases": cases}),
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_the_sutta_of_the_day_follows_the_same_rule(self):
        shown = self.render([[ref, text] for ref, text, _ in CASES])
        for (ref, _text, wanted), markup in zip(CASES, shown):
            with self.subTest(ref=ref):
                self.assertEqual(numbers(markup), wanted)

    def test_stanzas_lines_and_escaping(self):
        two, one = self.render([["Dhp 5, 8", FIVE + " \n\n<b>x</b> & y"], ["MN 21", "a <i> \nb "]])
        self.assertEqual(two.count('<span class="nb-stanza">'), 2)
        self.assertIn("For never is hatred<br>\nlaid to rest by hate,</span>", two)
        self.assertIn("&lt;b&gt;x&lt;/b&gt; &amp; y", two)
        self.assertEqual(one, "a &lt;i&gt;<br>\nb")


if __name__ == "__main__":
    unittest.main()
