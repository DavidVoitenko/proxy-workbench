---
layout: guide
lang: pt
title: "Extensão VPN grátis para Chrome, Edge e Firefox"
description: "Carregue a extensão de código aberto no Chrome, Edge, Brave, Opera ou Firefox sem instalar programas nem precisar de permissão de administrador."
entrance: open
order: 66
---

# Extensão VPN grátis para Chrome, Edge e Firefox

[English](free-vpn-browser.md)

A extensão de navegador do Proxy Workbench direciona apenas este navegador por proxies grátis verificados, pelo seu próprio proxy ou pelo gateway local. É grátis, de código aberto, não exige conta e funciona sem instalar programa no computador nem ter direitos de administrador.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

## Como carregar a extensão no navegador

1. Baixe o arquivo ZIP para o seu navegador no [guia da extensão](extension.pt.md#baixe-o-arquivo-compactado) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex ou Firefox 109+) e descompacte em uma pasta que você vai manter.
2. **Chrome, Edge, Brave, Opera:** abra `chrome://extensions` (ou `edge://extensions`, `brave://extensions`, `opera://extensions`), ative o **Modo do desenvolvedor**, clique em **Carregar sem compactação** e escolha a pasta com `manifest.json`.
3. **Firefox:** abra `about:debugging#/runtime/this-firefox`, clique em **Carregar extensão temporária** e escolha `manifest.json` (o Firefox remove complementos temporários ao fechar, então carregue de novo ao reiniciar).
4. Clique no ícone da extensão, escolha **Grátis verificados** (ou **Meu proxy** / **Gateway local**), selecione o **País** e pressione **Conectar**.
5. Leia o aviso sobre proxies grátis uma vez, espere o selo mostrar **ON** e pressione **Desconectar** ao terminar.

Proxies grátis pertencem a desconhecidos e levam apenas `https://` e `wss://` (`http://` simples é bloqueado nos sites selecionados). Nunca digite senhas nem abra o banco por eles ([É seguro?](is-it-safe.pt.md)). Você também pode escolher **Só este site**, **Só esta guia** (Firefox), **Só sites da lista**, **Ignorar proxy** e **Limitar WebRTC durante a conexão** ([guia completo](extension.pt.md)).

## A extensão do navegador protege outros programas do meu computador?

Não. A extensão é um proxy só para aquele navegador, não uma VPN para o aparelho inteiro. Outros navegadores e apps do computador acessam direto. Para todo o computador, instale o app para computador ([guia de conexão](connect.pt.md), [Todo o computador](whole-computer.pt.md)).

## Por que ela ainda não está na Chrome Web Store ou nos complementos do Firefox?

A extensão ainda não foi publicada nas lojas dos navegadores, então você a carrega manualmente pelo arquivo ZIP oficial. As atualizações não chegam sozinhas: baixe o novo arquivo, substitua os arquivos na mesma pasta e recarregue o cartão da extensão.

## E o Safari no Mac?

Nenhum dos arquivos funciona no Safari, porque o Safari exige uma extensão nativa separada e assinatura da Apple. Em vez disso, instale o app para Mac; o Safari usa o proxy do sistema automaticamente ([guia do Safari no Mac](safari-mac.pt.md)).

## Se não funcionou

- **O Modo do desenvolvedor não pode ser ativado.** Uma política da empresa ou da escola bloqueia extensões manuais neste navegador.
- **Nenhum proxy funcionando após 12 tentativas.** Escolha outro país, clique em **Atualizar lista** ou tente mais tarde.
- **Seu banco ou um site local não abre.** Adicione o domínio em **Ignorar proxy** e clique em **Salvar**.
- **O GitHub e os espelhos estão bloqueados.** Use o modo **Meu proxy** ou **Gateway local**.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
