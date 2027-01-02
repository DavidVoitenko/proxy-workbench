---
layout: guide
lang: pt
title: "Wi-Fi de hotel, café ou aeroporto"
description: "Passe primeiro pela página de login do Wi-Fi e depois deixe o Proxy Workbench conectar sozinho."
entrance: open
order: 36
---

# Wi-Fi de hotel, café ou aeroporto

[English](hotel-wifi.md)

O Wi-Fi de hotel, café ou aeroporto pede que você faça login em uma página própria, e uma VPN pode bloquear essa página ou travar enquanto tenta conectar.

1. Entre no Wi-Fi do hotel ou café e abra o Proxy Workbench. No computador, vá em **Internet → Conectar**; no Android, toque em **Conectar**.
2. Quando o aplicativo avisar que a rede pede login primeiro: no computador, abra qualquer site comum no navegador para a página de login do Wi-Fi aparecer. No Android, toque em **Abrir página de acesso** (ou **Entrar**): só essa página de login passa fora da VPN enquanto seus outros aplicativos continuam protegidos.
3. Conclua o login (número do quarto, código de acesso ou botão de aceitar) e feche a página de login.
4. Espere alguns segundos. No computador, a busca recomeça sozinha (o aplicativo aguarda por até 30 minutos). No Android, a busca começa sozinha depois do login.
5. Para futuras viagens no computador, abra **Todos os métodos e ajustes → Escolher quais sites usam a conexão → Redes desconhecidas**, marque o Wi-Fi de casa com **Esta rede é minha** e marque a opção **Ligar a VPN em redes que não marquei como minhas**. Os primeiros segundos em uma nova rede ainda passam sem a VPN.

Se **Sempre ocultar meu endereço**, proteção **Dupla** ou Tor estiverem ativos, a internet fica fechada até conectar. Pressione **Desconectar** primeiro, faça login na página do Wi-Fi e pressione **Conectar** novamente ([Tudo sobre a conexão](../vpn/connection-control.md)).

Em Wi-Fi público, nunca digite senhas nem abra o banco por servidores gratuitos de desconhecidos ([É seguro?](is-it-safe.pt.md)).

## Se não funcionou

- **A página de login não abre.** Pressione **Desconectar**, abra um site comum no navegador para abrir a tela de login, conclua o login e pressione **Conectar** novamente.
- **Ainda sem conexão depois de entrar.** Espere um pouco e pressione **Tentar de novo**, ou confira se o Wi-Fi do hotel bloqueia portas de VPN ([Conectado, mas nada abre](connected-but-nothing-opens.pt.md)).
- **O aplicativo não pede para retomar.** Mantenha o Proxy Workbench aberto enquanto faz login. Se ainda ficar parado, pressione **Conectar** manualmente.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
