---
layout: guide
lang: pt
title: "VPN grátis para Linux sem cadastro"
description: "Execute o Proxy Workbench no Linux por AppImage, instalação com um comando ou CLI, com regras por programa e suporte a servidores sem tela."
entrance: open
order: 64
---

# VPN grátis para Linux sem cadastro

[English](free-vpn-linux.md)

O Proxy Workbench é uma VPN grátis e de código aberto (AGPL-3.0-only) para desktops e servidores Linux, sem conta e sem anúncios. Use o AppImage, o instalador com um comando ou a CLI no terminal para direcionar o navegador, um programa específico ou a máquina inteira.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

## Como instalar e conectar no Linux

1. Baixe o AppImage para Linux na [página de download](https://proxyworkbench.com/download.pt.html) e confira com `sha256sum 'FILE'`. Ou instale com um comando: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([detalhes](connect.pt.md#one-command)).
2. Se usar o AppImage direto, execute `chmod u+x 'FILE'` e inicie o arquivo. O app abre no navegador.
3. Escolha **Internet** à esquerda e pressione **Conectar**.
4. Leia o aviso inicial sobre servidores grátis e escolha **Entendi, conectar** ou **Só sem servidores de outros** para pulá-los.
5. Para ferramentas de terminal e apps que ignoram o proxy do sistema, ative [**Todo o computador**](whole-computer.pt.md) e confirme o aviso do `polkit`/`pkexec`.

Servidores grátis são mantidos por desconhecidos: evite senhas, banco e chaves de trabalho neles ([É seguro?](is-it-safe.pt.md)). Se preferir uma janela WireGuard no desktop, veja [WireGuard no Linux com janela](wireguard-linux-window.pt.md).

## Funciona em servidor Linux sem tela?

Sim. Com kernel 5.12 ou mais recente, `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` encaminha o servidor inteiro pelo seu endereço e mantém a porta SSH acessível. Passos completos e configuração do `systemd`: [Enviar todo o Linux por um endereço](linux-whole-system.pt.md).

## Posso enviar só um programa Linux pela VPN?

Sim. No app para computador, escolha **Só estes programas pela VPN** em **Escolher quais sites usam a conexão → Programas** e ative **Todo o computador**. No terminal, passe `--device --only-app /path/to/program` ([detalhes](whole-computer.pt.md#só-alguns-programas)).

## Como desinstalar o Proxy Workbench sem deixar sobras?

Execute `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` para remover o app mantendo seus dados, depois de restaurar os ajustes de proxy do sistema. Veja [Remover o aplicativo](remove-the-app.pt.md) se precisar limpar algo manualmente.

## Se não funcionou

- **O botão Todo o computador está oculto.** Instale `polkit` (`pkexec` em algumas distribuições) e reinicie o app.
- **Outra VPN (WireGuard, Tailscale) está ativa.** O `--device` recusa sobrescrevê-la; desconecte-a primeiro ou use o modo só para navegador.
- **O AppImage não abre.** Confira `chmod u+x 'FILE'` e se o sistema tem suporte a FUSE, ou tente a CLI no terminal.
- **Servidores grátis caem com frequência.** Para servidores diários ou máquinas de trabalho, [seu próprio servidor](own-server.pt.md) é mais estável.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
