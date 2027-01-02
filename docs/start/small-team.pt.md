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
2. Para até dez pessoas com um único endereço IPv4 compartilhado em um servidor Linux dedicado, execute o comando passo a passo para equipe ([Um servidor Linux sem tela](../vpn/linux-server.md#team-server-for-up-to-ten-people)). Ele mantém o compartilhamento desligado até você passar `--confirm`, aceita até três dispositivos por pessoa, mostra limites diários de tráfego, velocidade e validade, e permite atualizar limites (`limits`) ou mostrar uma unidade `systemd` (`service`) sem alterar o sistema.
3. Se preferir compartilhar a partir do seu computador, abra **Internet → Todos os métodos e ajustes → Para quem entende do assunto → Compartilhar minha internet**, defina o número de convidados (até 20), o tráfego diário por pessoa e os dias (de 1 a 365), veja antes as portas abertas e envie um convite separado para cada pessoa ([Dar acesso a outras pessoas](../vpn/access-for-others.md)). Os sites abertos pelos convidados verão seu endereço IP. Para assinaturas privadas por dispositivo (até 32 acessos ativos, de 60 segundos a 90 dias), use [Device grants](../vpn/vpn-grants.md). Para acesso somente leitura via API v1 a pools ou coleções, use [Team access](../gateway/team-access.md).
4. Revogue tudo de um colega que está saindo em uma só ação. Vincule uma vez os IDs de acesso e os IDs das chaves de API de convidado de cada colega com `team bind <member> <id>`. Quando alguém sair, veja a prévia com `team leave <member>` e confirme com `team leave <member> --confirm`: isso revoga todos os dispositivos dessa pessoa no servidor, apaga os arquivos antigos de convite privado, revoga os acessos de dispositivo e as chaves de API de convidado vinculados, e mostra listas separadas de `closed` e `failed`. No compartilhamento pelo computador, pressione **Desativar** na linha dessa pessoa (convidados em Hysteria 2 talvez precisem reconectar).
5. Use o login com conta de trabalho (OIDC) para a API HTTP quando precisar. Copie o exemplo pronto em [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) (`oauth2-proxy` + `Caddy`): o contêiner da API fica em uma rede Docker só interna, sem portas publicadas, e desativar uma conta de trabalho fecha o acesso na próxima verificação `OIDC_COOKIE_REFRESH` (15 minutos por padrão). Esse exemplo protege só o acesso HTTP/API; para túneis VPN, revogue a pessoa com `team leave` ou gerencie os dispositivos pela sua própria rede Headscale/Tailscale ([Usar um nó de saída pessoal do Tailscale](../gateway/tailnet-exit.md)).
6. Troque chaves estáticas compartilhadas. Revogar uma assinatura impede novos downloads, mas não remove uma chave estática já salva em um aparelho antigo. Substitua essa chave no seu servidor.
7. Separe as contas dos clientes da agência (com permissão do cliente). Guarde o proxy dedicado de cada cliente em **Meus proxies**, ou crie uma porta TCP local por cliente em **Gateway Rotativo → Portas de grupo** ([Portas de grupo](../gateway/group-ports.md)).
8. Vincule cada porta de cliente ao seu próprio perfil de navegador. Exporte as portas para a extensão do navegador ([Grupos de navegador](../gateway/browser-groups.md)) ou envie-as para perfis separados com **Para um navegador antidetect** ([Navegadores antidetect](../gateway/antidetect.md)).

## Se não funcionou

Se o seu provedor bloquear conexões de entrada no compartilhamento, considere [seu próprio servidor](own-server.pt.md). As portas de grupo ficam desligadas depois de reiniciar o aplicativo, então ative-as de novo quando precisar. Se um ex-colega ainda conseguir conectar, verifique se nenhuma chave estática separada foi copiada para o aparelho dele.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
