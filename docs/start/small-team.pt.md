---
layout: guide
lang: pt
title: "Pequeno escritório, saída de pessoas e perfis de clientes"
description: "Compartilhe acesso com até dez pessoas, revogue quando alguém sair e mantenha as contas de clientes separadas."
entrance: expert
order: 34
---

# Pequeno escritório, saída de pessoas e perfis de clientes

[English](small-team.md)

Você lidera uma pequena equipe ou agência e precisa convidar até dez pessoas, cortar o acesso quando alguém sair e manter as contas dos clientes separadas.

1. Primeiro prepare servidores confiáveis. Confira a licença e as regras do trabalho ([Posso usar o Proxy Workbench no trabalho?](use-at-work.pt.md)). Use [seu próprio servidor](own-server.pt.md) ou proxies pagos pela equipe, nunca servidores gratuitos de desconhecidos para dados de trabalho.
2. Convide até dez pessoas com limites e validade. Em **Internet → Todos os métodos e ajustes → Para quem entende do assunto → Compartilhar minha internet**, defina o número de convidados (até 20), o tráfego diário por pessoa e os dias (de 1 a 365), revise as portas abertas e envie um convite separado para cada pessoa ([Dar acesso a outras pessoas](../vpn/access-for-others.md)). Os sites abertos pelos convidados verão seu endereço IP. Para assinaturas privadas por dispositivo (até 32 acessos ativos, de 60 segundos a 90 dias), use [Device grants](../vpn/vpn-grants.md). Para acesso somente leitura via API v1 a pools ou coleções, use [Team access](../gateway/team-access.md).
3. Revogue o acesso quando alguém sair. Em **Compartilhar minha internet**, pressione **Desativar** na linha dessa pessoa para que todos os outros continuem trabalhando (convidados em Hysteria 2 talvez precisem reconectar). Para assinaturas de dispositivo, abra **Fontes → Gerir o acesso aos dispositivos** e escolha **Revogar acesso** (ou execute `vpn-grants revoke`). Para chaves de API, execute `team-access revoke --key-id <ID>`.
4. Troque chaves estáticas compartilhadas. Revogar uma assinatura impede novos downloads, mas não remove uma chave estática já salva em um aparelho antigo. Substitua essa chave no seu servidor.
5. Separe as contas dos clientes da agência (com permissão do cliente). Guarde o proxy dedicado de cada cliente em **Meus proxies**, ou crie uma porta TCP local por cliente em **Gateway Rotativo → Portas de grupo** ([Portas de grupo](../gateway/group-ports.md)).
6. Vincule cada porta de cliente ao seu próprio perfil de navegador. Exporte as portas para a extensão do navegador ([Grupos de navegador](../gateway/browser-groups.md)) ou envie-as para perfis separados com **Para um navegador antidetect** ([Navegadores antidetect](../gateway/antidetect.md)).

## Se não funcionou

Se o seu provedor bloquear compartilhamento de entrada, considere [seu próprio servidor](own-server.pt.md). As portas de grupo iniciam desligadas depois de reiniciar o aplicativo, então ative-as de novo quando precisar. Se um ex-colega ainda conseguir conectar, verifique se nenhuma chave estática separada foi copiada para o aparelho dele.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
