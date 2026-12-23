"""Names of sites: those that a check opens, and those that have to take a way around a block."""
from __future__ import annotations

from proxy_workbench.proxies.checks import ai_services

#: Often blocked, and open to an address of a data centre. The last one is the check address of the core.
SITES = ('www.wikipedia.org', 'www.youtube.com', 'telegram.org', 'www.bbc.com', 'www.gstatic.com')
#: They take the place of a site above that refuses our question whoever asks it, see `service_sites.Sites.ours`.
SPARE = ('www.mozilla.org', 'signal.org', 'github.com')
#: The site answered and does not like who asks or how: 401, 403, 429, 451, or the page of a bot check.
REFUSALS = frozenset({'site_refused', 'site_rate_limited', 'site_captcha'})
#: Without a server only listed names take the bypass, and these sites do not work without their other names.
COMPANIONS = {
    'youtube.com': ('googlevideo.com', 'ytimg.com', 'ggpht.com', 'youtu.be', 'youtube-nocookie.com'),
    'instagram.com': ('cdninstagram.com', 'fbcdn.net'), 'facebook.com': ('fbcdn.net', 'facebook.net'),
    'x.com': ('twitter.com', 'twimg.com', 't.co'), 'twitter.com': ('x.com', 'twimg.com', 't.co'),
    'discord.com': ('discord.gg', 'discordapp.com', 'discordapp.net', 'discord.media'),
    'wikipedia.org': ('wikimedia.org',), 'telegram.org': ('t.me', 'telegram.me', 'cdn-telegram.org'),
    'bbc.com': ('bbci.co.uk', 'bbc.co.uk'), 'signal.org': ('whispersystems.org',),
}
#: Services that states block most often: the list of the phone (`listed` in native/android-vpn/engine/policy.go),
#: kept equal by a test. Without a server a name that is missing here goes directly and stays closed.
BLOCKED = tuple((
    'youtube.com youtu.be ytimg.com ggpht.com googlevideo.com youtube-nocookie.com youtubei.googleapis.com '
    'youtube.googleapis.com instagram.com cdninstagram.com facebook.com facebook.net fbcdn.net fb.com '
    'messenger.com threads.net threads.com whatsapp.com whatsapp.net x.com twitter.com t.co twimg.com '
    'discord.com discord.gg discordapp.com discordapp.net discord.media telegram.org telegram.me t.me '
    'telegra.ph telesco.pe signal.org whispersystems.org viber.com snapchat.com linkedin.com licdn.com '
    'soundcloud.com sndcdn.com medium.com patreon.com quora.com roblox.com rbxcdn.com bbc.com bbc.co.uk '
    'bbci.co.uk dw.com svoboda.org rferl.org currenttime.tv voanews.com meduza.io theins.ru novayagazeta.eu '
    'torproject.org proton.me protonvpn.com openai.com chatgpt.com oaistatic.com oaiusercontent.com sora.com '
    'anthropic.com claude.ai claude.com gemini.google.com aistudio.google.com notebooklm.google.com '
    'grok.com x.ai perplexity.ai deepseek.com midjourney.com mistral.ai copilot.microsoft.com copilot.com '
    'spotify.com scdn.co notion.so notion.com canva.com grammarly.com').split())


def domains(sites):
    """The names that have to take the bypass so that the listed sites work."""
    found = {}
    for site in sites:
        base = site.removeprefix('www.')
        for name in (base, *COMPANIONS.get('.'.join(base.split('.')[-2:]), ()), *ai_services.hosts(site)):
            found[name] = None
    return list(found)
