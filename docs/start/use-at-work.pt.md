---
layout: guide
lang: pt
title: "Posso usar o Proxy Workbench no trabalho?"
description: "O uso comercial e interno é permitido pelas licenças AGPL-3.0 e GPL-3.0. O que a licença quer dizer em palavras simples e o que perguntar à equipe de TI."
entrance: open
order: 4.8
---

# Posso usar o Proxy Workbench no trabalho?

[English](use-at-work.md)

Sim. As licenças de código aberto do Proxy Workbench permitem o uso gratuito em empresas, inclusive para trabalho comercial e interno. Antes de instalar em um computador do trabalho ou rodar na rede da empresa, pergunte ao administrador de TI. Esta página não é aconselhamento jurídico.

## AGPL-3.0 e GPL-3.0 em palavras simples

- **Programa de computador, pacote Python e contêiner:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **App Android:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (o motor Mihomo vem embutido nele).
- **Uso interno e comercial:** permitido gratuitamente. Rodar cópias dentro de uma mesma organização não conta como distribuição ([FAQ da GNU GPL](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Alterações mantidas dentro da empresa:** você não precisa publicá-las se ninguém fora da organização receber a cópia modificada nem acessá-la pela rede.
- **Alterações compartilhadas fora ou pela rede:** se passar uma cópia modificada a terceiros ou, sob a AGPL-3.0, deixar usuários externos acessarem uma versão modificada pela rede, você precisa fornecer o código-fonte modificado sob a mesma licença ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Não há garantia.** Mais: [Licenças](../program/licences.md).

## Computador de trabalho e dados da empresa

1. **Pergunte ao administrador de TI antes.** Políticas corporativas costumam restringir instalar apps, mudar ajustes de proxy/DNS ou passar por fora do firewall da empresa.
2. **Nunca mande dados de trabalho por servidores de desconhecidos.** Servidores e proxies públicos grátis pertencem a desconhecidos que veem nomes de sites e tráfego sem criptografia ([É seguro?](is-it-safe.pt.md)). Para tarefas de trabalho, use só proxies aprovados pela empresa ou [seu próprio servidor](own-server.pt.md).
3. **Para revisão de segurança.** Todo endereço acessado e todo arquivo local estão documentados na [Referência técnica de privacidade](../privacy-technical.md). A verificação automática de atualizações pode ser desligada com `PROXY_WORKBENCH_UPDATES=off`.
4. **Leia as licenças dentro do app.** No computador, abra **Como funciona → Licenças**. No Android, abra **Mais → Ajuda → Licenças**.

Confira também as regras locais: [VPN é legal onde você mora?](is-vpn-legal.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
