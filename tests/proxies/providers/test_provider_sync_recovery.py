"""Prove Webshare refresh and confirmation boundaries without a live provider."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import sync as provider_sync
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network


KEY = 'fake-api-key-canary'
NEW_KEY = 'replacement-key-canary'
PASSWORD = 'synthetic-password'
HOST = '192.0.2.23'


def adapter_token(source):
    from proxy_workbench.proxies.providers import (
        decodo as provider_decodo, iproyal_residential as provider_iproyal_residential, lists as provider_lists,
        oxylabs as provider_oxylabs,
    )
    from proxy_workbench.proxies.providers import webshare_dedicated as provider_webshare_dedicated

    if source == provider_webshare_dedicated.SOURCE:
        return provider_webshare_dedicated.credentials(KEY, '1234')
    if source == provider_oxylabs.SOURCE:
        return provider_oxylabs.credentials('api_user', KEY, '210b05dd-4823-4131-9e56-fab87f793f07',
                                             'proxy_user', PASSWORD)
    if source == 'proxycheap':
        return provider_lists.credentials(KEY, 'secret')
    if source == 'decodo':
        return provider_decodo.credentials(KEY, 'fixture_user', PASSWORD)
    if source == provider_iproyal_residential.SOURCE:
        return provider_iproyal_residential.credentials(KEY, 'http')
    return KEY


def row(index, **changes):
    return dict(dict(id=f'id-{index}', valid=True, proxy_address=HOST, port=8000,
                     username=f'fixture-user-{index}', password=PASSWORD, country_code='DE'), **changes)


def page(*rows, count=None, more=None):
    return httpx.Response(200, json=dict(count=len(rows) if count is None else count,
                                         results=list(rows), next=more))


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        # Admit just this documentation address in our isolated response fixture.
        blocked = personal.engine._is_blocked_source_ip
        self.enterContext(patch.object(personal.engine, '_is_blocked_source_ip',
                                       lambda ip: str(ip) != HOST and blocked(ip)))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        self.requests = []
        self.pages = []
        self.open_desk()

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport = httpx.MockTransport(self.respond)
        self.desk.sync.start()

    def respond(self, request):
        self.requests.append((request.url.host, request.url.params['page']))
        reply = self.pages.pop(0)
        return reply() if callable(reply) else reply

    def call(self, operation, **params):
        result = self.desk.handle('provider-' + operation, dict(storage='system', **params))
        self.assert_private(result)
        return result

    def assert_private(self, value):
        for marker in (KEY, NEW_KEY, PASSWORD, 'fixture-user-'):
            self.assertNotIn(marker, str(value))

    def preview(self):
        self.pages.append(page(row(1), row(2)))
        return self.call('preview', key=KEY)['ticket']

    def connect(self):
        self.call('connect', confirm=True, ticket=self.preview())
        self.requests.clear()
        return self.snapshot()

    def snapshot(self):
        items = self.desk.handle('list', {})['items']
        self.assert_private(items)
        return items, self.vault.refs(), self.call('status')['last_sync']

    def test_partial_or_replayed_pages_never_replace_accounts(self):
        before = self.connect()
        raw = page(row(9), count=2).content

        def interrupted():
            yield raw
            raise httpx.ReadError(KEY)

        for second, code in (
                (page(row(8), count=2), 'provider_format'),
                (page(row(9, username='fixture-user-8'), count=2), 'provider_format'),
                (page(row(9), count=3), 'provider_format'),
                (page(row(9), count=2, more='next'), 'provider_format'),
                (page(count=2), 'provider_format'),
                (httpx.Response(200, content=interrupted()), 'provider_unavailable'),
                (httpx.Response(200, content=raw, headers={'Content-Length':str(len(raw)+1)}), 'provider_format'),
                (httpx.Response(200, content=raw[:-1]), 'provider_format'),
                (httpx.Response(401, text=KEY), 'provider_key'),
                (httpx.Response(307, headers={'Location':'https://foreign.invalid/'}), 'provider_unavailable')):
            with self.subTest(case=second.status_code, code=code):
                self.pages.extend([page(row(8), count=2, more='https://foreign.invalid/'), second])
                self.requests.clear()
                with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
                    self.call('refresh')
                self.assertEqual(self.requests, [('proxy.webshare.io', '1'), ('proxy.webshare.io', '2')])
                self.assertEqual(self.snapshot(), before)
        self.pages.extend([page(row(1), count=2, more='next'), page(row(2), count=2)])
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.assertEqual(self.snapshot()[:2], before[:2])

    def test_an_echoed_key_cannot_become_a_proxy_login_or_error_code(self):
        before = self.connect()
        for reply, code in ((page(row(9, username=KEY)), 'provider_format'),
                            (page(row(8, password=KEY)), 'provider_format'),
                            (page(row(7, country_code=[])), 'provider_format'),
                            (page(row(7), count=2, more='  '), 'provider_format')):
            self.pages.append(reply)
            with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
                self.call('refresh')
            self.assertEqual(self.snapshot(), before)

        def unsafe_error():
            raise personal.PersonalError(KEY)
        self.pages.append(unsafe_error)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        self.assertEqual(self.snapshot(), before)
        self.assert_private((self.home / personal.PRIVATE_DB).read_bytes())

    def test_shutdown_stops_pagination_and_discards_the_in_flight_update(self):
        before = self.connect()

        def during_page():
            self.desk.close()
            return page(row(8), count=2, more='next')

        self.pages.extend([during_page, page(row(9), count=2)])
        with self.assertRaises(personal.PersonalError):
            self.call('refresh')
        self.assertEqual(self.requests, [('proxy.webshare.io', '1')])
        self.open_desk()
        self.assertEqual(self.snapshot(), before)

    def test_unrelated_key_or_changed_vault_entry_cannot_commit_old_results(self):
        before = self.connect()
        ref = next(ref for ref in self.vault.refs() if self.vault.get(ref).password == KEY)
        old = self.vault.get(ref)

        def rotate_key():
            self.vault.stage(ref, replace(old, password=NEW_KEY, verifier=secrets.make_verifier(NEW_KEY)))
            self.vault.mark_ready(ref)
            return page(row(9))

        self.pages.append(rotate_key)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_conflict$'):
            self.call('refresh')
        self.assertEqual(self.snapshot(), before)
        self.vault.stage(ref, replace(old, password=NEW_KEY))  # stale verifier
        self.vault.mark_ready(ref)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_conflict$'):
            self.call('refresh')
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.snapshot(), before)

    def test_intervening_writer_after_planning_invalidates_the_commit(self):
        before = self.connect()
        original = provider_sync._plan

        def change_note(*args, **kwargs):
            plan = original(*args, **kwargs)
            with closing(sqlite3.connect(self.home / personal.PRIVATE_DB, timeout=.2)) as other, other:
                other.execute("UPDATE personal SET note='manual edit'")
            return plan

        self.pages.append(page(row(3)))
        with patch.object(provider_sync, '_plan', side_effect=change_note):
            with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
                self.call('refresh')
        now = self.snapshot()
        self.assertEqual([r['id'] for r in now[0]], [r['id'] for r in before[0]])
        self.assertEqual({r['note'] for r in now[0]}, {'manual edit'})
        self.assertEqual(now[1:], before[1:])

    def test_discard_and_changed_key_consume_approval_without_persisting_secrets(self):
        for action in ('discard', 'malformed', 'new_key'):
            ticket = self.preview()
            if action == 'discard':
                self.call('discard', ticket=ticket)
            elif action == 'malformed':
                with self.assertRaisesRegex(personal.PersonalError, '^provider_key$'):
                    self.call('preview', key=None)
            else:
                with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                    self.call('connect', confirm=True, ticket=ticket, key=NEW_KEY)
            with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
                self.call('connect', confirm=True, ticket=ticket)
            self.assertFalse(self.vault.refs())
            self.assertFalse(self.call('status')['connected'])

    def test_late_keychain_write_failure_rolls_back_both_key_and_rows(self):
        ticket = self.preview()
        original = self.vault.mark_ready

        def deny_last(ref):
            if len(self.vault.refs()) == 3 and self.vault.get(ref).username.endswith('-2'):
                raise secrets.SecretVaultLocked(KEY)
            return original(ref)

        with patch.object(self.vault, 'mark_ready', side_effect=deny_last):
            with self.assertRaisesRegex(personal.PersonalError, '^vault_unavailable$'):
                self.call('connect', confirm=True, ticket=ticket)
        self.assertFalse(self.vault.refs())
        self.assertFalse(self.desk.handle('list', {})['items'])
        self.assertFalse(self.call('status')['connected'])
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('connect', confirm=True, ticket=ticket)
        self.assertEqual(len(self.connect()[0]), 2)
