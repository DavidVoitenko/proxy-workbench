"""Choose distinct addresses from one ordered snapshot of approved private matches."""


def quota_owners(batch, min_per_job, ranked=()):
    """Reserve disjoint addresses, repairing conflicts along augmenting paths."""
    return _reserve(batch, min_per_job, ((row['job_id'], row) for row in ranked))


def _reserve(batch, min_per_job, ranked):
    candidates = {item['job_id']: item['items'] for item in batch}
    needed = dict.fromkeys(candidates, min_per_job)
    required = min_per_job * len(needed)
    owners = {}
    for job, row in ranked:
        if needed[job] and row['proxy'] not in owners:
            owners[row['proxy']] = job
            needed[job] -= 1
            if len(owners) == required:
                return owners

    # The snapshot has at most 1000 rows. Give each occurrence a bit in
    # original candidate order, so visiting an owner can skip all copies
    # of its addresses in every list without rescanning long prefixes.
    addresses = []
    positions = {}
    slots = {}
    for job, rows in candidates.items():
        start = len(addresses)
        for row in rows:
            address = row['proxy']
            positions[address] = positions.get(address, 0) | (1 << len(addresses))
            addresses.append(address)
        size = len(addresses) - start
        if size < min_per_job:
            return None
        slots[job] = ((1 << size) - 1) << start
    if len(positions) < required:
        return None

    held = dict.fromkeys(candidates, 0)
    for address, job in owners.items():
        held[job] |= positions[address]

    def assign(job):
        path = []
        blocked = held[job]
        while True:
            available = slots[job] & ~blocked
            if not available:
                if not path:
                    return False
                # A failed branch stays visited for the rest of this search.
                job, _, _ = path.pop()
                continue
            # The lowest remaining bit is the next edge in the same DFS.
            address = addresses[(available & -available).bit_length() - 1]
            owner = owners.get(address)
            path.append((job, address, owner))
            if owner is None:
                break
            job = owner
            blocked |= held[job]

        # Commit only a complete path, starting with the free address.
        for job, address, owner in reversed(path):
            if owner is not None:
                held[owner] &= ~positions[address]
            held[job] |= positions[address]
            owners[address] = job
        return True

    for job, count in needed.items():
        for _ in range(count):
            if not assign(job):
                return None
    return owners


def _rows(batch):
    for item in batch:
        job = item['job_id']
        for row in item['items']:
            yield job, row


def common_matches(batch, target, sort):
    """Intersect the actual bounded lists, retaining one vote per job and canonical URL."""
    from ..own.search.matches import order

    groups = []
    for sample in batch:
        addresses = {}
        for item in sample['items']:
            addresses.setdefault(item['proxy'], item)
        groups.append(addresses)
    common = set(groups[0]).intersection(*groups[1:])
    found = min(target, len(common))
    winners = []
    if found == target:
        for address in common:
            rows = [group[address] for group in groups]
            country = rows[0]['country']
            item = dict(proxy=address, country=country if all(r['country'] == country for r in rows) else None,
                        checked_at=min(r['checked_at'] for r in rows), valid_until=min(r['valid_until'] for r in rows),
                        reused=any(r['reused'] for r in rows))
            if all('latency_ms' in r for r in rows):
                item['latency_ms'] = max(r['latency_ms'] for r in rows)
            winners.append(item)
        winners.sort(key=order(sort))
        del winners[target:]
    return dict(type='matches.intersection', as_of=batch[0]['as_of'], ready=found == target,
                at_limit=any(sample['missing'] == 0 for sample in batch), found=found, missing=target - found,
                reused=sum(item['reused'] for item in winners), items=winners)


def unique_matches(batch, target, sort, min_per_job=0):
    # Leave the snapshot untouched. Stable ranking keeps request order
    # for rows with the same latency, reuse flag and address.
    rows = _rows(batch)
    if sort:
        from ..own.search.matches import order
        key = order(sort)
        if not min_per_job and target * 8 <= sum(len(item['items']) for item in batch):
            # Merge only the prefix needed for a small union. Keep sorting
            # stable even if individual snapshots arrive out of order.
            from heapq import merge
            from itertools import repeat
            groups = [zip(repeat(item['job_id']), sorted(item['items'], key=key)) for item in batch]
            rows = merge(*groups, key=lambda pair: key(pair[1]))
        else:
            rows = sorted(rows, key=lambda pair: key(pair[1]))

    reserved = {}
    if min_per_job:
        reserved = _reserve(batch, min_per_job, rows)
        if reserved is None or len(reserved) > target:
            return None
        if not sort:
            rows = _rows(batch)

    # Keep a place for each outstanding reservation, even when an earlier
    # job has the same address. Consume only its assigned measurement.
    selected = {}
    free = target - len(reserved)
    for pair in rows:
        job, row = pair
        address = row['proxy']
        if address in selected:
            continue
        if address in reserved:
            if reserved[address] != job:
                continue
            del reserved[address]
        elif free:
            free -= 1
        else:
            continue
        selected[address] = pair
        if len(selected) == target:
            break
    if len(selected) != target:
        return None

    winners = [dict(row, job_id=job) for job, row in selected.values()]
    return dict(type='matches.union', as_of=batch[0]['as_of'], found=target, missing=0,
                reused=sum(item['reused'] for item in winners), items=winners)
