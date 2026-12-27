---
layout: guide
lang: pt
title: "WireGuard no Linux com janela"
description: "Conecte seu arquivo .conf do WireGuard ou AmneziaWG na janela do Proxy Workbench no Linux."
entrance: expert
order: 37
---

# WireGuard no Linux com janela

[English](wireguard-linux-window.md)

Você tem um arquivo `.conf` do WireGuard no Linux e quer conectar pela janela do Proxy Workbench em vez de rodar `wg-quick` manualmente.

O Proxy Workbench já oferece duas formas de usar um arquivo `.conf` no Linux: colar o conteúdo na janela **Internet** (funciona com WireGuard e AmneziaWG) ou registrar um perfil temporário no NetworkManager.

1. Abra o Proxy Workbench no Linux e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Abra o arquivo `.conf` em um editor de texto e copie todo o conteúdo (`[Interface]` e `[Peer]`). Se preferir ler o arquivo uma vez pelo terminal, execute `proxy-workbench unblock add --file tunnel.conf` e pule a etapa 3.
3. Pressione **Tenho meu próprio proxy**, cole o conteúdo no campo e pressione **Verificar e conectar**.
4. Espere aparecer **Você está conectado**. Para passar pelo WireGuard também os aplicativos fora do navegador, abra **Todos os métodos e ajustes** e ative **Todo o computador** (veja [Escolher o que passa pela VPN](whole-computer.pt.md)).
5. Pressione **Desconectar** quando quiser voltar à sua internet normal.

## Modo nativo do NetworkManager (sem colar chaves)

Se você quiser que o NetworkManager do Linux cuide do túnel sem colar chaves em uma caixa de texto, inicie o Desktop com `PROXY_WORKBENCH_HOST_VPN=1` (precisa de NetworkManager, `nmcli`, `busctl` com JSON e PyGObject). Desative o acesso LAN ao gateway, abra **Gateway → WireGuard temporário**, digite o caminho completo do seu arquivo `.conf` (permissões `0400` ou `0600`), depois pressione **Revisar o registro → Registrar perfil** e **Rever ligação → Ligar VPN**. Requisitos completos: [guia de perfil WireGuard](../vpn/wireguard-profile.md) (em russo).

## Se não funcionou

- **O texto não é reconhecido.** Confira se você copiou tanto `[Interface]` (`PrivateKey`, `Address`) quanto `[Peer]` (`PublicKey`, `Endpoint`) por completo.
- **Todo o computador está oculto no Linux.** Instale `polkit` (`pkexec`) e reinicie o Proxy Workbench.
- **O WireGuard temporário recusa o arquivo.** Execute `chmod 600 file.conf`, desative o acesso LAN ao gateway e remova comandos `PreUp`/`PostUp` ou campos do AmneziaWG. Para AmneziaWG, use as etapas da aba **Internet** acima.
- **Mantenha as chaves em segredo.** Nunca envie um arquivo `.conf` ou as chaves dele em chats ou relatórios públicos.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
