---
layout: guide
lang: pt
title: "Encontre proxies gratuitos que funcionam"
description: "Reúna proxies gratuitos de listas abertas e mantenha apenas os que abrem o site de que você precisa."
entrance: proxies
order: 20
---

# Encontre proxies gratuitos que funcionam

[English](find-free-proxies.md)

Um proxy é o computador de outra pessoa, que encaminha os seus pedidos. O site vê o endereço dele no lugar do seu. As listas abertas têm milhares de proxies gratuitos, mas a maioria não funciona. O aplicativo testa os endereços até encontrar uma quantidade que funcione.

Primeiro, o aplicativo consulta uma lista de proxies HTTP e SOCKS5 verificados no GitHub a cada três horas. Se ela não estiver disponível, usa as outras listas abertas. Mesmo assim, cada proxy é verificado no seu próprio aparelho, com o mesmo consentimento e os mesmos avisos.

> **Você só quer abrir sites bloqueados?** É mais fácil e rápido [pressionar um botão](connect.pt.md).

Isso funciona no computador e [em um celular Android](#em-um-celular-android).

**O botão de que você precisa: Procurar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Teste** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Digite o site que os proxies precisam abrir ou deixe o campo vazio. Verifique apenas sites que você tem permissão para verificar.
3. Pressione **Procurar**. A linha abaixo mostra a contagem: **Encontrados 7 / 20**. A busca pode levar até três minutos.
4. Pressione **Copiar**. Os endereços que funcionam ficam na área de transferência, um por linha.
5. Cole um endereço nas configurações de proxy do seu programa. Ou deixe o aplicativo alternar entre eles: [um endereço para o meu programa](one-address.pt.md).

![O aplicativo encontrou proxies que funcionam](../assets/screenshots/open/quick-start-found.webp)

**É bom saber.** Os proxies gratuitos são mantidos por desconhecidos. Nunca digite senhas nem acesse o banco por eles.

## Em um celular Android

1. No [Workbench VPN](phone-android.pt.md), toque em **Mais** e depois em **Proxies gratuitos**.
2. Toque em **Encontrar proxies**. Os primeiros costumam aparecer em dez segundos. A busca termina ao encontrar 30 proxies, depois de quatro minutos ou quando você sair da página.
3. Precisa de um país específico ou só de **HTTP** ou **SOCKS5**? Escolha acima da lista.
4. Toque em um proxy para copiar o endereço ou conectar por ele. **Copiar tudo** copia a lista inteira.

## Se não funcionou

- **Foram encontrados poucos proxies ou nenhum.** Abra **Mais configurações**, apague o conteúdo de **Países**, marque **Todas as fontes ativas** e pressione **Procurar** de novo.
- **Eles não abrem o Telegram nem o YouTube.** Abra **Mais configurações**, escolha essa opção em **Para que precisa do proxy?** e pesquise de novo.
- **Estão lentos ou os sites acham que você é um robô.** Marque **Só os rápidos** ou **Só os limpos** em **Procurar** e pesquise de novo. A busca vai demorar mais.
- **“Serviço indisponível.”** O próprio site não responde ou pede que você espere. Confira o endereço e tente mais tarde.
- **Funcionava há uma hora, mas agora não.** Isso é normal com proxies gratuitos. Verifique-os de novo pouco antes de usar.
- **Você quer saber por que um proxy falhou.** Escolha **Proxies** à esquerda, abra **Mais configurações** e escolha **Com falha**.
- **A internet de casa fica lenta durante a busca.** Muitas conexões ao mesmo tempo sobrecarregam roteadores pequenos. O aplicativo reduz o ritmo quando o roteador recusa conexões. Espere a busca terminar.
- **Os nomes à esquerda são diferentes.** O **Modo avançado** está ativado. Pressione-o no alto para voltar à visualização simples descrita nesta página.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
