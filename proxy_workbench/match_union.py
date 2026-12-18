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

    def assign(job, visited):
        # A path visits each job at most once, even for a quota of 1000.
        visited.add(job)
        for row in candidates[job]:
            address = row['proxy']
            owner = owners.get(address)
            if owner is None or (owner not in visited and assign(owner, visited)):
                owners[address] = job
                return True
        return False

    for job, count in needed.items():
        for _ in range(count):
            if not assign(job, set()):
                return None
    return owners


def _rows(batch):
    for item in batch:
        job = item['job_id']
        for row in item['items']:
            yield job, row


def unique_matches(batch, target, sort, min_per_job=0):
    # Leave the snapshot untouched. Stable ranking keeps request order
    # for rows with the same latency, reuse flag and address.
    rows = _rows(batch)
    if sort:
        from .private_matches import order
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
