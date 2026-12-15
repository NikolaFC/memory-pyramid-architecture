import unittest

from scripts.hygiene_scan import SECRET_PATTERNS


class PrivacyTests(unittest.TestCase):
    def test_synthetic_markers(self):
        for value in ('Authorization: Bearer ' + 'x' * 22,
                      '{"api_key": "' + 'x' * 22 + '"}',
                      'demo' + '@example.org', 'C:' + '/Users/' + 'example',
                      '/home/' + 'example', 'ghp_' + 'x' * 30):
            self.assertTrue(any(pattern.search(value) for pattern in SECRET_PATTERNS))
