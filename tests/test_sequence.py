import json
import subprocess
import unittest
from unittest.mock import patch

from next_catalog_sequence import next_sequence


class CatalogSequenceTest(unittest.TestCase):
    def select(self, releases, tags, head="current"):
        responses = [json.dumps(value) for value in (releases, tags, {"object": {"sha": head}})]
        with patch("subprocess.check_output", side_effect=responses) as gh:
            result = next_sequence("owner/catalog", "current")
        for call in gh.call_args_list[:2]:
            self.assertIn("--paginate", call.args[0])
            self.assertIn("--slurp", call.args[0])
        return result

    def test_first_publication(self):
        self.assertEqual(self.select([[]], [[]]), 1)

    def test_largest_numeric_suffix_across_pages_including_drafts(self):
        releases = [[{"tag_name": "catalog-9"}, {"tag_name": "catalog-999-rc"}],
                    [{"tag_name": "catalog-14", "draft": True}]]
        self.assertEqual(self.select(releases, [[{"name": "v150"}]]), 15)

    def test_tag_without_release_reserves_number(self):
        tags = [[{"name": "catalog-9"}], [{"name": "catalog-15"}]]
        self.assertEqual(self.select([[{"tag_name": "catalog-14"}]], tags), 16)

    def test_history_error_stops_publication(self):
        with patch("subprocess.check_output", side_effect=[b'[[]]', subprocess.CalledProcessError(1, 'gh')]):
            with self.assertRaises(subprocess.CalledProcessError):
                next_sequence("owner/catalog", "current")

    def test_stale_approval_cannot_publish_an_old_snapshot(self):
        with self.assertRaisesRegex(SystemExit, 'main changed'):
            self.select([[]], [[]], head="newer")
