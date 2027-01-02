"""A list with a key in its address must not stop the backups of the whole database."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine


class PrivateListAddress(unittest.TestCase):
    def test_a_key_in_the_address_stays_out_of_the_database(self):
        url = 'https://lists.invalid/get?token=0123456789abcdef&format=txt'

        @asynccontextmanager
        async def feed(client, address, *args, **kwargs):
            yield httpx.Response(200, content=b'http://192.0.2.1:8080\n', request=httpx.Request('GET', address))

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with (engine.Workbench(home) as workbench, patch.object(engine, '_source_stream', feed),
              patch.object(engine, 'normalize', engine.normalize_custom)):
            asyncio.run(engine.collect(workbench.conn, [url], [], quiet=True))
            source, = workbench.conn.execute('SELECT source_id FROM source_state').fetchone()
            # A database of an earlier version has the whole address. The next collection takes it out.
            workbench.conn.execute('UPDATE source_observation SET endpoint_id=?', (url,))
            workbench.conn.execute('UPDATE source_generation SET endpoint_url=?', (url,))
            asyncio.run(engine.collect(workbench.conn, [url], [], quiet=True))
            workbench.conn.commit()
            self.assertEqual(workbench.conn.execute('SELECT source_id, final_url FROM source_state').fetchall()[0][:],
                             (source, 'https://lists.invalid/'))
            self.assertFalse(db.database_contains_credentials(workbench.conn))
        self.assertTrue(db.create_backup(home / db.DB_FILENAME, home / 'kept', reason='manual', verify=True))


if __name__ == '__main__':
    unittest.main()
