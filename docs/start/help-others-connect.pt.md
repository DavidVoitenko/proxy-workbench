---
layout: guide
lang: pt
title: "Ajude outras pessoas a se conectar à internet"
description: "Execute um auxiliar Snowflake para o Tor pelo Proxy Workbench com limites diários e horários."
entrance: expert
order: 33.5
---

# Ajude outras pessoas a se conectar à internet

[English](help-others-connect.md)

Sua internet é aberta e você quer ajudar pessoas em redes restritas a acessar o Tor sem que os sites vejam seu endereço IP.

1. Instale o `snowflake-proxy` do Tor Project. Siga o [guia de instalação independente do Snowflake](https://community.torproject.org/relay/setup/snowflake/). Se preferir não instalar um programa separado, você pode usar a extensão de navegador do [Snowflake](https://snowflake.torproject.org/). Os passos abaixo são para o programa independente.
2. Abra a página de ajuda no Proxy Workbench. Vá em **Internet → Todos os métodos e ajustes → Com outras pessoas → Ajudar pessoas que você não conhece**.
3. Escolha o arquivo do programa. Se o Proxy Workbench não encontrou o `snowflake-proxy` sozinho, pressione **Escolher…** e selecione o arquivo. Se você ainda não tem o programa, a seção mostra **Abrir o site Snowflake**.
4. Escolha os limites. Digite **Pessoas ao mesmo tempo** (1 a 100), um limite opcional de **Tráfego por dia, MB** e horários locais opcionais (**A partir de que horas** e **Até que horas**). Deixe as caixas de bateria e rede limitada desmarcadas para pausar automaticamente.
5. Leia os avisos e ative. Pressione **Ver o que vai mudar**, leia os avisos (as pessoas que você ajuda e o Tor Project veem seu endereço IP; os sites veem um servidor de saída do Tor; os envios podem ficar mais lentos), marque **Li isto e quero ajudar** e pressione **Começar a ajudar**.
6. Pare ou mude os limites quando quiser. Pressione **Parar de ajudar** para pausar e editar as configurações. Para ajudar um amigo diretamente ou passar o aplicativo sem internet, veja [Compartilhe sua internet com alguém próximo](help-relatives.pt.md) e [Passar o aplicativo sem internet](without-internet.pt.md).

## Se não funcionou

Confira se você escolheu o executável real do `snowflake-proxy`. Preencha os dois campos de horário ou deixe ambos vazios para ajudar o dia todo. NAT restrito ou firewalls podem bloquear relays; veja mais opções em [Dar acesso a outras pessoas](../vpn/access-for-others.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
