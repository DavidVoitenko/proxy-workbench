---
layout: guide
lang: pt
title: "Migrar de outro aplicativo de VPN"
description: "Traga links de servidores, assinaturas e exceções de sites compatíveis para o Proxy Workbench."
entrance: both
order: 4.5
---

# Migrar de outro aplicativo de VPN

[English](move-from-another-app.md)

Você está mudando para o Proxy Workbench a partir de outro aplicativo de VPN ou proxy e quer trazer seus servidores e listas de sites sem quebrar a conexão.

**O que é transferido:** links (`vless://`, `vmess://`, `ss://` incluindo Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` do AmneziaVPN), assinaturas `https://`, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, arquivos `.conf` do WireGuard/AmneziaWG, listas Base64 e `.pwopen`.

**O que não é transferido:** OpenVPN (`.ovpn`), IKEv2, SoftEther e aplicativos de VPN paga fechados que só entram com e-mail e senha. Se um provedor oferecer um arquivo `.conf` do WireGuard no painel da conta, você pode importar esse arquivo em vez disso.

1. No seu aplicativo antigo (como Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard ou AmneziaVPN), copie os links dos servidores ou a URL da assinatura, ou exporte o arquivo de configuração. Mantenha suas chaves em sigilo.
2. Desconecte e feche o aplicativo de VPN antigo para que os dois não entrem em conflito ([Como desativar ou remover qualquer VPN](turn-off-vpn.pt.md)).
3. Abra o Proxy Workbench, vá em **Internet** e pressione **Tenho meu próprio proxy**.
4. Cole seus links ou a assinatura `https://`, ou pressione **O que mais serve? → Abrir o arquivo** para carregar um arquivo `.conf`, YAML ou JSON. No Android, abra **Mais → Meu servidor ou proxy**, depois cole ou toque em **Escanear um código QR** ou **Abrir um arquivo**.
5. Pressione **Verificar e conectar**. Se você tinha exceções de sites diretos (como seu banco), adicione-as em **Todos os métodos e ajustes → Escolher quais sites usam a conexão → Todos, exceto** ([Escolher o que passa pela VPN](whole-computer.pt.md)).

## Se não funcionou

- **O aplicativo não reconhece o arquivo.** Configurações `.ovpn`, IKEv2 e SoftEther não são compatíveis com o nosso motor. Veja se o seu provedor fornece uma exportação VLESS, Shadowsocks ou WireGuard.
- **Nenhum servidor responde.** Confira se a VPN antiga está totalmente desligada e se a sua chave não expirou ([Conecte seu servidor](i-have-a-key.pt.md)).
- **Mudando o próprio Proxy Workbench para outro computador.** Use [Mude para outro computador](new-computer.pt.md) em vez disso.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
