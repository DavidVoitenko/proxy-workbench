---
layout: guide
lang: pt
title: "Não funciona: e agora?"
description: "Encontre a mensagem que o aplicativo mostra e saiba o que tocar."
entrance: both
order: 1
---

# Não funciona: e agora?

[English](it-does-not-work.md)

**iPhone / iPad**. Confira o perfil selecionado e o botão da VPN no sing-box. Se o atalho falhar, ative a VPN por lá. Atualize a lista de servidores, escolha outro país e faça a verificação de novo. [Como usar as opções](iphone-auto-switch.pt.md) · [Sem aplicações nem App Store](iphone-built-in-vpn.pt.md)

No computador, escolha **Internet** à esquerda e veja a mensagem grande: ela explica o que está acontecendo. Em um celular Android, comece por [Está tudo certo](#está-tudo-certo). Não aparece **Internet** à esquerda? Baixe a versão 4.0.0 ou mais recente na [página de download](https://proxyworkbench.com/download.pt.html).

**O botão que você precisa: Tentar de novo**

## O que a mensagem diz

| O que aparece | O que fazer |
| --- | --- |
| **Desconectado** | Toque no botão redondo grande. |
| **Procurando servidor** há mais de três minutos | Toque no botão para parar e depois toque nele de novo. |
| **Você está conectado** ou **Ativado, sem servidor**, mas um site continua fechado | Atualize a página. Ainda não abriu? Toque em **Todos os métodos e ajustes**, depois em **Descobrir por que um site não abre**, e [digite o endereço](site-does-not-open.pt.md). |
| **Conexão fraca** | Espere um minuto. O aplicativo está escolhendo outro servidor. |
| **Ainda não deu** | Toque em **Tentar de novo** e experimente outra rede Wi-Fi ou o ponto de acesso de um celular. |
| **Sem internet** | Confira o Wi-Fi ou o cabo. O aplicativo não ajuda sem acesso à internet. |

## Seu próprio proxy não responde

1. Pressione **Todos os métodos e ajustes**, depois **Para quem entende do assunto** e **Meus servidores**.
2. Pressione **Verificar todas**. Um proxy ou servidor que funciona mostra um número, por exemplo **84 ms**.
3. Todos mostram **Não funciona**? Peça outro proxy ao vendedor. Ou remova-os, volte para **Internet** e pressione **Conectar**: o aplicativo procura servidores gratuitos.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Lista de servidores após a verificação, com os tempos e a indicação Não funciona -->

## A internet sumiu por completo

Tire uma foto desta parte agora: sem internet, você não vai conseguir abri-la.

1. Abra o Proxy Workbench e escolha **Internet**. A mensagem diz que as configurações de rede do computador não foram restauradas? Pressione **Detalhes** e depois **Restaurar os ajustes**. Se o botão grande disser **Desconectar**, pressione-o.
2. O aplicativo não inicia? Desative o proxy manualmente.
   - **Windows:** abra **Configurações → Rede e Internet → Proxy** e procure **Configuração manual de proxy**. No Windows 11, pressione o botão ao lado de **Usar um servidor proxy**, desligue a chave e pressione **Salvar**. No Windows 10, desative **Usar um servidor proxy**.
   - **Mac:** abra **Ajustes do Sistema → Rede**, escolha sua conexão e depois **Detalhes → Proxies**. Desative **Proxy da web (HTTP)** e **Proxy seguro da web (HTTPS)** e toque em **OK**.

## Está tudo certo

No aplicativo Android, abra **Mais**, depois **Ajuda** e toque na primeira linha, **Está tudo certo**. A mesma linha também aparece após uma conexão malsucedida, em **Outras opções**.

1. Toque em **Verificar**.
2. Espere alguns segundos. O aplicativo verifica a internet, as configurações do celular, as listas de servidores e a VPN, e informa o que corrigir primeiro.
3. Cada linha mostra um estado e, quando o aplicativo pode ajudar, um botão. No fim, há uma frase curta dizendo o que fazer primeiro.
4. Se quiser escrever para o projeto, toque em **Copiar relatório**. O texto não contém endereços, nomes de redes, sites nem aplicativos.

Quando você mantém seu endereço oculto ou usa proteção dupla, a verificação direta da rede é ignorada, a menos que você concorde em fazê-la.

## Converse com outras pessoas

1. No computador, pressione **Não funcionou? Fale conosco** no cartão de erro, na verificação da conexão ou em **Como funciona**. Em um celular Android, toque em **Não funcionou? Fale conosco** no cartão **Ainda sem conexão** ou em **Mais**.
2. Escreva o que você queria abrir e o que aconteceu. Não inclua senhas, chaves nem endereços privados. Leia o texto pronto logo abaixo da sua mensagem.
3. Escolha **Copiar e abrir Telegram** (não precisa de conta no GitHub) ou **Copiar e abrir GitHub**, depois cole o texto no chat ou em uma nova discussão. Se os dois estiverem bloqueados agora, escolha **Só copiar** e envie depois. O aplicativo não envia nada sozinho.

## Se não funcionar

- **O sistema não deixa abrir o aplicativo.** Veja [como abri-lo com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Conectado, mas nada abre.** [Cinco motivos em ordem](connected-but-nothing-opens.pt.md).
- **Outra VPN está atrapalhando.** [Desative ou remova](turn-off-vpn.pt.md).
- **Cobraram por uma VPN?** [Como cancelar](cancel-vpn-subscription.pt.md).
- **Há poucos proxies.** Veja [encontrar proxies gratuitos que funcionam](find-free-proxies.pt.md).
- **O aplicativo no celular não funciona.** Veja [Android](phone-android.pt.md#se-não-funcionar) ou [iPhone](phone-iphone.pt.md#se-não-funcionar).

Não deu certo? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
