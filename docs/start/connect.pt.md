---
layout: guide
lang: pt
title: "Abra sites bloqueados com um botão"
description: "Toque em Conectar. O aplicativo encontra sozinho uma forma que funciona, de graça e sem cadastro."
entrance: open
order: 1
---

# Abra sites bloqueados com um botão

[English](connect.md)

Esta é uma VPN gratuita para computador. Toque em um botão e o aplicativo procura uma forma que funcione. Você não precisa de cadastro nem de ajustes.

**O botão que você precisa: Conectar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Você verá um botão redondo grande.
2. Toque em **Conectar**. Na primeira vez, o aplicativo pergunta sobre servidores gratuitos.
3. Toque em **Entendi, conectar**. Prefere não usar esses servidores? Toque em **Só sem servidores de outros**. Assim, o aplicativo terá menos opções para tentar.
4. Espere. Geralmente leva menos de um minuto. Você verá **Procurando servidor** e as etapas da busca. Na primeira vez, o aplicativo também baixa uma parte que falta, com cerca de 20 MB.
5. Quando aparecer **Você está conectado** ou **Ativado, sem servidor**, abra o site que não abria antes.
6. Terminou? Toque em **Desconectar**.

![O aplicativo está conectado: botão redondo grande, país e velocidade](../assets/screenshots/open/connected.webp)

**É bom saber.** Os servidores gratuitos pertencem a desconhecidos, e o dono pode ver quais sites você acessa. Tudo bem para sites e vídeos, mas é melhor não usá-los para senhas nem para acessar o banco. Quando o aplicativo usa um proxy gratuito ou um caminho sem servidor, seu provedor de internet também vê quais sites você acessa.

## Se não funcionar

- **“Ainda não”.** A internet funciona, mas esta rede bloqueou tudo o que o aplicativo encontrou. Toque em **Tentar de novo**.
- **Não ajudou.** Deixe o aplicativo aberto e conecte-se a outra rede Wi-Fi ou ao roteador Wi-Fi de um celular. Por meia hora, o aplicativo tenta de novo sozinho. Se nada acontecer, toque em **Tentar de novo**.
- **“Esta rede pede que você entre ou pague antes.”** Abra qualquer site no navegador e faça isso. A busca continua sozinha.
- **Nada ajuda.** Tente de novo mais tarde ou em outra rede: proxies gratuitos aparecem e desaparecem. Se comprou um proxy, [conecte-se por ele](own-proxy.pt.md).
- **A parte que falta não baixa.** Toque no botão de novo. O download continua de onde parou.
- **Um site continua sem abrir.** Toque em **Um site não abre?** e [digite o endereço](site-does-not-open.pt.md).
- **Um programa não passa pela VPN.** Ative [**Todo o computador**](whole-computer.pt.md).
- **O banco não funciona.** Toque em **Desconectar** enquanto usa o banco ou [deixe o banco passar fora da VPN](whole-computer.pt.md#só-alguns-sites).
- **A internet sumiu depois de uma falha.** Abra o aplicativo de novo. [Saiba mais](it-does-not-work.pt.md#a-internet-sumiu-por-completo).

## O que mais você pode fazer

- **Escolher um país.** Toque em **País**. No início, a opção é **O mais rápido**. Enquanto estiver conectado, toque no cartão com o nome do país.
- **Não fazer nada quando um servidor parar.** O aplicativo passa para o próximo sozinho. Se você permitiu servidores gratuitos, ele pode usar o servidor de outra pessoa mesmo que tenha começado pelo seu proxy.
- **Fechar a janela.** A conexão continua. Para desconectar, abra o Proxy Workbench de novo. No Mac, o menu perto do relógio também permite fazer isso.
- **Reiniciar o computador.** Marque **Conectar ao ligar o computador** em **Todos os métodos e ajustes → Escolher quais sites usam a conexão**. Assim, o aplicativo inicia e conecta de novo. Com **Todo o computador** ativado, pressione **Conectar** você mesmo: o sistema pede autorização toda vez.
- **Indicar sites que precisam abrir.** Pressione **Todos os métodos e ajustes**, depois **Definir quais sites devem abrir** e **Quais sites precisam abrir?**. Digite até oito e pressione **Salvar**. O aplicativo só conecta por um caminho que abra todos eles.
- **Esconder sempre seu endereço.** Algumas opções abrem o site sem servidor, e então o site vê seu endereço. Pressione **Todos os métodos e ajustes**, depois **Escolher quais sites usam a conexão**, marque **Sempre ocultar meu endereço** e pressione **Salvar**. O aplicativo ignora esses caminhos. Chamadas no navegador e alguns programas ainda podem passar fora da VPN: ative também [**Todo o computador**](whole-computer.pt.md).

## Para quem entende do assunto

- **Tor.** Instale o Tor Browser em [torproject.org](https://www.torproject.org/). Pressione **Todos os métodos e ajustes**, depois **Para quem entende do assunto** e **Tor**. Pressione **Ativar**, volte à primeira página e pressione **Conectar**. O Tor é lento, e seu provedor pode ver que você o usa, mas não quais sites acessa.
- **Cloudflare WARP.** Pressione **Todos os métodos e ajustes**, depois **Para quem entende do assunto** e **Cloudflare WARP**. Marque **Aceito os termos da Cloudflare** e pressione **Obter uma chave**.
- **Mais opções.** [Conecte seu próprio servidor](i-have-a-key.pt.md) ou [compartilhe sua internet](help-relatives.pt.md).

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
