---
layout: guide
lang: pt
title: "Nintendo Switch e Switch 2 pela VPN"
description: "Digite o endereço e a porta de um celular Android ou computador nas configurações de rede do Switch."
entrance: open
order: 18
---

# Nintendo Switch e Switch 2 pela VPN

[English](nintendo-switch.md)

Não dá para instalar um app de VPN no Nintendo Switch ou Switch 2, mas as configurações de rede permitem configurar um proxy manualmente. Um proxy é um endereço do seu celular ou computador que envia o tráfego da internet do console pela VPN.

**O que você precisa:** um Nintendo Switch ou Switch 2 e um celular Android ou computador na mesma rede Wi-Fi doméstica ou no ponto de acesso do celular, ou conectado por cabo ao mesmo roteador. Uma rede Wi-Fi para convidados separa os aparelhos e não funciona.

**O botão que você precisa: Compartilhar VPN** (Android)

## Com um celular Android

1. Conecte o **Workbench VPN** no celular por um servidor. O modo direto, sem servidor, não pode ser compartilhado. Veja como instalar o app: [Android](phone-android.pt.md).
2. Na tela principal, toque em **Compartilhar VPN com uma TV** (ou abra **Mais → Compartilhar VPN**) e toque em **Ativar**. Deixe esta tela aberta: os campos **Endereço** e **Porta** ficam logo abaixo das etapas (a porta geralmente é `8899`).
3. Conecte o Switch ou Switch 2 à mesma rede Wi-Fi, ao ponto de acesso do celular ou por cabo de rede ao mesmo roteador.
4. Abra as configurações de proxy ([guia da Nintendo](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): Menu HOME → Configuração do console → Internet → Configurações de internet. No Wi-Fi, escolha sua rede em Redes registradas; no Switch 2 com cabo LAN pelo dock, escolha Conexão com fio em Redes salvas. Escolha Alterar configurações → Configurações de proxy → Ativado.
5. Digite o endereço do celular em Servidor e a porta em Porta. Deixe Autenticação automática desativada (os campos de usuário e senha devem ficar vazios). Selecione Salvar e depois **OK**.
6. Conecte-se à rede ou inicie o teste de conexão. O celular perguntará se o aparelho é seu: toque em **Sim, permitir**. Faça o teste de conexão no console mais uma vez.

**Como confirmar que está funcionando:** o teste de conexão é concluído, o endereço do console aparece em **Aparelhos autorizados** no celular e a Nintendo eShop ou um vídeo abre no país da VPN.

## Com um computador

1. Abra o Proxy Workbench no computador e escolha **Internet** à esquerda. Ainda não tem o app? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador**, depois **TV e console**, **Console ou TV com configuração de proxy** e **Mostrar endereço e porta**. Os campos **Endereço** e **Porta** aparecem nessa página (geralmente a porta é `8888`, `8080` ou `3128`). Em uma rede Wi-Fi pública sem senha, o app pergunta antes, pois outras pessoas usam a rede.
3. Digite esse endereço e essa porta no Switch ou Switch 2, em Configurações de proxy. Deixe Autenticação automática desativada e selecione Salvar e depois **OK**.
4. Faça o teste de conexão no console. Pressione **Sim, permitir** no computador e repita o teste de conexão.

**Como confirmar que está funcionando:** o computador mostra **Está funcionando pelo computador.** ao lado do endereço do console, e o teste de conexão é concluído.

No Windows 11 24H2 ou mais recente, você também pode compartilhar a própria VPN por uma rede Wi-Fi temporária, sem configurar proxy: abra o Proxy Workbench como administrador, conecte por um servidor com **Todo o computador** e **Sempre ocultar meu endereço**, pressione **Compartilhar a VPN pelo Wi-Fi** em **TV e console**, conecte o Switch ou Switch 2 a essa rede e defina o DNS manualmente como `1.1.1.1` e `1.0.0.1`. Isso também transmite UDP (jogos online e chat de voz) e bloqueia a internet direta se a VPN cair. Para encerrar, pressione **Desativar o compartilhamento de Wi-Fi e restaurar as configurações**.

## O que passa pela VPN e como voltar

- A Nintendo eShop, as atualizações, os downloads e os vídeos passam pela VPN (somente TCP).
- Os jogos online usam principalmente UDP e passam fora do proxy. Para jogar online, você precisa de um roteador com [seu próprio servidor](i-have-a-key.pt.md), ou da rede Wi-Fi temporária no Windows 11 24H2 ou mais recente (descrita acima). Veja [TV, videogame ou roteador](tv-console-router.pt.md).
- No celular Android, a autorização vale só para esta sessão. Se a VPN ou o Wi-Fi cair, o compartilhamento para automaticamente. Toque em **Desconectar** ao lado do aparelho ou em **Desativar** para encerrar.
- No computador, o acesso continua salvo na mesma rede doméstica depois de reiniciar (até 8 aparelhos ao mesmo tempo). Use **Remover** ao lado do aparelho ou **Desativar para todos** para encerrar.
- Quando o compartilhamento parar ou o computador estiver desligado, o console ficará sem internet. Desative Configurações de proxy e selecione Salvar.

## Se não funcionou

- **O celular ou computador não pergunta nada.** O console precisa estar na mesma rede doméstica, não em uma rede Wi-Fi para convidados. Permita conexões de entrada se o firewall do computador perguntar.
- **Funcionou, mas parou.** O roteador pode ter dado outro endereço ao celular ou computador, ou o compartilhamento no celular pode ter parado. Confira a tela novamente e digite o endereço e a porta atuais.
- **A eShop abre, mas o jogo online não.** O tráfego de jogos por UDP passa fora do proxy. Para jogar online, você precisa de um roteador com seu próprio servidor.
- **Sem internet depois de desativar o compartilhamento.** Desative Configurações de proxy no Switch ou Switch 2 e salve.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
