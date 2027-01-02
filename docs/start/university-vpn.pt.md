---
layout: guide
lang: pt
title: "VPN da universidade e Proxy Workbench juntos"
description: "Mantenha a VPN do campus ligada para sites de estudo enquanto o Proxy Workbench abre outros sites no navegador."
entrance: open
order: 38
---

# VPN da universidade e Proxy Workbench juntos

[English](university-vpn.md)

Você precisa manter a VPN da universidade aberta para portais do campus e periódicos da biblioteca, e ao mesmo tempo abrir outros sites pelo Proxy Workbench sem que uma VPN atrapalhe a outra.

1. Primeiro confira as regras de rede da sua universidade ([Posso usar o Proxy Workbench no trabalho?](use-at-work.pt.md)). Conecte a VPN da universidade como de costume.
2. Abra o Proxy Workbench e vá para **Internet → Todos os métodos e ajustes → Escolher quais sites usam a conexão**.
3. Escolha **Navegador e a maioria dos programas** e deixe **Todo o computador** desligado. Assim o Proxy Workbench usa o proxy do sistema e mantém o túnel da universidade intacto.
4. Escolha **Todos, exceto**, digite os domínios da universidade um por linha (portal, e-mail, biblioteca) e pressione **Salvar**. Esses sites vão direto pela VPN da universidade.
5. Volte para **Internet** e pressione **Conectar**. Se você tentou **Todo o computador** e houve conflito, pressione **Conectar só o navegador**. Se um aviso alertar sobre outra VPN, pressione **Informar os sites de trabalho** para revisar a sua lista.

Deixe **Sempre ocultar meu endereço** desligado enquanto usar exceções de sites: quando essa opção está ligada, as exceções são ignoradas.

Nunca envie contas da universidade, provas ou recursos internos por servidores gratuitos de estranhos ([É seguro?](is-it-safe.pt.md)). No Windows e no Linux, você também pode deixar um app de fora em **Apps sem VPN** ([Um programa pela VPN](one-program.pt.md)); no macOS, use a lista de sites acima.

## Se não funcionou

- **O portal do campus pede login de novo ou recusa o endereço.** Adicione todos os subdomínios da universidade em **Todos, exceto**, salve e recarregue a página.
- **A VPN da universidade bloqueia alterações no proxy local.** Fale com o suporte de TI do campus. Não tente contornar as regras de rede gerenciadas.
- **O conflito continua.** Siga [Manter outra VPN ligada enquanto navega](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) ou confira [Conectado, mas nada abre](connected-but-nothing-opens.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
