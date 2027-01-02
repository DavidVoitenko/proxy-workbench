---
layout: guide
lang: pt
title: "Home Assistant como proxy VPN"
description: "Crie um app local no Home Assistant e conecte um aparelho com ajuste de proxy HTTP ou SOCKS5 ao seu próprio servidor VLESS."
entrance: open
order: 34.2
---

# Home Assistant como proxy VPN

[English](home-assistant-vpn.md)

Use este guia no Home Assistant OS com Supervisor em um computador Intel, AMD ou ARM de 64 bits. O aparelho ou app precisa ter campos para proxy, usuário e senha. Só os pedidos enviados para esse proxy passam por ele. Outros apps, DNS e UDP ainda podem sair direto. Se a sua TV só tiver campos de gateway e DNS, use o [gateway Linux com cabo](home-gateway.pt.md).

Este app local usa a mesma imagem de contêiner do gateway. O Supervisor dá a ele uma rede interna. Ele deixa intactas as rotas e o DNS do Home Assistant. O [painel de monitoramento](../automation/home-assistant.md) é um app separado.

## Instalar localmente

1. Em um computador com o Proxy Workbench instalado, execute o comando abaixo em uma pasta onde você possa gravar arquivos. Escolha um nome novo para a pasta.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Copie a pasta inteira, incluindo `.dockerignore` e `translations`, para `/local_apps/pw_home` (antes `/addons/pw_home`) no Home Assistant, por exemplo pela pasta compartilhada Samba local. Não coloque chaves nessa pasta.
3. Abra **Configurações → Aplicativos → Loja de aplicativos** (antes **Complementos**). No menu, verifique se há atualizações, encontre **Proxy Workbench Home** nos apps locais e selecione **Instalar**. A compilação precisa da imagem publicada para a sua versão. Veja as [instruções do Supervisor](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Abra **Configuração**. Em `server`, cole um link pessoal VLESS com TLS ou Reality. Em `password`, defina uma senha aleatória nova de 12 a 255 caracteres ASCII imprimíveis, sem espaços. Proteja o acesso às configurações e aos backups. Eles guardam esses dois segredos.
5. Somente em uma rede doméstica confiável, defina a porta do host para `7890/tcp` como `7890`, se estiver livre. Defina `enabled` como true, salve e pressione **Iniciar**. O app inicia manualmente. A cada inicialização, ele baixa o componente VPN para uma pasta temporária nova.

## Conectar um app e verificar

Escolha proxy HTTP ou SOCKS5 no cliente. Use o endereço local do Home Assistant, a porta escolhida, o usuário `workbench` e a sua nova senha. Com SOCKS5, escolha DNS remoto se houver essa opção. A senha passa pela rede local sem criptografia. Mantenha a porta fechada para a internet. Desative no cliente a volta automática para uma conexão direta.

[Verifique o endereço](check-connection.pt.md) nesse app. Pare o app do Home Assistant e abra uma página nova. Se ela carregar, confira se o cliente não está voltando para uma conexão direta.

## Desfazer

Restaure as configurações anteriores de proxy no cliente. Pare o app, desative `enabled`, limpe a porta do host e salve. Remova os segredos ou desinstale o app se não precisar mais dele.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
