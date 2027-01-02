---
layout: guide
lang: pt
title: "Abra sites bloqueados com um botão"
description: "Pressione Conectar. O aplicativo procura uma forma que funciona, de graça e sem cadastro."
entrance: open
order: 1
---

# Abra sites bloqueados com um botão

[English](connect.md)

Esta é uma VPN gratuita para computador. Você pressiona um botão e o aplicativo procura uma forma que funcione. Você não precisa de cadastro nem de ajustes.

**O botão de que você precisa: Conectar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Conectar**. Na primeira vez, o aplicativo pergunta sobre servidores gratuitos. Eles são de desconhecidos, que veem quais sites você acessa: tudo bem para sites e vídeos, mas não para senhas nem para acessar o banco. Pressione **Entendi, conectar** ou **Só sem servidores de outros** para não usá-los.
3. Espere. Geralmente leva menos de um minuto.
4. Quando aparecer **Você está conectado** ou **Ativado, sem servidor**, abra o site que não abria antes.
5. Terminou? Pressione **Desconectar**.

![O aplicativo está conectado: botão redondo grande, país e velocidade](../assets/screenshots/open/connected.pt.webp)

> **É bom saber.** Quando o aplicativo se conecta por um proxy gratuito ou por um caminho sem servidor, seu provedor de internet ainda vê quais sites você acessa.

## Se não funcionar

[Três perguntas, um passo](it-does-not-work.pt.md#tree)

- **“Ainda não deu”.** A internet funciona, mas esta rede bloqueou tudo o que o aplicativo encontrou. Pressione **Tentar de novo**.
- **Não ajudou.** Deixe o aplicativo aberto e conecte-se a outra rede Wi-Fi ou ao ponto de acesso de um celular. Durante uma hora e meia, o aplicativo detecta uma nova rede e tenta de novo sozinho. Se nada acontecer, pressione **Tentar de novo**.
- **“Esta rede exige que você faça login ou pague antes.”** Abra qualquer site no navegador e faça isso. A busca continua sozinha.
- **Nada ajuda.** Tente de novo mais tarde ou em outra rede: servidores gratuitos aparecem e desaparecem. Se você comprou um proxy, [conecte-se por ele](own-proxy.pt.md).
- **Um site continua sem abrir.** Pressione **Todos os métodos e ajustes**, depois **Descobrir por que um site não abre**, e [digite o endereço](site-does-not-open.pt.md).
- **Um programa não passa pela VPN.** Ative [**Todo o computador**](whole-computer.pt.md).
- **O banco não funciona.** Pressione **Desconectar** enquanto usa o banco ou [deixe o banco ficar fora da VPN](whole-computer.pt.md#só-alguns-sites).
- **A internet sumiu depois de uma falha.** Abra o aplicativo de novo. [Saiba mais](it-does-not-work.pt.md#a-internet-sumiu-por-completo).

## O que mais você pode fazer

- **Escolher um país.** Pressione **País**. No início, a opção é **O mais rápido**. Enquanto estiver conectado, pressione o cartão com o nome do país.
- **Visão simples e próximos passos.** A primeira tela avisa que as duas partes continuam no menu e que a página inicial pode ser alterada na parte de baixo da janela. **Visão simples** deixa só um botão grande de conexão e avisos de segurança. Telas vazias e mensagens de erro mostram um botão claro para o próximo passo.
- **Não fazer nada quando um servidor parar.** O aplicativo passa para o próximo sozinho. Se nenhum dos seus servidores ou proxies responder, o aplicativo pergunta antes de usar o servidor de outra pessoa. Até você responder, nenhum site abre.
- **Fechar a janela.** A conexão continua. Para desconectar, abra o Proxy Workbench de novo. No Mac, o menu perto do relógio também permite fazer isso.
- **Reiniciar o computador.** Marque **Conectar ao ligar o computador** em **Todos os métodos e ajustes → Escolher quais sites usam a conexão**. Assim, o aplicativo inicia e conecta de novo. Com **Todo o computador** ativado, pressione **Conectar** você mesmo: o sistema pede autorização toda vez.
- **Indicar sites que precisam abrir.** Pressione **Todos os métodos e ajustes**, depois **Definir quais sites devem abrir** e **Quais sites precisam abrir?**. Digite até oito e pressione **Salvar**. O aplicativo só conecta por um caminho que abra todos eles.
- **Esconder sempre seu endereço.** <a id="always-hide"></a>Algumas opções abrem o site sem servidor, e então o site vê seu próprio endereço. Pressione **Todos os métodos e ajustes**, depois **Escolher quais sites usam a conexão**, marque **Sempre ocultar meu endereço** e pressione **Salvar**. O aplicativo ignora esses caminhos. Chamadas no navegador e alguns programas ainda podem ficar fora da VPN: ative também [**Todo o computador**](whole-computer.pt.md).

<a id="one-command"></a>

## Instalar com um comando

Feche o Proxy Workbench primeiro. Para ler o script antes de executá-lo, execute apenas a parte antes de `|`.

**macOS e Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 ou posterior**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

O script escolhe a versão mais recente para o seu computador e verifica o SHA-256 com o GitHub. Isso não verifica quem publicou o arquivo. No Mac, procure em `~/Applications` e [leia o aviso da primeira inicialização](../program/download-warnings.md). No Linux, ele cria um atalho no menu e `~/.local/bin/proxy-workbench`. No Windows, ele executa o instalador para a sua conta.

- **Ver uma prévia:** troque `| sh` por `| PW_DRY_RUN=1 sh`. No PowerShell, execute `$env:PW_DRY_RUN='1'` antes.
- **Escolher uma versão:** faça do mesmo jeito com `PW_VERSION` no lugar de `PW_DRY_RUN` e um número como `4.2.0` no lugar de `1`.
- **Remover o aplicativo e manter seus dados:** troque `| sh` por `| sh -s -- --uninstall`. Em uma nova janela do PowerShell, execute `$env:PW_UNINSTALL='1'` e depois o comando do Windows acima. Feche essa janela para limpar a configuração. Primeiro, o aplicativo restaura as configurações do sistema. Se isso não funcionar, ele continua instalado e o script diz [o que fazer](remove-the-app.pt.md).

No Linux e no macOS, o script inicia o novo aplicativo uma vez antes de dizer que deu certo. Se o sistema não conseguir executá-lo, o script indica o motivo e o que ajuda. O comando continua funcionando depois que o aplicativo se [atualiza sozinho](../program/auto-update.md). Um arquivo que não veio deste script nem de uma das nossas versões permanece no lugar.

## Para quem entende do assunto

- **Tor.** Pressione **Todos os métodos e ajustes**, depois **Para quem entende do assunto** e **Tor**. Pressione **Baixar o Tor** se o aplicativo oferecer essa opção, depois **Ativar**, volte à primeira página e pressione **Conectar**. O Tor é lento, e seu provedor pode ver que você o usa, mas não quais sites acessa.
- **Cloudflare WARP.** Mais uma opção gratuita, pela empresa Cloudflare. Pressione **Todos os métodos e ajustes**, depois **Para quem entende do assunto** e **Cloudflare WARP**. Marque **Aceito os termos da Cloudflare** e pressione **Obter uma chave**. Depois, pressione **Conectar** de novo.
- **Mais opções.** [Conecte seu próprio servidor](i-have-a-key.pt.md) ou [compartilhe sua internet](help-relatives.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
