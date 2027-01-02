---
layout: guide
lang: pt
title: "Jogar Minecraft com um amigo"
description: "Jogar Minecraft com um amigo: Java, Bedrock, LAN. Deixe o computador ligado. Com CGNAT, talvez seja preciso um intermediário."
entrance: open
order: 34.5
---

# Jogar Minecraft com um amigo

[English](minecraft-with-friend.md)

Para um mundo em LAN, substitua 51234 pela porta mostrada no chat do jogo. Abra o mundo antes de conectar. Para servidores públicos, veja [Minecraft](minecraft.pt.md).

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## Pela janela do aplicativo

O caminho mais curto fica em **Internet → Todos os métodos e ajustes → Jogos → Convide um amigo para jogar Minecraft**:

1. Escolha **Minecraft Java** ou **Minecraft Bedrock**. Se quiser, informe uma porta personalizada de LAN (por exemplo, `51234`) e um endereço WireGuard acessível (`host:port`).
2. Confirme a autorização e pressione **Criar convite**. A janela mostra o endereço no jogo (`10.66.0.1:port`), botões para copiar o link `wireguard://` e a configuração do cliente, além de um código QR do WireGuard para o seu amigo (o link em si fica oculto na tela porque contém uma chave privada). Seu amigo verá o endereço deste computador.
3. Guarde a configuração deste computador somente aqui. Primeiro libere no firewall apenas a porta do jogo para os endereços `10.66.0.0/24` e depois aplique a configuração no WireGuard. O WireGuard sozinho não limita portas. Sem essa regra, seu amigo verá tudo o que este computador deixa aberto na rede. Envie apenas o link, o código QR ou a configuração do cliente em particular para o seu amigo.
4. Você acompanha a conexão do seu amigo no aplicativo WireGuard. O status **Amigo conectado** na lista de convites aparece apenas quando a conexão passa pelo acesso local do aplicativo.
5. Depois de jogar, desative o túnel no WireGuard e pressione **Fechar acesso**. O aplicativo revoga todos os convites do Minecraft, mas não desliga um túnel que já esteja rodando. Os modos de proteção ativos (bloqueio de emergência, Sempre ocultar meu endereço, proteção extra ou Tor) sempre têm prioridade e bloqueiam convites.

**O túnel do WireGuard funciona separado do aplicativo.** Quando o tempo acabar ou você fechar o acesso na janela, desligue o túnel também no WireGuard ou coloque o novo perfil lá: o perfil antigo continua funcionando até você removê-lo. As outras portas são fechadas pelo firewall deste computador, então configure-o antes de conectar.

## 1. WireGuard · UDP 51820

Mantenha o computador de casa ligado e sem hibernar. Substitua HOST por um endereço WireGuard acessível. Com CGNAT, talvez seja preciso usar um intermediário já existente (`--relay HOST:PORT` em vez de `--endpoint`). A prévia verifica os dados informados sem abrir portas nem testar se o endereço responde. Se você não informar um endereço, o padrão é local neste computador.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

No mesmo computador de casa e com a mesma pasta de dados, substitua CODE pelo código de confirmação mostrado na prévia em até dois minutos. Execute os dois comandos na ordem. Quando o segundo comando aguardar a entrada, cole o convite de uso único. Por padrão, ele expira em 15 minutos.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envie em particular apenas o perfil do cliente gerado para o outro dispositivo e importe-o no WireGuard. Guarde o perfil do host do próximo comando no computador de casa. Aplique-o lá e limite o acesso no firewall antes de conectar. Os comandos apenas preparam os arquivos. O WireGuard, o roteamento e as restrições de porta precisam ser configurados separadamente. Essa conexão direta passa fora da VPN atual. Mantenha-a desativada se isso entrar em conflito com a sua proteção.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Desative o túnel, confira o ID e substitua PEER_ID. Após a revogação ou o vencimento, aplique o perfil do host atualizado ou remova o dispositivo (peer) no WireGuard. Uma cópia já importada continua ativa até ser atualizada.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Servidor de Minecraft recusa VPN ou proxy](minecraft.pt.md) · [Usar a internet de casa em viagens](home-exit.pt.md)

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
