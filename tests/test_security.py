import unittest

from telegram_rag_bitrix24.telegram_bot import is_admin


class SecurityTests(unittest.TestCase):
    def test_sync_is_limited_to_configured_admin_ids(self):
        admins = frozenset({101, 202})
        self.assertTrue(is_admin(101, admins))
        self.assertFalse(is_admin(303, admins))
