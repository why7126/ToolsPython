"""Discovery regression tests; no tool entry points or network calls are run."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('tools_index', Path(__file__).resolve().parents[1] / 'build_tools_index.py')
index = importlib.util.module_from_spec(spec)
spec.loader.exec_module(index)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.root_patch = patch.object(index, 'ROOT', self.root)
        self.root_patch.start()

    def tearDown(self):
        self.root_patch.stop()
        self.temp.cleanup()

    def tool(self, path, tool_id='demo', **changes):
        folder = self.root / path
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'main.py').touch()
        metadata = dict(id=tool_id, name='样例', description='用途', tags=['测试'],
                        entry='main.py', command='python3 main.py')
        metadata.update(changes)
        (folder / 'README.md').write_text('---\n' + ''.join(
            f'{k}: {json.dumps(v, ensure_ascii=False)}\n' for k, v in metadata.items()) + '---\n')
        return folder

    def test_new_category_and_nested_tools_are_discovered(self):
        self.tool('NewCategory/group/deep/tool')
        self.assertEqual(index.categories(), {'NewCategory': 'NewCategory'})
        self.assertEqual(index.collect()[0]['directory'], 'NewCategory/group/deep/tool')

    def test_registered_tool_owns_vendor_and_data(self):
        folder = self.tool('Category/tool')
        vendor = folder / 'vendor'; vendor.mkdir()
        (vendor / 'unused.py').touch()
        (vendor / 'README.md').write_text('Upstream documentation')
        self.assertEqual(len(index.collect()), 1)

    def test_hidden_infrastructure_and_empty_folders(self):
        for path in ['.git', 'tests', 'node_modules', 'Empty/placeholder']:
            (self.root / path).mkdir(parents=True)
        self.assertEqual(index.categories(), {'Empty': 'Empty'})
        self.assertEqual(index.collect(), [])

    def test_undocumented_scripts_fail_instead_of_disappearing(self):
        folder = self.root / 'Category/orphan'; folder.mkdir(parents=True)
        (folder / 'task.py').touch()
        with self.assertRaisesRegex(ValueError, '缺少'):
            index.collect()

    def test_duplicate_ids_rejected(self):
        self.tool('Category/one'); self.tool('Category/two')
        with self.assertRaisesRegex(ValueError, '重复'):
            index.collect()

    def test_missing_and_escaping_file_paths_rejected(self):
        for entry in ['missing.py', '../../outside.py', '/tmp/absolute.py']:
            with self.subTest(entry=entry):
                self.tool('Category/tool', entry=entry)
                with self.assertRaises(ValueError): index.collect()

    def test_dynamic_markdown_and_unicode_links(self):
        self.tool('新分类/工具')
        result = index.markdown(index.collect())
        self.assertIn('1 个工具 / 1 个分类', result)
        self.assertIn('%E6%96%B0', result)
        self.assertNotIn('上述六个分类', result)

    def test_check_detects_outdated_index(self):
        self.tool('Category/tool')
        with patch('sys.argv', ['build_tools_index.py']): index.main()
        with patch('sys.argv', ['build_tools_index.py', '--check']): index.main()
        (self.root / 'TOOLS.md').write_text('stale')
        with patch('sys.argv', ['build_tools_index.py', '--check']):
            with self.assertRaises(SystemExit) as raised: index.main()
        self.assertEqual(raised.exception.code, 1)


if __name__ == '__main__':
    unittest.main()
