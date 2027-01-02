---
layout: guide
lang: pt
title: "VPN grátis para Mac sem cadastro"
description: "Use o Proxy Workbench no macOS (Apple Silicon e Intel) sem conta nem anúncios, incluindo Safari e modo para o Mac inteiro."
entrance: open
order: 62
---

# VPN grátis para Mac sem cadastro

[English](free-vpn-mac.md)

O Proxy Workbench é uma VPN grátis e de código aberto para macOS (Apple Silicon e Intel), sem conta, sem anúncios e sem cadastro. Por padrão, ele configura o proxy do sistema do macOS para que o Safari e outros navegadores funcionem na hora, e restaura seus ajustes quando você desconecta.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

## Como conectar no Mac

1. Baixe o arquivo `.dmg` para o seu Mac na [página de download](https://proxyworkbench.com/download.pt.html) (ou instale pelo Terminal: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) e confira primeiro a soma de verificação SHA-256.
2. Abra a imagem de disco e arraste o Proxy Workbench para **Aplicativos**.
3. Abra o app. Se o macOS disser que não foi possível verificar o app, clique em **Concluído**, abra **Ajustes do Sistema → Privacidade e Segurança → Segurança** e clique em **Abrir Mesmo Assim** ([detalhes](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Escolha **Internet** à esquerda e pressione **Conectar**. Confirme a senha de administrador do macOS se o sistema pedir para mudar os ajustes de proxy.
5. Espere aparecer **Você está conectado** ou **Ativado, sem servidor**. Desconecte pelo app ou pelo ícone da barra de menus ao lado do relógio.

Servidores grátis são mantidos por desconhecidos: não abra banco online nem documentos de trabalho e não digite senhas por eles ([É seguro?](is-it-safe.pt.md)). Para programas que ignoram o proxy do sistema, ative [**Todo o computador**](whole-computer.pt.md).

## Por que o macOS diz que não foi possível verificar o app?

A versão para Mac ainda não tem assinatura paga de desenvolvedor da Apple, então o Gatekeeper avisa mesmo para arquivos legítimos. Essa mensagem não significa que foi encontrado malware. Confira a soma SHA-256 na página de download antes de usar **Abrir Mesmo Assim**.

## Funciona com o Safari?

Sim. No modo padrão **Navegador e a maioria dos programas**, o Proxy Workbench atualiza os ajustes de proxy HTTP e HTTPS do macOS, então o Safari usa a conexão sem nenhuma extensão ([guia do Safari no Mac](safari-mac.pt.md)).

## Posso escolher aplicativos individuais para passar pela VPN no Mac?

Não. O macOS não informa de forma confiável ao app qual programa abriu uma conexão, então a lista por app fica oculta no Mac. Em vez disso, use **Todos, exceto** ou **Só os sites da minha lista** em **Escolher quais sites usam a conexão** ([detalhes](whole-computer.pt.md#só-alguns-sites)).

## Se não funcionou

- **O Safari ainda mostra seu país antigo.** Pause a Retransmissão Privada do iCloud nos ajustes do macOS ou ative [**Todo o computador**](whole-computer.pt.md) ([guia do Safari](safari-mac.pt.md)).
- **O botão Abrir Mesmo Assim não aparece.** Abra o app uma vez primeiro para o macOS registrar a tentativa; o botão aparece por cerca de uma hora.
- **Não há botão Concluído.** Você tem o macOS 14 ou anterior. Clique em **Cancelar**, depois clique no app em **Aplicativos** com a tecla Control pressionada, escolha **Abrir** e clique em **Abrir** novamente.
- **Outra VPN está ativa.** Desconecte a outra VPN primeiro ou veja [Conectado, mas nada abre](connected-but-nothing-opens.pt.md).
- **Sem internet após uma falha.** Abra o Proxy Workbench novamente para restaurar os ajustes de proxy ou siga [Corrigir a internet após uma VPN](fix-internet.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
