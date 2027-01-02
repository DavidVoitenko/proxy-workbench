---
layout: guide
lang: pt
title: "Prepare um arquivo de roteador para o seu próprio servidor VPN"
description: "Crie um perfil WireGuard para seis famílias de roteadores ou um perfil VLESS para OpenClash. Confira o arquivo offline e guarde como voltar atrás."
entrance: open
order: 34.1
---

# Prepare um arquivo de roteador para o seu próprio servidor VPN

[English](home-router.md)

Você precisa do [seu próprio servidor](own-server.pt.md) e de um perfil de cliente separado para o roteador. Não use o mesmo cliente WireGuard no celular ao mesmo tempo. Não coloque listas públicas grátis no roteador. O comando lê um arquivo local e não tem como confirmar quem é o dono do servidor.

## Preparar o arquivo

1. **Primeiro, salve um backup no computador.** Anote o DNS, as rotas, as regras de aparelhos e os ajustes de VPN atuais. Mantenha o computador ligado ao roteador por cabo durante o teste. Use um nome novo para o perfil.
2. No Linux ou macOS com o Proxy Workbench instalado, salve o seu perfil pessoal como `input.conf` em uma pasta local privada. O limite é 16 KiB. Use um arquivo comum e deixe a chave fora da linha de comando.
3. Escolha um nome na primeira coluna abaixo. Para Keenetic, por exemplo, execute

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Abra `router-kit/steps.txt` antes de importar. O programa verifica o perfil offline, grava o arquivo de importação com permissão `0600` e não altera o roteador. Escolha uma pasta nova a cada vez. Mantenha a pasta e o backup privados.

O WireGuard precisa de um arquivo de cliente padrão com uma interface, um peer, um endereço IPv4 e `AllowedIPs = 0.0.0.0/0`. Se você incluir um endereço IPv6, adicione `::/0` junto. Um perfil só IPv4 também pode listar `::/0` para evitar que o tráfego IPv6 passe fora do túnel. Scripts, domínios de busca, AmneziaWG e rotas sobrepostas são recusados. O programa grava um `home.conf` limpo e o analisa de novo. Confira se o seu modelo aceita IPv6, DNS e campos extras antes de importar.

VLESS é para `openwrt` com [OpenClash](https://github.com/vernesong/OpenClash) e um núcleo Mihomo compatível. Salve um único link VLESS com verificação de certificado TLS ou Reality no arquivo de entrada. O comando gera `home.yaml`. No OpenClash, use **Config Manage → Upload**. Confira os ajustes de rotas e de DNS antes de ativar. Esse é um pacote separado para OpenWrt. Nenhum outro item da tabela aceita VLESS neste comando.

## Onde importar o WireGuard

Siga o guia do fabricante do seu modelo. Se o cliente citado ou a opção de importação não existir, pare por aqui.

| Nome | Importação e rotas |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) com [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). Em Network → Interfaces, adicione uma interface WireGuard VPN chamada `pwhome`. Use Load configuration. Confira a zona de firewall, o encaminhamento e Route Allowed IPs. Uma rota padrão pode afetar a casa toda. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) com WireGuard. Em Other connections → WireGuard, selecione Import from a file. Confira o [acesso à internet pelo túnel](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) e as prioridades de conexão. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) com `wg-import config-file`. Envie `home.conf` em Files e use o comando de importação de `steps.txt`. Apague o arquivo enviado depois de importar. Confira o endereço da interface, as rotas, o firewall e o source NAT. Só importar ainda não direciona a TV. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) com WireGuard Client. Em VPN → VPN Client, escolha WireGuard, importe o arquivo e defina a regra do aparelho no VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). Em VPN → WireGuard Client, adicione um perfil manualmente e envie o arquivo. Escolha o perfil e os aparelhos no VPN Dashboard. |
| `fritzbox` | [FRITZ!OS com importação WireGuard de provedor](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Em Internet → Permit Access → VPN (WireGuard), adicione uma conexão de rede. Escolha uma configuração existente para o lado remoto e importe o arquivo. Confira quais aparelhos vão usá-la. |

## Verificar e desfazer

Antes de ativar, confira DNS, IPv6 e a opção de bloquear o tráfego quando o túnel cair. Sem isso, o roteador pode mandar dados direto. Se puder, comece com um único aparelho. [Verifique o endereço dele](check-connection.pt.md) e confirme que uma página nova para de carregar quando você desliga o servidor VPN.

Para desfazer, remova a nova regra do aparelho, desative e exclua o novo perfil e restaure as rotas, o firewall e o DNS originais. No OpenWrt, `ifdown pwhome` desliga apenas a interface criada com esse nome. No OpenClash, pare o serviço e restaure o arquivo e o modo anteriores. No MikroTik, confira o nome da interface antes de desativar. Restaurar o backup completo também desfaz mudanças mais recentes e reinicia o roteador. Leia primeiro os passos separados em `steps.txt`.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
