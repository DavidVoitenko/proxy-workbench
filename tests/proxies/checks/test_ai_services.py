"""AI services: the rule of each one on answers recorded on 2026-12-22, and what the connection does with it.

The answers came from the services themselves, without an account, directly and through public exits in
other countries. Only the parts that a rule reads are kept. No test uses the network.
"""
import asyncio
import contextlib
import http.client
import io
import json
import unittest
from unittest import mock
from urllib.parse import urlsplit

from proxy_workbench.proxies.checks import ai_services as ai, probe_config, service_catalog as servicecatalog
from proxy_workbench.cli import parser as cli_parser
from proxy_workbench.unblock.diagnosis import blocked_sites, diagnose_net as net
from proxy_workbench.unblock.terminal import cli, texts as service_texts
from proxy_workbench.unblock.service import proxies as service_proxies, sites as service_sites
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_unblock_service import link


HTML, JSON = 'text/html', 'application/json'
QUICK = (403, {'cf-mitigated': 'challenge', 'Content-Type': HTML}, '<!DOCTYPE html><html><head><title>Just a moment...</title>')
KEY = (401, {'Content-Type': JSON}, '{"error": {"message": "Missing bearer authentication in header", "type": "invalid_request_error"}}')
NO_COUNTRY = (403, {'Content-Type': JSON}, '{"error":{"code":"unsupported_country_region_territory","message":'
              '"Country, region, or territory not supported","param":null,"type":"request_forbidden"}}')
VPN = (403, {'Content-Type': HTML}, '<p>Unable to load site</p><p>Please try again later. If you are using a VPN, try turning it off.')
AWAY = (302, {'Location': 'https://claude.com/app-unavailable-in-region#_', 'Content-Type': HTML}, '<h1>302 Found</h1>')
FORBIDDEN = (403, {'Content-Type': JSON}, '{ "error": { "type": "forbidden", "message": "Request not allowed" } }')
REGION = (403, {'Content-Type': HTML}, '<html><body><p>This service is not available in your region.</p>')
BLOCKED = (403, {'Content-Type': HTML}, '<title>Attention Required! | Cloudflare</title><h1>Sorry, you have been blocked</h1>')
BANNED = (403, {'Content-Type': HTML}, '<p>The owner of this website (x) has banned the country or region your IP address is in (XX)')
PAGE = (200, {'Content-Type': HTML}, '<title>Page</title>')
#: What the services answered where all of them work: directly, and through an exit in the United States.
OPEN = {
    'https://api.openai.com/v1/models': KEY, 'https://chatgpt.com/': PAGE,
    'https://claude.ai/robots.txt': (200, {'Content-Type': 'text/plain'}, 'User-Agent: ia_archiver\nAllow: /$\nDisallow: /'),
    'https://api.anthropic.com/v1/models': (401, {'Content-Type': JSON}, '{"type":"error","error":{"type":"authentication_error"}}'),
    'https://gemini.google.com/': PAGE,
    'https://copilot.microsoft.com/c/api/user?api-version=2': (200, {'Content-Type': JSON}, '{"id":"x","regionCode":"PL"}'),
    'https://grok.com/': PAGE, 'https://www.perplexity.ai/': (200, {'Content-Type': HTML}, '<title>Perplexity</title>'),
    'https://chat.deepseek.com/api/v0/client/settings': (200, {'Content-Type': JSON}, '{"code":0,"msg":"","data":{}}'),
    'https://www.midjourney.com/': QUICK, 'https://chat.mistral.ai/': QUICK,
    'https://api.mistral.ai/v1/models': (401, {'Content-Type': JSON}, '{"detail":"Missing or unsupported credentials"}'),
}
TRACE = 'https://www.cloudflare.com/cdn-cgi/trace'
IDS = ('chatgpt', 'claude', 'gemini', 'copilot', 'grok', 'perplexity', 'deepseek', 'midjourney', 'mistral')


