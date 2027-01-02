---
layout: guide
lang: pt
title: "Acesso remoto ao computador de casa"
description: "Acesso remoto ao computador de casa: Moonlight, Steam Link, TCP. Deixe o computador ligado. Com CGNAT, talvez seja preciso um intermediário."
entrance: open
order: 34.4
---

# Acesso remoto ao computador de casa

[English](home-pc-remote.md)

| Predefinição | Portas permitidas | O que continua fechado |
| --- | --- | --- |
| `desktop` | TCP `3389` (ou uma porta personalizada, por exemplo `5900` para VNC) | Todas as outras portas, rede local de casa, internet |
| `files` | TCP `22` (ou uma porta personalizada, por exemplo `445` para SMB) | Todas as outras portas, rede local de casa, internet |
| `single` | Uma porta à sua escolha (`tcp`, `udp` ou ambas) | Todas as outras portas, rede local de casa, internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | Todas as outras portas, rede local de casa, internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | Todas as outras portas, rede local de casa, internet |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## Gerenciar pela janela

Abra **Internet → Todos os métodos e ajustes → Computador de casa em outra cidade** (ou busque **Computador de casa** na página **Ferramentas**).

1. **Fechado por padrão.** Até você conferir uma prévia e ativar o acesso, o app não cria arquivo de armazenamento nem abre portas.
2. **Escolha o que abrir:** área de trabalho (`RDP · TCP 3389` ou `VNC · TCP 5900`), arquivos (`SFTP / SSH · TCP 22` ou `SMB · TCP 445`), **Moonlight**, **Steam Link** ou uma porta personalizada (`TCP`, `UDP` ou ambas).
3. **Defina um prazo obrigatório.** Não dá para ativar o acesso sem um prazo entre 1 hora e 30 dias (720 horas). Depois disso o app revoga o dispositivo, e você o remove do WireGuard manualmente (passo 7).
4. **Confira a prévia.** Escolha **Ver o que vai mudar**, confira as portas, o prazo, o aviso sobre NAT e o que os outros veem (seu provedor vê o endereço de casa e a conexão direta fora da VPN atual, enquanto o tráfego dentro do WireGuard continua criptografado). Depois, escolha **Ativar acesso e obter código**.
5. **Conecte seu segundo dispositivo.** Envie o código de uso único em particular, ou escolha **Preparar perfil WireGuard** e importe o arquivo `.conf` (ou código QR) no WireGuard do segundo dispositivo. Você também pode resgatar um código de uso único gerado pelo terminal em **Ativar um código de uso único existente**.
6. **Feche as outras portas e inicie o túnel em casa.** Escolha **Perfil para este computador**. Primeiro libere só as portas escolhidas para os endereços `10.66.0.0/24` no firewall deste computador e só depois aplique o perfil no WireGuard. O WireGuard sozinho não limita portas: sem essa regra, o segundo dispositivo enxerga tudo o que este computador deixa aberto na rede.
7. **Desligar.** **Desligar** revoga um dispositivo; **Desativar acesso** revoga todos. Um túnel WireGuard já aberto não fica sabendo disso: desligue-o lá ou aplique o novo perfil para este computador. Faça o mesmo quando o prazo acabar. A lista mostra quais dispositivos aguardam ativação e quais têm acesso válido. Conexões feitas pelo próprio WireGuard não aparecem ali — você as vê no app do WireGuard.

Modos ativos de proteção (bloqueio sem VPN, Sempre ocultar, proteção dupla ou Tor) fazem o app recusar novos acessos e interromper a própria sessão. Se você iniciou um túnel no WireGuard, desligue-o lá. Atrás do NAT do provedor, conexões diretas recebidas podem falhar; nesse caso, use seu próprio relay acessível (`HOST:PORT`).

## Pelo terminal

### 1. WireGuard · UDP 51820

Deixe o computador de casa ligado e sem entrar em suspensão. Substitua HOST por um endereço WireGuard acessível de fora. Com CGNAT, talvez seja preciso um intermediário existente (`--relay HOST:PORT` em vez de `--endpoint`). A prévia confere os dados sem abrir portas nem testar acessibilidade. Sem endereço, o padrão é local neste computador.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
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

[Usar a internet de casa em viagens](home-exit.pt.md) · [Jogar Minecraft com um amigo](minecraft-with-friend.pt.md)

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
