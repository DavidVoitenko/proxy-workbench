---
layout: guide
lang: pt
title: "Controle o Proxy Workbench pelo terminal"
description: "Conecte, verifique o status e os sites e desconecte sem abrir a janela do aplicativo."
entrance: expert
order: 35
---

# Controle o Proxy Workbench pelo terminal

[English](terminal-control.md)

Você quer conectar, conferir se um site abre e desconectar pelo terminal sem abrir a janela, ou controlar uma conexão que já está rodando.

Com o pacote Python, o comando é `proxy-workbench`. Com o instalador do Windows, é `proxy-workbench-cli`.

1. Instale o componente de conexão uma vez se ele estiver faltando: `proxy-workbench unblock install`. Se o download estiver bloqueado, passe um arquivo compactado salvo do Mihomo ou um arquivo `.pwopen` com `--file FILE`.
2. Opcional: salve sua própria chave ou proxy com `proxy-workbench unblock add` (cole a linha e pressione Ctrl+D) ou `proxy-workbench unblock add --file FILE`. Pule esta etapa no modo automático.
3. Conecte e mantenha este terminal aberto:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Adicione `--agree` para permitir servidores públicos sem perguntar, ou use `--own` para usar somente as suas chaves. Sem `--system-proxy`, você terá apenas um proxy local `127.0.0.1:PORT` (HTTP e SOCKS5). Adicione `--try-minutes 5` para desconectar sozinho após cinco minutos.
4. Em um segundo terminal, confira o estado e os sites:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Sem um nome de site, `check` testa serviços de IA.
5. Desconecte pressionando `Ctrl+C` no primeiro terminal ou execute `proxy-workbench unblock down` em outro terminal.
6. Para scripts, adicione `--json` a `up`, `status`, `check` ou `down`.

## Se não funcionou

- **Componente ausente (`core_missing`).** Execute `proxy-workbench unblock install` primeiro ou adicione `--archive FILE` ao `up`.
- **Nenhuma chave salva.** Execute `proxy-workbench unblock add` ou passe `--auto --agree` ao `up`.
- **Outro terminal não enxerga a conexão.** Passe o mesmo `--data FOLDER` para os dois comandos.
- **Os ajustes de rede ficaram alterados depois de uma falha.** Execute `proxy-workbench unblock recover`.
- **Mais opções.** Veja [Tudo sobre a conexão](../vpn/connection-control.md) e [Um servidor Linux sem tela](../vpn/linux-server.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