class Recorded(net.Network):
    """The recorded answers, read by the same code as real ones. A missing address does not answer."""

    def __init__(self, country='PL', **changes):
        trace = (200, {'Content-Type': 'text/plain'}, f'fl=1\nip=192.0.2.1\nloc={country}\ntls=TLSv1.3\n') if country else None
        self.answers, self.asked = {**OPEN, TRACE: trace, **changes.pop('answers', {})}, []

    async def visit(self, ip, port, name, *, timeout=5.0, ask=None, **_):
        ask = ask or net.Ask()
        url = f'https://{name}{ask.path}'
        self.asked.append((ask.method, url))
        answer = self.answers.get(url)
        if answer is None:
            return net.Visit('timeout')
        status, fields, body = answer
        headers = http.client.HTTPMessage()
        for key, value in fields.items():
            headers[key] = value
        body = b'' if ask.method == 'HEAD' else body.encode()
        return net.Visit('ok', 'ok', net._inspect(status, headers, body, 'complete', 500, False, True, ask.find))


def codes(network, *names):
    sites = service_sites.clean(names or ['ai'])
    found = asyncio.run(service_sites.visits(network, sites, 1))
    return {ai.service(site).preset_id: code for site, code in found.items()}


class Rules(unittest.TestCase):
    def test_all_work_from_a_supported_country(self):
        network = Recorded()
        self.assertEqual(codes(network), dict.fromkeys(IDS))
        self.assertEqual(len(network.asked), len(set(network.asked)), 'every address is asked once')

    def test_a_service_that_names_the_country(self):
        for name, url, answer in (('chatgpt', 'https://api.openai.com/v1/models', NO_COUNTRY),
                                  ('claude', 'https://claude.ai/robots.txt', AWAY), ('grok', 'https://grok.com/', REGION),
                                  ('midjourney', 'https://www.midjourney.com/', BANNED)):
            network = Recorded(answers={url: answer})
            self.assertEqual(codes(network, name), {name: 'site_country'}, name)
        # ChatGPT shows its page in such a country all the same, and is not asked for it after a refusal.
        network = Recorded(answers={'https://api.openai.com/v1/models': NO_COUNTRY})
        codes(network, 'chatgpt')
        self.assertEqual(network.asked, [('GET', 'https://api.openai.com/v1/models')])

    def test_the_published_list_decides_where_the_answer_does_not_name_the_country(self):
        for country, closed in (('PL', set()), ('HK', set()), ('SY', {'gemini', 'mistral'}), ('CN', {'gemini', 'copilot'}),
                                ('IR', {'gemini', 'perplexity', 'mistral'}), ('BY', {'gemini'})):
            found = codes(Recorded(country))
            self.assertEqual({name for name, code in found.items() if code == 'site_country'}, closed, country)
        self.assertEqual(codes(Recorded(None), 'gemini', 'grok'), dict(gemini='site_unclear', grok=None))

    def test_a_refused_address_is_not_a_refused_country(self):
        for name, url, answer, code in (
                ('chatgpt', 'https://chatgpt.com/', VPN, 'site_refused'),
                ('claude', 'https://api.anthropic.com/v1/models', FORBIDDEN, 'site_refused'),
                ('perplexity', 'https://www.perplexity.ai/', QUICK, 'site_captcha'), ('grok', 'https://grok.com/', QUICK, 'site_captcha'),
                ('midjourney', 'https://www.midjourney.com/', BLOCKED, 'site_refused'),
                ('mistral', 'https://chat.mistral.ai/', BLOCKED, 'site_refused'),
                ('chatgpt', 'https://chatgpt.com/', (429, {}, ''), 'site_rate_limited')):
            self.assertEqual(codes(Recorded(answers={url: answer}), name), {name: code}, (name, answer))

    def test_down_silent_and_not_known(self):
        self.assertEqual(codes(Recorded(answers={'https://grok.com/': (503, {}, '')}), 'grok'), dict(grok='site_error'))
        self.assertEqual(codes(Recorded(answers={'https://grok.com/': None}), 'grok'), dict(grok='site_unreachable'))
        self.assertEqual(codes(Recorded(answers={'https://chat.deepseek.com/api/v0/client/settings': PAGE}), 'deepseek'),
                         dict(deepseek='site_unclear'))

    def test_an_ordinary_site_keeps_the_ordinary_visit(self):
        network = Recorded(answers={'https://example.org/': PAGE})
        self.assertEqual(asyncio.run(service_sites.visits(network, ['example.org'], 1)), {'example.org': None})
        self.assertEqual(network.asked, [('GET', 'https://example.org/')])

    def test_every_code_has_words(self):
        for code in ('site_country', 'site_unclear', 'site_refused', 'site_captcha', 'site_rate_limited', 'site_error', 'site_unreachable'):
            self.assertIn(code, service_texts.TEXT)
        self.assertLessEqual({item.code for preset in ai.services() for item in preset.access.refusals}, set(service_texts.TEXT))


