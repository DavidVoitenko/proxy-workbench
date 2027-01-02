---
layout: guide
lang: pt
title: "Um recado para jornalistas"
description: "O que uma VPN protege, o que ela não esconde e quando você deve usar o Tor Browser."
entrance: open
order: 4.3
---

# Um recado para jornalistas

[English](for-journalists.md)

Você lida com fontes sensíveis ou sites bloqueados e precisa saber o que uma VPN protege, o que ela expõe e quando usar o Tor.

1. Conheça os limites de qualquer VPN. Ela transfere a confiança do seu provedor de internet para o dono do servidor. Nunca use servidores gratuitos de desconhecidos para fontes, rascunhos, contas ou senhas ([É seguro?](is-it-safe.pt.md)). Seu provedor ainda pode perceber o uso de VPN, e qualquer site em que você entrar continua sabendo sua conta.
2. Para o dia a dia, considere usar [seu próprio servidor](own-server.pt.md). Quando nenhum servidor sozinho deve ver ao mesmo tempo seu endereço e seus sites, escolha a proteção **Dupla** ou **Selada** (**Internet → Todos os métodos e ajustes → Proteção: normal, selada ou dupla** no computador; **Mais → Proteção** no Android; veja [Proteção dupla](../vpn/double-protection.md)). No computador, ative **Todo o computador** com bloqueio se cair ([Escolher o que passa pela VPN](whole-computer.pt.md)).
3. Se precisar proteger sua identidade, entenda o que o Tor Browser consegue e não consegue esconder. Sites podem reconhecer um navegador comum pelos cookies e configurações mesmo com VPN ou Tor. Baixe o [Tor Browser](https://www.torproject.org/download/) oficial e leia o [Manual do Tor Browser](https://tb-manual.torproject.org/). O Proxy Workbench também pode usar **Pelo Tor** com pontes quando caminhos mais rápidos falham ([Tor e WARP](../vpn/tor-and-warp.md)), mas a rede ainda pode perceber o Tor.
4. Deixe o celular mais discreto se o ícone da VPN gerar risco. No Android, abra **Mais → Um aplicativo que não chama atenção** para usar ícone e nome neutros (Calculadora, Notas, Clima ou Relógio), bloqueio do aplicativo ou **Apagar tudo**. O Android continua mostrando o nome real nas configurações do sistema e o ícone de VPN na barra de status enquanto estiver conectado.
5. Compartilhe o aplicativo sem internet quando downloads estiverem bloqueados. Siga os passos para Wi-Fi local ou um arquivo `.pwopen` criptografado em um pendrive ([Passar o aplicativo sem internet](without-internet.pt.md)).

## Se algo deu errado

Pare de enviar dados sensíveis. Evite publicar detalhes sensíveis abertamente no GitHub, porque publicações e estrelas aparecem junto ao nome da sua conta. Se você digitou credenciais em servidor de desconhecido ou viu um [aviso de certificado](certificate-error.pt.md), siga os passos de recuperação em [É seguro?](is-it-safe.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
