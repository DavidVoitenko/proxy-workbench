---
layout: guide
lang: pt
title: "Não funciona: e agora?"
description: "Encontre a mensagem que o aplicativo mostra e saiba o que tocar."
entrance: both
order: 30
---

# Não funciona: e agora?

[English](it-does-not-work.md)

Escolha **Internet** à esquerda e veja a mensagem grande. Ela explica o que está acontecendo. Não aparece **Internet** à esquerda? Baixe a versão 4.0.0 ou mais recente na [página de download](https://davidvoitenko.github.io/proxy-workbench/download.pt.html).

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
3. Todos mostram **Não funciona**? Peça outro proxy ao vendedor ou remova-os e pressione **Conectar**: o aplicativo procura servidores gratuitos.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Lista de servidores após a verificação, com os tempos e a indicação Não funciona -->

## A internet sumiu por completo

Tire uma foto desta parte agora: sem internet, você não vai conseguir abri-la.

1. Abra o Proxy Workbench e escolha **Internet**. A mensagem diz que as configurações de rede do computador não foram restauradas? Pressione **Mais detalhes** e depois **Restaurar os ajustes**. Se o botão grande disser **Desconectar**, pressione-o.
2. O aplicativo não inicia? Desative o proxy manualmente.
   - **Windows:** abra **Configurações → Rede e Internet → Proxy**. Em **Configuração manual de proxy**, desative **Usar um servidor proxy**. No Windows 11, primeiro toque no botão ao lado e, no fim, toque em **Salvar**.
   - **Mac:** abra **Ajustes do Sistema → Rede**, escolha sua conexão e depois **Detalhes → Proxies**. Desative **Proxy da web (HTTP)** e **Proxy seguro da web (HTTPS)** e toque em **OK**.

## Está tudo certo

No aplicativo Android, abra **Mais**, depois **Ajuda** e toque na primeira linha, **Está tudo certo**. A mesma linha também aparece após uma conexão malsucedida, em **Outras opções**.

1. Toque em **Verificar**.
2. Em ordem, o aplicativo verifica a internet, a data e hora, o tipo de rede, outra VPN, a permissão da VPN, as listas de servidores, a reserva, a inicialização do motor, a conexão atual, os limites de bateria, as notificações, o espaço livre, uma versão mais recente e o último erro.
3. Cada linha mostra um estado e, quando o aplicativo pode ajudar, um botão. No fim, há uma frase curta dizendo o que fazer primeiro.
4. Se quiser escrever para o projeto, toque em **Copiar relatório**. O texto não contém endereços, nomes de redes, sites nem aplicativos.

Quando você mantém seu endereço oculto ou usa proteção dupla, a verificação direta da rede é ignorada, a menos que você concorde em fazê-la.

## Converse com outras pessoas

1. Ative o **Modo avançado**, abra **Como funciona** e toque em **Relatar um problema**.
2. Descreva o que você fez e toque em **Copiar relatório**.
3. Publique-o nas [discussões do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions). Você pode escrever em qualquer idioma. É preciso ter uma conta gratuita no GitHub, e o site está em inglês.

Qualquer pessoa pode ler sua mensagem. Nunca publique seus links, senhas nem endereços de servidores.

## Se não funcionar

- **O sistema não deixa abrir o aplicativo.** Veja [como abri-lo com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Há poucos proxies.** Veja [encontrar proxies gratuitos que funcionam](find-free-proxies.pt.md).
- **O aplicativo no celular não funciona.** Veja [Android](phone-android.pt.md#if-it-did-not-work) ou [iPhone](phone-iphone.pt.md#if-it-did-not-work).

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
