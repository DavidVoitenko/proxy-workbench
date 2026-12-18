"""Choose distinct addresses from one ordered snapshot of approved private matches."""


def quota_owners(batch, min_per_job, ranked=()):
    """Reserve disjoint addresses, repairing conflicts along augmenting paths."""
    candidates = {item['job_id']: [row['proxy'] for row in item['items']] for item in batch}
    needed = dict.fromkeys(candidates, min_per_job)
    owners = {}
    for row in ranked:
        job, address = row['job_id'], row['proxy']
        if needed[job] and address not in owners:
            owners[address] = job
            needed[job] -= 1

    def assign(job, visited):
        # A path visits each job at most once, even for a quota of 1000.
        visited.add(job)
        for address in candidates[job]:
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


def unique_matches(batch, target, sort, min_per_job=0):
    # Each row is already validated and credential-free. Keep one whole
    # measurement per address, never fields combined from different jobs.
    rows = [dict(row, job_id=item['job_id']) for item in batch for row in item['items']]
    if sort:
        from .private_matches import order
        rows.sort(key=order(sort))
    owners = quota_owners(batch, min_per_job, rows) if min_per_job else {}
    if owners is None:
        return None
    for row in rows:
        if len(owners) == target:
            break
        owners.setdefault(row['proxy'], row['job_id'])
    if len(owners) == target:
        # Consume each assignment once, even if a job's earlier queues
        # refer to the same observation.
        winners = []
        for row in rows:
            if owners.get(row['proxy']) == row['job_id']:
                winners.append(row)
                del owners[row['proxy']]
        return dict(type='matches.union', as_of=batch[0]['as_of'], found=target, missing=0,
                    reused=sum(item['reused'] for item in winners), items=winners)
