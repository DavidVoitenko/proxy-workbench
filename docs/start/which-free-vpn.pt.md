---
layout: guide
lang: pt
title: "Qual VPN grátis escolher: comparação honesta"
description: "Compare listas abertas de servidores, planos grátis de VPNs conhecidas, Tor, Psiphon e seu próprio servidor com links oficiais e limites claros."
entrance: open
order: 69
---

# Qual VPN grátis escolher: comparação honesta

[English](which-free-vpn.md)

Nenhuma VPN grátis serve para tudo, porque servidores custam dinheiro e cada opção gratuita cobra seu preço em privacidade, limites ou estabilidade. Escolha abaixo o tipo que combina com o que você realmente precisa.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

| Tipo | Pontos fortes | Limites e riscos | Melhor para |
| --- | --- | --- | --- |
| **Servidores públicos abertos** (Proxy Workbench, [VPN Gate](https://www.vpngate.net/)) | Grátis, sem conta, clientes de código aberto ([Conectar](connect.pt.md), [nota sobre VPN Gate](vpn-gate.pt.md)) | Mantidos por desconhecidos que veem seu IP e os nomes dos sites; servidores aparecem e somem | Leitura aberta e vídeos sem login |
| **Planos grátis de serviços conhecidos** ([Proton VPN Free](https://protonvpn.com/free-vpn), [Windscribe Free](https://windscribe.com/features/use-for-free), [Cloudflare WARP](https://www.cloudflare.com/application/terms/)) | Políticas publicadas e servidores gerenciados; o Proton Free oferece dados ilimitados em 1 aparelho, sem anúncios e com apps de código aberto; o Windscribe Free oferece 10 GB/mês com e-mail (2 GB sem) em 10 países | Conta obrigatória nos planos de VPN, limites de aparelho/dados/país; o Cloudflare WARP não troca de país e vê seu IP real quando usado sozinho | Uso diário dentro desses limites se você confia na empresa |
| **[Tor](https://www.torproject.org/)** ([manual](https://tb-manual.torproject.org/)) | Grátis, código aberto, rede voluntária com vários saltos para nenhum servidor sozinho ver seu IP e o site ao mesmo tempo; [pontes](https://tb-manual.torproject.org/bridges/) ajudam em redes rígidas | Mais lento pela própria estrutura, ruim para jogos ou chamadas, muitas verificações em sites (CAPTCHAs) | Navegação focada em privacidade |
| **[Psiphon](https://psiphon.ca/)** | Grátis, código aberto, sem conta; alterna automaticamente entre VPN, SSH e proxy HTTP | A versão grátis mostra anúncios e foca em acesso, não em anonimato | Acesso rápido quando protocolos VPN comuns estão bloqueados |
| **Seu próprio servidor (VPS)** ([guia](buy-own-vpn.pt.md), [configuração](own-server.pt.md)) | IP dedicado, conexão mais estável, bom para contas e e-mail; nenhum desconhecido vê seu tráfego (o provedor de hospedagem vê cobrança e tráfego) | Custa cerca de US$ 2 a 7 ou € 2 a 7 por mês, exige configuração breve, um país por servidor | Trabalho diário, cuidado com banco e contas privadas |

O Proxy Workbench funciona com servidores públicos abertos, Tor, Cloudflare WARP, sua própria cópia do Psiphon e seu próprio servidor em um único app de código aberto ([Tor e WARP](../vpn/tor-and-warp.md)).

## Como escolher com segurança

1. Decida se você só precisa de sites abertos e vídeos, ou de contas, e-mail e trabalho.
2. Combine essa necessidade com uma linha acima: não use servidores abertos de desconhecidos para senhas ou banco ([É seguro?](is-it-safe.pt.md)).
3. Baixe apenas do site oficial e confira as somas SHA-256 quando disponíveis ([avisos de download](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Depois de conectar, veja o que os sites realmente enxergam em [vpn-check](https://proxyworkbench.com/vpn-check.pt.html) e leia [proxy, VPN, Tor ou DNS](vpn-proxy-tor-dns.pt.md).

## Por que algumas VPNs grátis são arriscadas?

Manter servidores custa dinheiro. Se um serviço não explica como é financiado (planos pagos, financiamentos, anúncios ou servidores voluntários), desconfie da política de privacidade, das permissões e do rastreamento.

## Tor é a mesma coisa que uma VPN?

Não. O Tor passa o tráfego do navegador por vários servidores voluntários para que nenhum deles veja ao mesmo tempo quem você é e qual site você abre, enquanto uma VPN comum envia o tráfego por um servidor em que você confia.

## Quando alugar seu próprio servidor é melhor do que qualquer VPN grátis?

Quando você precisa do mesmo país todo dia, de vídeo ou chamadas estáveis, ou de acesso a contas e e-mail sem dividir um endereço IP com desconhecidos.

## Se não funcionou

- **Nada conecta em uma rede rígida.** Tente pontes do Tor ([detalhes](../vpn/tor-and-warp.md)) ou leia [Só sites aprovados abrem](allowed-sites-only.pt.md).
- **Os sites continuam mostrando CAPTCHAs.** Saídas compartilhadas geram verificações extras; troque de servidor ou use [seu próprio servidor](own-server.pt.md).
- **Não sabe quem vê seu tráfego.** Compare todos os caminhos em [proxy, VPN, Tor ou DNS](vpn-proxy-tor-dns.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