class Definitions(unittest.TestCase):
    def test_short_names_and_addresses(self):
        self.assertEqual(tuple(preset.preset_id for preset in ai.services()), IDS)
        self.assertEqual(service_sites.clean(['ChatGPT', 'https://chatgpt.com/c/1', 'gpt', 'example.org']), ['chatgpt.com', 'example.org'])
        self.assertEqual(len(service_sites.clean(['ai', *(f'n{number}.test' for number in range(8))])), 17)
        with self.assertRaisesRegex(UnblockError, 'too_many_sites'):
            service_sites.clean(['ai', *(f'n{number}.test' for number in range(9))])
        for site, name in (('www.perplexity.ai', 'perplexity'), ('copilot.com', 'copilot'), ('chat.openai.com', 'chatgpt'),
                           ('openai.com', None), ('notclaude.ai', None)):
            preset = ai.service(site)
            self.assertEqual(preset and preset.preset_id, name, site)

    def test_a_bypass_takes_every_address_that_a_rule_asks(self):
        for preset in ai.services():
            names = blocked_sites.domains([preset.access.site, *blocked_sites.BLOCKED])
            for probe in preset.probes:
                host = urlsplit(probe.url).hostname
                self.assertTrue(any(host == name or host.endswith('.' + name) for name in names), host)

    def test_only_these_presets_carry_an_access_rule_and_others_keep_their_digest(self):
        catalog = servicecatalog.load_catalog()
        self.assertEqual({preset.preset_id for preset in catalog.presets if preset.access}, set(IDS))
        self.assertNotIn('access', catalog.preset('google-204').definition())
        pinned = servicecatalog.PinnedSet.from_dict(json.loads(json.dumps(catalog.resolve('ai').to_dict())))
        self.assertEqual(pinned.preset('grok').access, catalog.preset('grok').access)
        self.assertFalse(servicecatalog.preview_update(catalog, pinned).has_changes)

    def test_a_wrong_rule_is_refused(self):
        for change in (dict(refusals=[dict(marker='Upper', code='site_country')]), dict(refusals=[dict(marker='x', code='other')]),
                       dict(outside=['Poland']), dict(outside_decides=True, outside=[]), dict(outside_source=None), dict(more=1),
                       dict(terms_en=None)):
            data = servicecatalog.load_manifest()
            preset = next(item for item in data['presets'] if item['id'] == 'chatgpt')
            preset['access'].update(change)
            with self.assertRaises(servicecatalog.CatalogError, msg=change):
                servicecatalog.parse_catalog(data)

    def test_the_proxy_check_takes_the_same_questions(self):
        def targets(*words):
            args = cli_parser.parser().parse_args(['run', *words])
            return [(row['method'], row['url']) for row in probe_config.target_config(args)['targets']]
        self.assertEqual(targets('--service', 'grok', '--service', 'gpt'), [
            ('HEAD', 'https://grok.com/'), ('GET', 'https://api.openai.com/v1/models'), ('HEAD', 'https://chatgpt.com/')])
        self.assertEqual({url for _, url in targets('--service', 'ai')}, set(OPEN))
        self.assertEqual(targets('--service', 'youtube-204'), [('GET', 'https://www.youtube.com/generate_204')])
        with self.assertRaisesRegex(ValueError, 'nothing'):
            targets('--service', 'nothing')
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            targets('--service', 'ai', '--url', 'https://example.org/')
        self.assertEqual([row['url'] for row in service_proxies._targets('claude.ai')],
                         ['https://claude.ai/robots.txt', 'https://api.anthropic.com/v1/models'])
        self.assertEqual([row['url'] for row in service_proxies._targets('example.org')], ['https://example.org/'])


