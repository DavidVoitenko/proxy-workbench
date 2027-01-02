---
layout: guide
lang: pt
title: "VPN Gate e servidores públicos gratuitos"
description: "O Proxy Workbench não inclui servidores do VPN Gate; veja como conectar à nossa própria lista de servidores gratuitos."
entrance: open
order: 42
---

# VPN Gate e servidores públicos gratuitos

[English](vpn-gate.md)

Você está procurando servidores voluntários gratuitos como o [VPN Gate](https://www.vpngate.net/) (projeto da Universidade de Tsukuba) ou tentando abrir um arquivo `.ovpn` do VPN Gate no Proxy Workbench.

O Proxy Workbench **não** inclui servidores do VPN Gate e não abre perfis `.ovpn`, SoftEther, L2TP/IPsec nem MS-SSTP. Em vez disso, ele usa o próprio catálogo de servidores públicos gratuitos (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 e outros), atualizado a cada 3 horas na [página de servidores](https://proxyworkbench.com/servers.pt.html).

1. Abra o Proxy Workbench, vá para **Internet** e pressione **Conectar**. Permita servidores gratuitos uma vez com **Entendi, conectar**.
2. Precisa do Japão ou de outro país? Pressione **País** (no Android: **Países**), digite o nome do país ou `JP` e selecione-o ([Escolha um país](choose-country.pt.md)).
3. Para ver quais países estão respondendo agora, confira a [página de servidores](https://proxyworkbench.com/servers.pt.html).
4. Se você precisa especificamente dos servidores SoftEther, OpenVPN ou L2TP/IPsec do VPN Gate, baixe-os direto em [vpngate.net](https://www.vpngate.net/) e use um cliente compatível com esses protocolos.

Tanto os servidores voluntários do VPN Gate quanto os nossos servidores públicos gratuitos são mantidos por estranhos, que podem ver quais sites você abre. Nunca os use para senhas ou banco online ([É seguro?](is-it-safe.pt.md)).

## Se não funcionou

- **Um arquivo `.ovpn` é recusado.** O Proxy Workbench não aceita OpenVPN nem SoftEther. Use os nossos servidores gratuitos integrados ou abra os arquivos do VPN Gate no cliente recomendado.
- **Nenhum servidor funcionando no país desejado.** Pressione **Buscar mais** (no Android: **Continuar procurando**) ou escolha um país próximo que esteja respondendo agora.
- **Você precisa de um servidor estável todos os dias.** Servidores públicos gratuitos vão e voltam; considere usar [seu próprio servidor](own-server.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
