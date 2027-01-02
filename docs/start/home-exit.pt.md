---
layout: guide
lang: pt
title: "Usar a internet de casa em viagens"
description: "Usar a internet de casa em viagens. O IPv4 passa por casa. O IPv6 pode sair diretamente. Configure o encaminhamento, o NAT e o DNS em casa."
entrance: open
order: 34.3
---

# Usar a internet de casa em viagens

[English](home-exit.md)

Quando você viaja, talvez queira que os sites vejam a conexão da sua casa em vez do Wi-Fi de um hotel. O [guia do gateway doméstico](home-gateway.pt.md) cobre aparelhos que ficam dentro da rede de casa. Esta página trata de sair de casa e direcionar seu notebook ou celular de volta pelo computador de casa.

Tudo aqui começa desligado. Você só ativa depois de conferir a prévia e confirmar.

## No aplicativo

Aqui não são necessários comandos, permissões de administrador nem WireGuard. O app abre uma porta no roteador, gera um código próprio para cada aparelho seu e mostra quem está conectado.

Você precisa de um computador de casa que fique ligado e sem entrar em suspensão, além do celular ou notebook que viaja com você. Comece em casa, antes de sair.

1. Abra **Internet → Todos os métodos e ajustes → Para quem entende do assunto → Sair pela internet de casa em viagem**.
2. Pressione **Verificar a rede da minha casa**. O app pergunta o endereço da sua casa ao roteador e ao servidor `stun.cloudflare.com`. A verificação não abre nada. Se houver uma VPN ligada para o computador inteiro, desligue-a antes.
3. Se der para acessar sua casa de fora, dê um nome ao aparelho e pressione **Ver o que vai mudar**. O app mostra as portas. Depois, pressione **Ativar**.
4. Aparece um código QR. No celular, leia-o no Workbench VPN ou em outro app de VPN compatível com VLESS. Para um notebook, pressione **Copiar convite** e adicione-o no Proxy Workbench como chave própria.
5. Teste antes de sair: desligue o Wi-Fi do celular e conecte-se pela internet móvel. A janela passa a mostrar “Verificado de fora”.

Pressione **Adicionar aparelho** para cada aparelho extra. Seus próprios aparelhos não têm limite de tráfego nem de tempo. Cada código funciona em no máximo dois endereços ao mesmo tempo.

A lista mostra quais aparelhos estão conectados, quando cada um se conectou pela última vez e quanto tráfego já usou. O app não mostra nem registra os sites que você abre. Se você perder um celular, pressione **Remover** ao lado dele e o código para de funcionar na hora. **Desativar** desconecta todos e fecha a porta no roteador. Os códigos ficam salvos para a próxima vez.

Marque **Ligar sozinho quando o app iniciar** se quiser se prevenir contra quedas de energia. Depois de reiniciar, o app espera a rede e o roteador e abre a entrada de novo. O próprio app precisa iniciar com o computador, o que você ativa nas configurações dele.

### O que os outros veem

- Os sites veem o endereço da sua casa. Tudo o que seus aparelhos fizerem parece feito de casa.
- Seus aparelhos não entram na rede doméstica, no roteador nem neste computador. A porta de e-mail 25 fica fechada.
- O tráfego passa duas vezes pelo provedor de casa: primeiro até a sua casa, depois até o site. O limite é a velocidade de envio da internet de casa.

### Quando não dá para acessar a sua casa

| Resposta da verificação | O que significa | O que fazer |
| --- | --- | --- |
| O roteador não abre portas sozinho | UPnP e NAT-PMP estão desligados no roteador | Ative um deles e verifique de novo. Ou abra a porta manualmente como descrito abaixo |
| Muitas casas atrás de um só endereço (CGNAT) | O provedor não deu a você um endereço IPv4 próprio | Peça ao provedor um endereço IPv4 público |
| NAT duplo | Seu roteador está atrás de um segundo roteador ou do modem do provedor | Coloque o aparelho de fora em modo bridge ou abra a porta nos dois |
| Só redes com IPv6 | Não dá para acessar sua casa por IPv4, mas dá por IPv6 | Ative assim mesmo. Redes sem IPv6, como o Wi-Fi de muitos hotéis, não vão conectar |

