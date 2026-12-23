"""Executed by Python inside the offline changedetection.io 0.71.3 image."""


def _timestamp(previous, changed, clock):
    # The datastore indexes snapshots by integral seconds. A repeat with
    # identical content needs no new key. Only a distinct version can collide.
    now = clock.time()
    if previous is not None:
        if int(now) < previous:
            raise ValueError('Snapshot time moved backwards')
        if changed and int(now) == previous:
            clock.sleep(previous + 1 - now)
            now = clock.time()
            if int(now) <= previous:
                raise ValueError('Snapshot clock did not advance')
    return int(now)


def main():
    import hashlib
    import json
    from pathlib import Path
    import sys
    import time

    import changedetectionio
    from changedetectionio.processors import get_processor_module
    from changedetectionio.store import ChangeDetectionStore

    def load():
        return ChangeDetectionStore(datastore_path='/datastore', include_default_watches=False,
                                    version_tag=changedetectionio.__version__)

    def require(condition):
        if not condition:
            raise ValueError('Unexpected watch state')

    root = Path('/datastore')
    key = 'workbench-personal'
    expected, previous = json.loads(sys.stdin.buffer.readline())
    body = sys.stdin.buffer.read().decode('utf-8-sig')
    proxies = (root / 'proxies.json').read_bytes()
    seed = (root / 'workbench-pages.json').read_bytes()
    require(changedetectionio.__version__ == '0.71.3' and hashlib.sha256(proxies + seed).hexdigest() == expected)
    page, = json.loads(seed)
    require((root / 'changedetection.json').exists() == (previous is not None))
    store = load()
    if previous is None:
        require(store.add_watch(url=page, extras=dict(proxy=key, fetch_backend='html_requests', paused=True)))
    (uid, watch), = store.data['watching'].items()
    require(watch.get('paused') is True and watch['url'] == page and watch.get('proxy') == key
            and watch.get('fetch_backend') == 'html_requests' and store.proxy_list == json.loads(proxies)
            and store.get_preferred_proxy_for_watch(uid) == key and watch.get('processor') == 'text_json_diff')
    history = watch.history
    require(bool(history) == (previous is not None))
    if history:
        latest = watch.get_history_snapshot(timestamp=watch.newest_history_key)
        require(hashlib.sha256(latest.encode()).hexdigest() == previous)

    # Populate the same fields as the client's preloaded Add Watch snapshot.
    processor = get_processor_module('text_json_diff').perform_site_check(datastore=store, watch_uuid=uid)
    processor.fetcher.content = body
    processor.fetcher.raw_content = body.encode()
    processor.fetcher.status_code = 200
    processor.fetcher.headers = {'content-type': 'text/html'}
    _, updates, text = processor.run_changedetection(watch=watch, force_reprocess=True)
    require(isinstance(text, str) and text.strip())
    digest = hashlib.sha256(text.encode()).hexdigest()
    now = _timestamp(int(watch.newest_history_key) if history else None, digest != previous, time)
    if digest != previous:
        watch.save_history_blob(contents=text, timestamp=now, snapshot_id=digest)
    watch.reset_watch_edited_flag()
    updates.update(last_checked=now, last_error=False, **{'content-type': 'text/html'})
    store.update_watch(uuid=uid, update_obj=updates)
    saved = load().data['watching'][uid]
    require(saved.get('paused') is True and saved['last_checked'] == now
            and len(saved.history) == len(history) + int(digest != previous)
            and saved.get_history_snapshot(timestamp=saved.newest_history_key) == text)
    print(digest)


if __name__ == '__main__':
    main()
