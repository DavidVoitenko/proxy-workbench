"""Local labels for one batch of private HTTPS echo checks or one provider trial."""
import ipaddress
import os
import time
from typing import NamedTuple

from proxy_workbench.network import facts as network_facts
from ..providers import purchase_denylist


DENYLIST_ENV = 'PROXY_WORKBENCH_EXIT_DENYLIST'
FIELDS = dict(network=network_facts.TYPES, denylist=('listed', 'not_listed', 'unknown'))


class ExitQuality(NamedTuple):
    network: str
    denylist: str

    @classmethod
    def parse(cls, raw):
        if (not isinstance(raw, (tuple, list)) or len(raw) != 2
                or raw[0] not in FIELDS['network'] or raw[1] not in FIELDS['denylist']):
            raise ValueError('invalid_history')
        return cls(*raw)


def _source(name, limit):
    value = os.environ.get(name)
    if not value:
        return None
    try:
        path = network_facts._path(value, absolute=True)
        return path, network_facts._stamp(path, limit=limit)
    except network_facts.FactError:
        return None


def _network(source):
    # Share the one validated, versioned local index with the other reports.
    # This never caches trial exits or their labels across comparisons.
    if source:
        facts, _ = network_facts.configured()
        if facts is not None and facts.revision == source[1]:
            return facts
    return None


def _denylist(source):
    # Never fall back to the entry denylist or the purchase review's file.
    if source:
        deadline = time.monotonic() + purchase_denylist.MAX_SECONDS
        text, stamp, state, _ = purchase_denylist._read_file(source[0], deadline)
        if state == 'ok' and stamp == source[1]:
            rules, state, _ = purchase_denylist._parse_text(text, deadline)
            if state == 'ready':
                return rules
    return None


class Snapshot:
    @classmethod
    def configured(cls):
        if os.environ.get(network_facts.ENV_NAME) or os.environ.get(DENYLIST_ENV):
            return cls()
        return None

    def __init__(self):
        # Pin both before parsing either. A missing input stays unknown for the run.
        self.network = _source(network_facts.ENV_NAME, network_facts.MAX_BYTES)
        self.denylist = _source(DENYLIST_ENV, purchase_denylist.MAX_BYTES)
        self.facts = _network(self.network)
        self.rules = _denylist(self.denylist)
        self.labels = {}

    def observe(self, tag, packed):
        if tag in self.labels:
            return
        ip = ipaddress.ip_address(packed)
        kind = network_facts.network_type(ip, self.facts)
        match = 'unknown'
        if self.rules is not None:
            match = 'listed' if self.rules.contains(ip) else 'not_listed'
        # Neither the echo nor its address survives this callback.
        self.labels[tag] = kind, match

    def validate(self):
        """Invalidate a changed source for every provider, including earlier observations."""
        if self.network != _source(network_facts.ENV_NAME, network_facts.MAX_BYTES):
            self.facts = None
        if self.denylist != _source(DENYLIST_ENV, purchase_denylist.MAX_BYTES):
            self.rules = None

    def observation(self, tag):
        """Return just the categories that are still valid at commit time."""
        if tag not in self.labels:
            return None
        self.validate()
        kind, match = self.labels[tag]
        return ExitQuality(kind if self.facts is not None else 'unknown',
                           match if self.rules is not None else 'unknown')

    def summarize(self, tags):
        counts = {section: dict.fromkeys(keys, 0) for section, keys in FIELDS.items()}
        for tag in set(tags):
            kind, match = self.labels[tag]
            counts['network'][kind if self.facts is not None else 'unknown'] += 1
            counts['denylist'][match if self.rules is not None else 'unknown'] += 1
        return counts