Para abrir uma porta manualmente, procure “Encaminhamento de portas” (ou “Port forwarding”) na página do roteador. Digite o número da porta e o endereço do computador indicados pelo app, com TCP e UDP. O número é o mesmo por fora e por dentro. Depois, marque “Eu mesmo abri a porta no roteador” na janela. Na mesma página do roteador, compare o endereço da internet (WAN) com o que aparece na janela. Se forem diferentes, sua casa está atrás do endereço do provedor e abrir a porta não vai adiantar.

Se você não puder mudar a rede, há dois outros caminhos. O [Tailscale](#caminho-2-nó-de-saída-tailscale) atravessa essas redes sozinho. Já [um servidor próprio](buy-own-vpn.pt.md) não depende da internet de casa, mas os sites veem o endereço do servidor e não o da sua casa.

### Quando o endereço da sua casa muda

Seu provedor pode dar outro endereço à sua casa. Aí os códigos antigos param de funcionar e o aparelho na lista pede um novo. Fazer isso durante uma viagem é difícil, então configure antes um nome que acompanha o endereço (DDNS): muitos roteadores têm essa opção. Digite esse nome em **Nome da sua casa na internet (DDNS), se houver** antes de ativar a saída.

## Caminho 1: comandos para WireGuard

Você pode emprestar a conexão do computador de casa para si mesmo em viagem de dois jeitos integrados:

O aparelho em viagem envia o tráfego IPv4 pelo computador de casa. Configure o encaminhamento, o NAT e o DNS em casa primeiro. O IPv6 ainda pode sair diretamente. Desative o túnel para voltar à rede normal.

`0.0.0.0/0` · DNS `10.66.0.1`

### 1. WireGuard · UDP 51820

Deixe o computador de casa ligado e sem entrar em suspensão. Substitua HOST por um endereço WireGuard acessível de fora. Com CGNAT, talvez você precise de um intermediário existente (`--relay HOST:PORT` em vez de `--endpoint`). A prévia confere os dados sem abrir portas nem testar acessibilidade. Sem endereço, o padrão é local neste computador.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

### 2. CODE → WireGuard

No mesmo computador de casa e com a mesma pasta de dados, substitua CODE pelo código de confirmação da prévia em até dois minutos. Execute os dois comandos na ordem. Quando o segundo comando aguardar a entrada, cole o convite de uso único (ele expira em 15 minutos por padrão).

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envie em particular apenas o perfil do cliente para o outro dispositivo e importe-o no WireGuard. Guarde o perfil do host do próximo comando no computador de casa. Aplique-o lá e limite o acesso com o firewall antes de conectar. Os comandos preparam os arquivos; WireGuard, roteamento e restrições de porta precisam ser configurados à parte. Essa conexão direta passa fora da VPN atual — mantenha-a desligada se isso conflitar com a sua proteção.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Desative o túnel, consulte o ID e substitua PEER_ID. Após a revogação ou o vencimento, aplique o perfil atualizado do host ou remova o dispositivo no WireGuard. Uma cópia já importada continua ativa até ser atualizada.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

## Caminho 2: nó de saída Tailscale

Se você já usa o Tailscale nos seus aparelhos, ele cuida da travessia de NAT sozinho, sem mexer no roteador:

1. Instale o Tailscale no computador de casa e entre na sua conta pessoal.
2. Nas configurações do Tailscale no computador de casa, ative **Advertise exit node** (no Linux: `tailscale set --advertise-exit-node`).
3. Aprove o computador de casa como nó de saída no painel de administração do Tailscale. Mantenha-o pessoal e sem etiquetas se quiser que o Workbench no Linux faça o gerenciamento.
4. No seu aparelho em viagem:
   - **Linux com Proxy Workbench:** siga [Usar um nó de saída pessoal do Tailscale](../gateway/tailnet-exit.md) ou execute `proxy-workbench tailnet-exit list`, depois `preview`, depois `apply --confirm`. Você também pode abrir **Gateway → Saída doméstica através do Tailscale** no aplicativo.
   - **Windows, macOS, Android, iPhone:** abra o app do Tailscale, escolha **Exit Node** e selecione o computador de casa.
5. Ao terminar, desative o nó de saída no Tailscale (ou execute `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm` no Linux).

[VPN para a casa inteira: console, TV, iPhone](home-gateway.pt.md) · [Configure seu próprio servidor](own-server.pt.md)

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