class Connection(base.Case):
    def look(self, answers, seen=None):
        def fake(found, nodes, sites, options, stopped, want, in_order=False):
            if seen is not None:
                seen.extend(node.name for node in nodes)
            for node in nodes:
                found.keep(node, answers[node.name])
                found._show(answers[node.name])
            return [node for node in nodes if not any(answers[node.name].values())]
        return mock.patch.object(service_sites.Sites, '_look', fake)

    def keys(self, **countries):
        self.ok('add', text='\n'.join(link(name, 444 + index) for index, name in enumerate(countries)))
        ids = {row['name']: row['id'] for row in self.ok('state')['nodes']}
        self.service.private.set(countries={ids[name]: code for name, code in countries.items() if code})

    def test_a_page_about_the_country_is_not_open(self):
        self.keys(One='', Two='')
        with self.look(dict(One={'chatgpt.com': 'site_country'}, Two={'chatgpt.com': None})):
            self.ok('start', must_open=['chatgpt'], system_proxy=False)
            self.phase('connected')
        self.assertEqual([node.name for node in self.sessions[0].nodes], ['Two'])
        self.assertEqual(self.ok('state')['options']['must_open'], ['chatgpt.com'])
        shown = {node['name']: node['checks'] for node in self.ok('state')['nodes']}
        self.assertEqual(shown['One'], [dict(site='chatgpt.com', ok=False, code='site_country', service='chatgpt')])

    def test_exits_in_supported_countries_come_first(self):
        self.keys(One='HK', Two='', Three='NL')
        works = dict.fromkeys(('One', 'Two', 'Three'), {'claude.ai': None})
        seen = []
        with self.look(works, seen):
            self.ok('start', must_open=['claude'], system_proxy=False)
            self.phase('connected')
        self.assertEqual(seen, ['Three', 'Two', 'One'])
        self.assertEqual([node.name for node in self.sessions[0].nodes], ['Three', 'Two', 'One'])

    def test_one_address_is_kept_while_it_works(self):
        self.keys(One='')
        for sites, asked, used in ((['claude'], {}, 'fallback'), (['claude'], dict(strategy='balance'), 'balance'),
                                   (['example.org'], dict(strategy='auto'), 'auto')):
            settings = {**self.service.options(), 'must_open': service_sites.clean(sites), **asked}
            self.assertEqual({**settings, **self.service.sites.steady(settings)}['strategy'], used)
        with self.look(dict(One={'claude.ai': None})):
            self.ok('start', must_open=['claude'], system_proxy=False)
            self.phase('connected')
        self.assertEqual((self.sessions[0].options.strategy, self.ok('state')['options']['strategy']), ('fallback', 'auto'))

    def test_a_look_from_here_changes_nothing(self):
        network = Recorded(answers={'https://grok.com/': REGION})
        with mock.patch.object(service_sites.Sites, 'direct', staticmethod(lambda: network)):
            found = self.job('sites.check', sites=['grok', 'claude'])['result']
        self.assertEqual(found, dict(through=False, country='PL', checks=[
            dict(site='grok.com', ok=False, code='site_country', service='grok'),
            dict(site='claude.ai', ok=True, code=None, service='claude')]))
        self.assertEqual((self.sessions, self.adapter.writes), ([], []))
        self.assertEqual(self.act('sites.check', sites=['localhost'], wait=True)['ok'], False)

    def test_the_page_gets_names_terms_and_notes(self):
        reply = self.ok('ai.services')
        self.assertEqual([row['id'] for row in reply['services']], list(IDS))
        self.assertEqual({row['id'] for row in reply['services'] if row['terms']}, {'chatgpt', 'claude'})
        self.assertEqual([row['id'] for row in reply['notes']], ['address', 'terms', 'free'])


class Terminal(unittest.TestCase):
    def test_for_and_check(self):
        args = cli._parser().parse_args(['up', '--for', 'ai', '--for', 'claude', '--must-open', 'example.org'])
        self.assertEqual((args.services, args.must_open), (['ai', 'claude'], ['example.org']))
        self.assertEqual(cli._parser().parse_args(['check']).site, ['ai'])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises((SystemExit, Exception)):
            cli._parser().parse_args(['up', '--for', 'nothing'])


if __name__ == '__main__':
    unittest.main()
