---
layout: guide
lang: pt
title: "VPN nativa do iPhone: o que ela faz e o que não faz"
description: "Por que os Ajustes do iPhone aceitam seu próprio servidor IKEv2, mas não VLESS, WireGuard nem listas abertas."
entrance: open
order: 14.8
---

# VPN nativa do iPhone: o que ela faz e o que não faz

[English](iphone-built-in-vpn.md)

Você quer uma VPN no seu iPhone usando apenas a seção nativa **Ajustes → VPN** da Apple ou um perfil `.mobileconfig`, sem instalar nenhum aplicativo da App Store.

- **O que ela faz:** conecta ao **seu próprio servidor IKEv2** (por exemplo, strongSwan) adicionado manualmente ou por um perfil `.mobileconfig`, com criptografia moderna (como AES-256-GCM e SHA2-256), nome de usuário e senha (EAP), certificado ou segredo compartilhado, MOBIKE e regras sob demanda. O iPhone também aceita um perfil `.mobileconfig` para DNS criptografado (`proxy-workbench unblock share --dns`), embora o DNS sozinho não seja uma VPN.
- **O que ela não faz:** o cliente nativo da Apple não suporta `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` nem `WireGuard`. Listas abertas de servidores não conectam pelos ajustes nativos de VPN. A configuração de servidor próprio do Proxy Workbench instala Mihomo em vez de IKEv2, então o aplicativo não gera um perfil VPN `.mobileconfig` pronto. O IKEv2 também não tem disfarce de tráfego e é bloqueado facilmente em redes que filtram protocolos de VPN.

1. Se você já tem o seu próprio servidor IKEv2, abra **Ajustes → Geral → VPN e Gerenciamento de Dispositivo → VPN → Adicionar Configuração de VPN**, escolha **IKEv2**, preencha Servidor, ID Remoto, ID Local e seu login ou certificado, e ative a conexão.
2. Se o seu servidor IKEv2 fornece um arquivo `.mobileconfig`, abra-o no **Safari** (outros navegadores apenas salvam o arquivo), toque em **Permitir** e, em até 8 minutos, abra **Ajustes → Perfil Baixado → Instalar** ([Apple](https://support.apple.com/102400)).
3. Para usar nossa lista aberta de servidores ou uma chave VLESS, Trojan, Shadowsocks ou WireGuard no iPhone sem computador, instale um aplicativo gratuito da App Store: veja [Seu iPhone: uma maneira que serve](iphone.pt.md) e [Cinco aplicativos grátis para iPhone](iphone-apps.pt.md).
4. Se não puder instalar aplicativos e tiver um computador no mesmo Wi-Fi, use o proxy de uma linha no Wi-Fi ou o perfil de DNS criptografado: veja [DNS criptografado e proxy no Wi-Fi](iphone-dns-proxy.pt.md).

## Se não funcionou

- **O IKEv2 nativo fica em Conectando ou cai.** A rede pode bloquear IKEv2 (UDP 500/4500) ou o servidor usa cifras antigas removidas em versões mais novas do iOS. Mude para um protocolo disfarçado no [Hiddify ou Karing](iphone.pt.md).
- **O `.mobileconfig` baixado sumiu.** Instale-o em até 8 minutos em **Ajustes → Perfil Baixado**. Remova perfis antigos em **Ajustes → Geral → VPN e Gerenciamento de Dispositivo**.
- **Não sabe qual opção serve para o seu iPhone.** Responda a três perguntas rápidas em [Seu iPhone: uma maneira que serve](iphone.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
