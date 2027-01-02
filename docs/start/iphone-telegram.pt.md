---
layout: guide
lang: pt
title: "Configurar a VPN no iPhone pelo Telegram"
description: "Receba um perfil ou código QR pelo bot, abra a página de configuração no Safari ou adicione um servidor compartilhado por alguém que você conhece."
entrance: open
order: 14.8
---

# Configurar a VPN no iPhone pelo Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Abra o [Mini App](https://t.me/ProxyWorkbenchBot?startapp), ou envie `/start` e toque em **VPN no iPhone**. O comando `/iphone` abre o cartão direto. Se o Telegram não abrir, acesse a [página para iPhone](https://proxyworkbench.com/iphone.pt.html) no Safari.

## VPN grátis em três passos

1. Toque em **1. Instalar o app**. Instale o app grátis **sing-box** pela App Store.
2. Volte ao Telegram e toque em **2. Adicionar nossa VPN**. Se a página continuar dentro do Telegram, abra o menu do navegador e escolha **Abrir no Safari**. Toque em **Adicionar ao sing-box**, permita que o Safari abra o app e confirme a importação. No sing-box, toque em **Import** e depois em **Create**.
3. Na primeira vez, toque em **Install Network Extension** no sing-box, depois em **Permitir**, e digite o código do iPhone. Selecione o novo perfil e toque em ▶︎. O app troca de servidor sozinho. Use o mesmo botão para desligar a VPN.

No Mini App, toque nos números dos passos para marcá-los como concluídos. O botão verde abre o próximo passo. Ative a VPN no sing-box.

**Precisa de um país específico?** Antes do passo 2, toque em **Escolher país** ou envie `/country`. Os países que responderam mais rápido na última verificação aparecem primeiro. O número ao lado de cada país mostra quantos servidores responderam. Digite o nome ou a sigla do país. Selecione o país e toque em **Adicionar nossa VPN**. Para limpar a escolha, selecione **Todos os países**. No Mini App, toque na estrela para salvar um favorito neste dispositivo. Toque de novo para remover.

O bot mostra quantos servidores responderam e há quanto tempo foram verificados, usando o horário UTC da verificação. O [perfil](iphone-auto-switch.pt.md) inclui parte desses servidores. Se a lista tiver mais de um dia, atualize-a. Se um país sumir, escolha outro ou tente mais tarde.

**Vai configurar outro celular?** Toque em QR no cartão do iPhone. No segundo celular, leia o código com o app Câmera ou, no sing-box, escolha **New Profile** → **Scan QR Code**. Você também pode adicionar o endereço da legenda como perfil remoto. O arquivo é `iphone.json` para todos os países ou `servers/CC.json` para um país só.

**Não consegue conectar?** Toque em **Não está funcionando?** ou envie `/help` e siga um passo de cada vez. Veja o [guia](it-does-not-work.pt.md) ou tente [outros apps para iPhone](iphone-without-computer.pt.md).

Use `/check` para comparar endereços. Toque na primeira linha antes de conectar, ative a VPN no sing-box e confira a segunda linha. Só a mudança de endereço não prova que a VPN está ligada. O comando `/proxy` oferece um proxy só para o Telegram. Confirme no Telegram. Para desligá-lo, abra os ajustes de proxy do próprio Telegram.

**Indicar a um amigo** abre a lista de conversas. O cartão tem apenas um link público para o bot. Você escolhe quem recebe e confirma antes de enviar. Para outros aparelhos, use `/android` e `/desktop`.

**Onde fica o canal?** Novidades e novas versões saem no canal do Telegram [@ProxyWorkbench](https://t.me/ProxyWorkbench). Ele não é o bot: o bot faz a configuração, e o canal só publica novidades. Toque em **Novidades no canal** na primeira tela do bot (ao lado de **Site**) ou ao lado de **Indicar a um amigo** depois de tocar em **Deu certo**. No Mini App, abra **Ajuda** e procure **Estamos online**. O comando `/links` mostra o canal, o [site](https://proxyworkbench.com/), GitHub, YouTube, TikTok e Instagram. Um link só abre quando você toca nele.

## Usar um servidor de alguém que você conhece

Quem administra um bot privado envia um convite separado e de uso único. Em uma conversa privada, digite `/start`, um espaço e esse código. Copie o link do servidor que chegar na resposta. No Karing, escolha **Add Profile** e **Import From Clipboard**, ou leia o código QR pelo app em outra tela. Esse link já contém a chave: mantenha-o em segredo e não o cole em nenhum site.

O bot funciona enquanto o computador do responsável estiver ligado, por até oito horas. Envie `/stop` para abrir mão do acesso — isso impede o envio de novas respostas com servidores. Só quem mantém o servidor pode cancelar uma chave que você já recebeu. Para rodar o seu próprio bot, veja o [guia para responsáveis](../../packaging/community/telegram-bot.md).

## Privacidade e ajuda

- Desconhecidos mantêm os servidores grátis e podem ver quais sites você acessa. Evite senhas e aplicativos de banco por eles.
- Este bot roda nos servidores do Telegram. Ele usa o número do seu chat e o seu idioma para responder e mantém um contador de pedidos por um minuto. Depois que você toca em **Deu certo**, o menu do chat lembra disso para não pedir uma estrela de novo. O bot não guarda histórico de conversas.
- O Mini App carrega o script do Telegram Web App a partir de `telegram.org` e lê as listas de servidores no GitHub, que vê o seu endereço IP. A Cloudflare só vê esse endereço quando você toca em **Verificar**. Os resultados ficam apenas na memória da janela aberta. O bot nunca pede seu número de telefone, senha nem código de login.
- Se o Telegram não abrir, use o [Safari](https://proxyworkbench.com/iphone.pt.html) ou o [guia de proxy grátis para Telegram](free-telegram-proxy.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
