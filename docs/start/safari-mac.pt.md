---
layout: guide
lang: pt
title: "Use o Safari no Mac pelo Proxy Workbench"
description: "Direcione o Safari pelo Proxy Workbench usando o proxy do sistema do macOS, sem extensão de navegador."
entrance: open
order: 41
---

# Use o Safari no Mac pelo Proxy Workbench

[English](safari-mac.md)

Você navega no Safari no Mac e quer que ele passe pelo Proxy Workbench, porque a nossa extensão funciona no Chrome e no Firefox, e não no Safari.

Precisa do aplicativo? [Instale no seu Mac](mac.md).

1. Abra o Proxy Workbench no Mac, escolha **Internet** à esquerda e pressione **Conectar**.
2. Espere aparecer **Você está conectado** ou **Ativado, sem servidor**. No modo padrão **Navegador e a maioria dos programas**, o Proxy Workbench define o proxy HTTP e HTTPS do macOS no seu serviço de rede ativo, e o Safari passa a usá-lo automaticamente ([ajustes de proxy da Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Se o macOS pedir sua senha de administrador para alterar os ajustes de proxy da rede, confirme na janela do sistema.
4. Abra o Safari e confira qual endereço os sites veem ([Confira a velocidade e o endereço](check-connection.pt.md)). Quando o aplicativo mostrar **Ativado, sem servidor**, os sites continuam vendo o seu próprio endereço.
5. Quando terminar, pressione **Desconectar** no aplicativo ou na barra de menus do Mac ao lado do relógio. O Proxy Workbench restaura os ajustes de proxy anteriores do macOS.

Não digite senhas nem abra o banco usando servidores grátis de desconhecidos ([É seguro?](is-it-safe.pt.md)).

## Se não funcionou

- **O Safari ignora o proxy ou mostra o seu país antigo.** Confira a [Retransmissão Privada do iCloud](https://support.apple.com/en-us/102602) em **Ajustes do Sistema → Conta Apple → iCloud → Retransmissão Privada** e pause-a enquanto usa o Proxy Workbench, ou ative [**Todo o computador**](whole-computer.pt.md).
- **Você quer conferir o que o macOS aplicou.** No Safari, abra **Safari → Ajustes → Avançado → Proxies → Alterar Ajustes** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Outra VPN já está ligada.** Desconecte-a ou siga [Manter outra VPN ligada enquanto navega](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **Sem internet depois de uma falha.** Abra o Proxy Workbench de novo para restaurar os ajustes ou veja [Recuperar a internet após uma VPN](fix-internet.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
