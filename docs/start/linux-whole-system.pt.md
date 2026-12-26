---
layout: guide
lang: pt
title: "Passar todo o Linux por um endereço"
description: "Direcione todo o sistema Linux por um proxy ou endereço de servidor com teste e verificação."
entrance: expert
order: 36
---

# Passar todo o Linux por um endereço

[English](linux-whole-system.md)

Os ajustes de proxy do navegador deixam ferramentas de terminal, serviços em segundo plano e muitos aplicativos Linux saindo direto. Você pode passar toda a máquina Linux por um endereço com um comando pronto e uma verificação.

A proteção completa (`--device --kill-switch`) roda como root e precisa do kernel Linux 5.12 ou mais novo (e de `systemd` para início automático). Cada usuário guarda chaves separadas, então mantenha `sudo` em todos os passos.

1. Instale o componente Mihomo para o root: `sudo proxy-workbench unblock install`.
2. Salve o seu endereço (um proxy como `socks5://user:pass@host:port`, `http://...` ou um link de servidor como `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, cole a linha e pressione Ctrl+D. Para um proxy simples `host:port` sem esquema, adicione `--kind socks5` ou `--kind http`.
3. Comece com um teste de cinco minutos para que tudo volte sozinho se você perder acesso:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Por SSH, o aplicativo encontra e mantém a porta SSH acessível. Se não conseguir detectar a porta, adicione `--open-port 22`. Depois de conferir, remova `--try-minutes 5` (ou troque `--own` por `--auto --agree` para servidores públicos).
4. Em um segundo terminal, confira o estado e o endereço de saída visível:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Desconecte com `Ctrl+C` ou `sudo proxy-workbench unblock down`. Para iniciar automaticamente com o Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

Em um desktop Linux com janela, ative **Internet → Todos os métodos e ajustes → Todo o computador** no lugar (precisa de `polkit`/`pkexec`; veja [Escolher o que passa pela VPN](whole-computer.pt.md)).

## Se não funcionou

- **Outra VPN (WireGuard, Tailscale) está ativa.** `--device` recusa para não quebrar esse túnel; desligue-a antes ou entre por SSH direto.
- **O root diz que não há chaves.** Rodar `add` sem `sudo` salvou as chaves no seu usuário comum; rode `sudo proxy-workbench unblock add`.
- **Uma porta de serviço de entrada precisa ficar aberta.** Adicione `--open-port PORT` (TCP no próprio host; contêineres Docker continuam bloqueados pelo kill switch).
- **Mais detalhes.** Veja [Um servidor Linux sem tela](../vpn/linux-server.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
