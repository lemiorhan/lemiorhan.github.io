"""The course's done marks, setupDone() in assets/site.js, run in Node on the hand-written DOM double
(tests/fake_dom.js) through tests/done_dom_cli.js.

The pages are the ones the build writes: the shaping-the-talk module with its done buttons, and the
course hub with a done mark on each written lesson in its curriculum. Each page gets its ui-text island.

    request: {"tree": [node, ...], "script": path, "storage": null | {key: value}, "clicks": [n, ...]}
    answer:  {"buttons": [{"hidden", "pressed"}, ...], "items": [is-done, ...], "storage": null | {key: value}}
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, 'tests', 'done_dom_cli.js')
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
KEY = 'course-done'

BUILT = {}


class DonePage(HTMLParser):
    """The ui-text island and every element with data-done of a built page as {tag, attrs, children} trees."""

    def __init__(self):
        super().__init__()
        self.trees, self.open = [], []

    def handle_starttag(self, tag, attrs):
        attrs = [[k, '' if v is None else v] for k, v in attrs]
        named = dict(attrs)
        if not self.open and not (named.get('id') == 'ui-text' or 'data-done' in named):
            return
        node = {'tag': tag, 'attrs': attrs, 'children': []}
        (self.open[-1]['children'] if self.open else self.trees).append(node)
        if tag not in VOID:
            self.open.append(node)

    def handle_endtag(self, tag):
        if self.open and tag not in VOID:
            node = self.open.pop()
            if node['tag'] != tag:
                raise AssertionError(f'</{tag}> closes <{node["tag"]}>')

    def handle_data(self, data):
        if self.open:
            self.open[-1]['children'].append(data)


def read_page(out, path):
    page = DonePage()
    with open(os.path.join(out, path, 'index.html'), encoding='utf-8') as f:
        page.feed(f.read())
    page.close()
    return page.trees


def setUpModule():
    tmp = tempfile.TemporaryDirectory()
    BUILT['tmp'] = tmp
    result = subprocess.run([sys.executable, os.path.join(ROOT, 'build.py'), '--drafts', '--out', tmp.name],
                            capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(result.stderr)
    BUILT['module'] = read_page(tmp.name, 'presentation-technique/shaping-the-talk')
    BUILT['hub'] = read_page(tmp.name, 'presentation-technique')
    BUILT['script'] = os.path.join(tmp.name, 'assets', 'site.js')


def tearDownModule():
    BUILT['tmp'].cleanup()


def marks(tree):
    return [dict(n['attrs'])['data-done'] for n in tree if 'data-done' in dict(n['attrs'])]


def run(page, storage, clicks=()):
    path = shutil.which('node')
    if not path:
        raise AssertionError('node is not on PATH. The done-mark tests need Node.js '
                             '(it ships on the ubuntu-latest CI runner); install node to run them.')
    request = {'tree': BUILT[page], 'script': BUILT['script'], 'storage': storage, 'clicks': list(clicks)}
    proc = subprocess.run([path, CLI], input=json.dumps(request).encode('utf-8'), capture_output=True, timeout=120)
    if proc.returncode != 0:
        raise AssertionError('done_dom_cli.js exited {}:\n{}'.format(proc.returncode, proc.stderr.decode('utf-8', 'replace')))
    return json.loads(proc.stdout.decode('utf-8'))


class DoneMarks(unittest.TestCase):
    def setUp(self):
        self.lessons = marks(BUILT['module'])
        self.assertGreater(len(self.lessons), 2)
        self.assertEqual([n['tag'] for n in BUILT['module'] if 'data-done' in dict(n['attrs'])], ['button'] * len(self.lessons))
        self.assertEqual({dict(n['attrs']).get('hidden') for n in BUILT['module'] if n['tag'] == 'button'}, {''})

    def test_the_buttons_show_unpressed_on_a_first_visit(self):
        answer = run('module', {})
        self.assertEqual(answer['buttons'], [{'hidden': False, 'pressed': 'false'}] * len(self.lessons))
        self.assertEqual(answer['storage'], {})

    def test_a_click_marks_the_lesson_done_and_a_second_click_unmarks_it(self):
        answer = run('module', {}, clicks=[1])
        self.assertEqual([b['pressed'] for b in answer['buttons']], ['false', 'true'] + ['false'] * (len(self.lessons) - 2))
        self.assertEqual(json.loads(answer['storage'][KEY]), [self.lessons[1]])
        answer = run('module', {}, clicks=[1, 2, 1])
        self.assertEqual([b['pressed'] for b in answer['buttons']], ['false', 'false', 'true'] + ['false'] * (len(self.lessons) - 3))
        self.assertEqual(json.loads(answer['storage'][KEY]), [self.lessons[2]])

    def test_a_lesson_marked_on_an_earlier_visit_loads_pressed(self):
        answer = run('module', {KEY: json.dumps([self.lessons[0], 'slides/elsewhere'])})
        self.assertEqual([b['pressed'] for b in answer['buttons']], ['true'] + ['false'] * (len(self.lessons) - 1))

    def test_the_hub_marks_the_lessons_done_on_their_module_pages(self):
        written = marks(BUILT['hub'])
        self.assertEqual([w for w in written if w.startswith('shaping-the-talk/')], self.lessons)
        answer = run('hub', {KEY: json.dumps([self.lessons[0], self.lessons[2]])})
        self.assertEqual(answer['items'], [w in (self.lessons[0], self.lessons[2]) for w in written])
        self.assertEqual(answer['buttons'], [])

    def test_an_unreadable_record_counts_as_no_lesson_done_and_a_click_writes_a_fresh_one(self):
        for record in ('not json', 'null', '{}', json.dumps(self.lessons[0]), '7'):
            with self.subTest(record=record):
                answer = run('module', {KEY: record}, clicks=[0])
                self.assertEqual([b['pressed'] for b in answer['buttons']], ['true'] + ['false'] * (len(self.lessons) - 1))
                self.assertEqual(json.loads(answer['storage'][KEY]), [self.lessons[0]])
                self.assertEqual(run('hub', {KEY: record})['items'], [False] * len(marks(BUILT['hub'])))

    def test_a_browser_that_refuses_storage_keeps_the_buttons_hidden(self):
        answer = run('module', None)
        self.assertEqual(answer['buttons'], [{'hidden': True, 'pressed': 'false'}] * len(self.lessons))
        self.assertEqual(run('hub', None)['items'], [False] * len(marks(BUILT['hub'])))


if __name__ == '__main__':
    unittest.main()
