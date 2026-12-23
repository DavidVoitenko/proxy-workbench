"""The desk need not decode unrelated private histories for a selection."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, history as personal_history
from tests.proxies.providers import test_provider_trial as trial


class SelectedHistory(unittest.TestCase):
    setUp = trial.ProviderTrialTest.setUp
    add_accounts = trial.ProviderTrialTest.add_accounts

    def test_selected_accounts_keep_metadata_and_order_across_stores(self):
        session = self.add_accounts('One', 16)
        system = self.add_accounts('Two', 12, storage='system', offset=50)
        ids = [system[3], session[5], system[0]]
        full = {row['id']: row for row in self.desk._items()}
        with patch.object(personal_history, '_events', wraps=personal_history._events) as events:
            actual = self.desk._selected(dict(ids=ids))
        self.assertEqual(actual, [full[i] for i in ids])
        self.assertEqual(events.call_count, len(ids))

    def test_invalid_selection_rejected_before_loading_unrelated_history(self):
        key = self.add_accounts('One', 12)[0]
        with patch.object(personal_history, '_events', wraps=personal_history._events) as events:
            for ids in ([key, key], ['absent'], [None], []):
                with self.assertRaises(personal.PersonalError):
                    self.desk._selected(dict(ids=ids))
            self.assertEqual(events.call_count, 0)
