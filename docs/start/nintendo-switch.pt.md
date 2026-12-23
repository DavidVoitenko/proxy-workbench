---
layout: guide
lang: pt
title: "Nintendo Switch e Switch 2 pela VPN"
description: "Digite o endereço e a porta de um celular Android ou computador nas configurações de rede do Switch."
entrance: open
order: 18.2
---

# Nintendo Switch e Switch 2 pela VPN

[English](nintendo-switch.md)

Não dá para instalar um app de VPN no Nintendo Switch ou Switch 2, mas as configurações de rede permitem configurar um proxy manualmente. Use um celular Android ou computador na mesma rede.

**O botão que você precisa: Compartilhar VPN com a TV** (Android)

## Com um celular Android

1. Conecte o **Workbench VPN** no celular por um servidor. O modo sem servidor não permite compartilhar. Veja como instalar o app: [Android](phone-android.pt.md).
2. Abra **Mais → Compartilhar VPN com a TV** e toque em **Ativar**. A tela mostra um endereço e uma porta.
3. Conecte o Switch ou Switch 2 à mesma rede Wi-Fi, ao ponto de acesso do celular ou ao mesmo roteador com um cabo de rede.
4. Abra as configurações de proxy: Menu HOME → Configurações do console → Internet → Configurações de internet. Selecione sua rede salva, escolha Alterar configurações e ative Configurações de proxy. Se o nome de uma opção mudar um pouco após uma atualização do Switch ou Switch 2, abra as configurações da rede salva e procure as configurações de proxy.
5. Digite o endereço do celular em Servidor e a porta em Porta. Deixe Autenticação automática desativada. Escolha Salvar e depois **OK**.
6. Conecte-se à rede ou inicie o teste de conexão. No celular, quando aparecer a pergunta se o aparelho é seu, toque em **Sim, permitir**. Repita o teste no console.

## Com um computador

1. Abra o Proxy Workbench no computador e escolha **Internet** à esquerda. Ainda não tem o app? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Celular e outros dispositivos**, depois **TV e console**, **Console ou TV com configuração de proxy** e **Mostrar endereço e porta**.
3. Digite esse endereço e essa porta no Switch ou Switch 2, em Configurações de proxy, e salve.
4. Faça o teste de conexão no console. No computador, pressione **Sim, permitir** e repita o teste.

## O que passa pela VPN e como voltar

- A Nintendo eShop, as atualizações, os downloads e os vídeos passam pela VPN.
- Os jogos online usam principalmente UDP e passam fora do proxy. Para isso, você precisa de um roteador com [seu próprio servidor](i-have-a-key.pt.md). Veja [TV, videogame ou roteador](tv-console-router.pt.md).
- A autorização no celular vale só para a sessão atual. Se a VPN ou o Wi-Fi cair, o compartilhamento para automaticamente.
- Quando o compartilhamento parar ou o computador desligar, o console ficará sem internet. Desative Configurações de proxy e salve.

## Se não funcionou

- **O celular ou computador não pergunta nada.** O console precisa estar na mesma rede doméstica. Uma rede para convidados separa os aparelhos. Permita conexões de entrada se o computador perguntar.
- **Funcionou, mas parou.** O roteador pode ter dado outro endereço ao celular ou computador, ou o compartilhamento no celular pode ter parado. Confira o endereço e digite-o de novo.
- **A eShop abre, mas o jogo online não.** O tráfego de jogos por UDP passa fora do proxy. Para jogar online, você precisa de um roteador.

Algo não funcionou? Pergunte a uma IA ou [escreva para o projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
