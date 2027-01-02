---
layout: guide
lang: pt
title: "VPN para a casa inteira: console, TV, iPhone"
description: "Conecte um PlayStation, Xbox, Switch, Apple TV, TV ou celular por um único contêiner Docker no Linux, mudando só Gateway e DNS."
entrance: open
order: 34
---

# VPN para a casa inteira: console, TV, iPhone

[English](home-gateway.md)

## Vai servir para mim?

**O que você precisa:**

- Um computador Linux que fique ligado o tempo todo e se conecte ao roteador por **cabo Ethernet** (um Raspberry Pi com sistema de 64 bits, um mini computador ou um NAS que rode Docker com `macvlan`).
- Kernel Linux **4.11 ou mais recente**, `/dev/net/tun` e `nf_tables` (necessário para o modo fechado padrão). Muitos modelos antigos de NAS, inclusive muitos Synology, ficam sem `/dev/net/tun` após reiniciar ou rodam kernel 4.4 e não atendem a esses requisitos. Confira antes no computador Linux:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  A versão do kernel deve ser `4.11` ou maior e os dois caminhos precisam existir.
- Wi-Fi no computador Linux não funciona para este modo (`macvlan` exige placa com cabo), e o Docker no Windows e no Mac não consegue dar ao contêiner um endereço próprio na sua rede doméstica.

**Quando outro caminho é melhor:**

Se você não tem um computador Linux ligado sempre e conectado por cabo, o gateway Docker não vai servir para você. Ainda dá para rodar o [gateway web no Mac ou Windows](#sem-linux-no-mac-ou-windows) para aparelhos escolhidos (HTTP e HTTPS com nome de site visível), ou usar o [modo só DNS para uma TV](#se-você-só-pode-mudar-o-dns) se a TV só deixar mudar o DNS. Outros caminhos também continuam valendo:

- [Xbox](xbox.pt.md): ponto de acesso móvel do Windows, cabo Ethernet de um computador com Windows ou roteador.
- [PlayStation](playstation.pt.md) e [Nintendo Switch](nintendo-switch.pt.md): proxy de um celular Android ou de um computador.
- [Android TV e Google TV](android-tv.pt.md): instale o Workbench VPN direto na TV.
- Samsung, LG e Apple TV: cabo HDMI, espelhamento de tela inteira ou roteador ([TV, console ou roteador](tv-console-router.pt.md)).

Você roda um único contêiner nesse computador Linux e muda só **IP**, **Gateway** e **DNS** no aparelho. Nada é instalado no console ou na TV, e o roteador continua como está.

> **Limites sinceros:** servidores grátis pertencem a desconhecidos, e os donos deles veem quais sites sua casa abre (bancos, serviços de pagamento, contas de vendedor e serviços públicos [da nossa lista](../vpn/finance-domain-sources.md) vão direto, a menos que você ative a ocultação de endereço). Servidores grátis funcionam para loja, vídeo e downloads, **não** para jogos online com amigos: são lentos para jogar online e muitas vezes não passam UDP. Para jogar online ou usar todo dia em casa, o [seu próprio servidor](i-have-a-key.pt.md) é melhor.

### Se você só pode mudar o DNS

Em um computador Mac ou Windows, você pode rodar um modo simples só de DNS para uma TV que só deixa mudar o DNS:

```sh
python -m proxy_workbench.vpn.home.desktop tv --host 192.168.1.10 --device 192.168.1.60 --port 19101 --site example.com --router-dns 192.168.1.1 --allow-direct
```

Como funciona:

- Só os aparelhos indicados com `--device` recebem resposta. Isso não é um servidor DNS aberto, e cada pedido tem limites rígidos de tamanho e frequência.
- Para cada site listado em `--site` (e seus subdomínios), o DNS responde com o endereço deste computador e recusa atalhos IPv6 e HTTPS/SVCB.
- Conexões HTTPS com nome de site visível (SNI) seguem sem modificação pela porta fixa do seu servidor pessoal (`--port`). Essa porta precisa apontar para seu próprio servidor TLS, Reality ou WireGuard, com ocultação de endereço desligada e proteção única ligada.
- Os outros sites e o DNS deles vão direto pelo `--router-dns`. Você precisa passar `--allow-direct` para confirmar isso explicitamente.

Limites sinceros:

- Só HTTPS com nome de site visível é compatível. Encrypted ClientHello (ECH) e apps com DNS próprio não são capturados.
- Se uma proteção mais forte estiver ligada (bloqueio sem VPN, ocultação de endereço, proteção dupla ou Tor), o programa se recusa a iniciar.
- Para desfazer, pare o comando com `Ctrl+C` e volte o DNS da TV para **Automático**.

No contêiner Docker no Linux ainda não há modo só DNS. Você também pode [usar um roteador com seu próprio servidor](home-router.pt.md). Para apps com campos de proxy, usuário e senha, veja o [Home Assistant](home-assistant-vpn.pt.md).

### Se você usa Starlink

Você precisa de uma porta Ethernet no roteador ou de um adaptador compatível. Conecte o computador por cabo. A TV precisa conseguir alcançá-lo na mesma rede doméstica. Uma rede de convidados isolada pode impedir a TV de abrir a página de verificação. Use os endereços da sua própria rede como mostrado abaixo. Deixe o roteador no modo normal. Não precisa ativar Bypass nem abrir portas para a internet.

## Configuração

1. Baixe [compose.gateway.yml](../../compose.gateway.yml) para uma pasta no seu computador Linux com cabo (Raspberry Pi, mini computador ou NAS compatível).
2. Crie um arquivo `.env` ao lado dele com sua placa de rede com cabo, sub-rede doméstica, endereço do roteador e um endereço livre para o contêiner (escreva os valores entre aspas simples):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   O comando `ip route` nesse computador mostra esses números. Na linha `default via 192.168.1.1 dev eth0`, o roteador vem depois de `via` e a placa depois de `dev`. `PW_NET_CARD` deve ser a interface Ethernet com cabo ligada ao roteador, não o Wi-Fi. Para o contêiner, escolha um endereço que ninguém use, de preferência perto do fim da sub-rede.

   Tem uma chave ou assinatura? Coloque em `PW_VPN_KEY='...'` e remova `PW_VPN_STRANGERS`.
3. Inicie o contêiner: `docker compose -f compose.gateway.yml up -d`.
4. Espere até que `docker compose -f compose.gateway.yml ps` mostre `healthy`.
5. Mostre os números exatos e os passos para cada aparelho, além do país e do atraso do servidor em uso:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. No seu PlayStation, Xbox, Switch, Apple TV, TV (Android TV, Google TV, Samsung ou LG), iPhone, Android ou Windows, abra as configurações de rede, escolha IP e DNS **Manual** (ou **Estático**) e preencha os quatro valores mostrados pelo comando acima: endereço IP do aparelho, máscara de sub-rede (ou tamanho do prefixo), gateway (roteador) e DNS. No iPhone, toque em **Salvar** em **Configurar IP** primeiro, depois abra **Configurar DNS**, apague as entradas antigas, adicione o endereço DNS e toque em **Salvar**.

## Passos para uma TV

Os nomes dos menus variam um pouco conforme o modelo e o ano. Digite os quatro números mostrados pelo comando `steps` (IP do aparelho, máscara de sub-rede ou tamanho do prefixo, gateway e DNS). Tanto **Gateway** quanto **DNS** recebem o endereço do contêiner.

- **Android TV / Google TV:** se a TV permitir instalar arquivos APK, instalar o [Workbench VPN direto na TV](android-tv.pt.md) é mais simples e não precisa de computador Linux. Para usar o gateway doméstico, abra **Configurações → Rede e Internet → sua rede Wi-Fi ou Ethernet → Configurações de IP → Estático**. Digite o IP do aparelho, gateway, tamanho do prefixo (por exemplo `24`) e DNS 1.
- **Samsung (Tizen):** abra **Configurações → Geral (ou Conexão) → Rede → Status da rede → Configurações de IP**. Mude **Configuração IP** para **Inserir manualmente** (e **Configuração DNS** para **Inserir manualmente**, se aparecer separada), depois preencha Endereço IP, Máscara de Sub-rede, Gateway e Servidor DNS.
- **LG (webOS):** abra **Configurações (ícone de engrenagem) → Todas as configurações → Geral → Rede** (no webOS antigo: **Todas as configurações → Rede**). Escolha **Conexão com fio (Ethernet)** ou **Conexão Wi-Fi → Outras configurações de rede → Configurações avançadas de Wi-Fi → Editar**. Desative **Definir automaticamente**, preencha Endereço IP, Máscara de sub-rede, Gateway e Servidor DNS e escolha **Conectar**.
- **Roku:** o gateway não pode ser usado aqui. A [configuração de rede do Roku](https://support.roku.com/en-us/article/connect-to-wifi) pede só cabo ou Wi-Fi, a rede e a senha, sem campos de gateway ou DNS. Use um roteador com seu próprio servidor ou um [ponto de acesso do Windows](tv-samsung-lg.pt.md#through-a-windows-computer).

## Meu console está mesmo passando pela VPN?

**Em um aparelho com navegador** (TV, celular, computador), abra `http://` e o endereço do contêiner, por exemplo `http://192.168.1.250`. Depois de alguns segundos a página mostra uma destas mensagens:

- *Este aparelho passa pela VPN*, com o país e o atraso.
- *Este aparelho não passa pela VPN*, e o que preencher.
- *Nenhum servidor funciona agora*, e se o aparelho está bloqueado ou saindo direto.

A página só exibe informações. Não há nada para clicar nela, e ela abre só para aparelhos que podem usar o contêiner.

A marca verde “VPN está funcionando” aparece quando o navegador acessou a página interna do gateway tanto por endereço quanto por nome e o gateway está conectado à VPN. Isso testa a configuração do navegador. Não consegue verificar todos os apps nem IPv6. Para compartilhar o resultado, corte a captura deixando só o quadro com a marca e os três passos. O endereço do aparelho fica de fora.

**Para um console sem navegador**, pergunte ao contêiner por qual caminho cada aparelho saiu nos últimos dez minutos:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Agora: a VPN funciona, atraso 48 ms.

Aparelhos dos últimos 10 minutos:

  Aparelho       Pela VPN      Direto       Recusado
  192.168.1.50   há 5 s        -            -
  192.168.1.70   -             há 1 min     -   (sempre direto)
  192.168.1.99   -             -            há 2 min
```

O endereço do console está nas configurações de rede dele. Abra a loja nele e confira de novo: o tempo em **Pela VPN** precisa estar recente. **Recusado** também pode indicar uma conexão sem criptografia: com servidores grátis o contêiner bloqueia isso, porque o dono do servidor poderia ler. A lista fica na memória do contêiner por dez minutos e não guarda sites.

## Regras diferentes para aparelhos diferentes

Todos os ajustes vão no arquivo `.env`. Cada aparelho é indicado pelo endereço, e vários são separados por vírgulas. Por isso dê a esse aparelho um **endereço fixo**: digite manualmente no aparelho ou reserve no roteador. Depois de mudar, execute `docker compose -f compose.gateway.yml up -d`.

### A TV continua funcionando se a VPN cair

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Enquanto um servidor funcionar, a TV passa pela VPN como todos os outros. Quando nenhum funcionar, ela acessa a internet direto e os demais aparelhos ficam bloqueados. A troca leva cerca de um minuto, e assim que um servidor voltar a TV passa por ele de novo. Enquanto ela sair direto, os sites veem o seu endereço real e o que for bloqueado aí não abre.

Um aparelho que também estiver em `PW_VPN_DEVICES` continua bloqueado: essa lista significa “somente pela VPN”. Se o próprio contêiner for desligado, nenhum aparelho que o usa terá internet.

### Modo infantil

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Para esses aparelhos, o contêiner recusa sites adultos: cerca de 48.000 nomes da [lista pública de Steven Black](https://github.com/StevenBlack/hosts), e tudo abaixo deles. Ele baixa a lista pela VPN e renova uma vez por semana. Se a renovação falhar, a lista antiga continua valendo. Se não houver nenhuma lista, como na primeira vez, esses aparelhos ficam **sem internet** até ela chegar.

**Isso ajuda, mas não garante tudo.** Ele conhece só os nomes da lista, então um site novo passa, assim como imagens em buscadores, mensageiros e redes sociais. Uma criança contorna isso usando internet móvel, outra VPN ou proxy no aparelho, outro endereço ou gateway na rede, IPv6 ainda ligado no roteador ou um navegador que esconde os nomes dos sites. O contêiner também não ativa o filtro familiar de um DNS para um só aparelho, porque usa um único DNS para todos. Configure também o controle parental no celular, no console ou na TV.

### Menos anúncios

```sh
PW_VPN_BLOCK_ADS='yes'
```

Para todos os aparelhos, o contêiner recusa os nomes de anúncios e rastreadores, com a mesma lista do botão **Bloquear anúncios e rastreadores** do app de computador. Isso ajuda em TVs, onde não dá para instalar bloqueador. Anúncios que vêm do mesmo endereço do vídeo, como no YouTube, continuam. Se algum app parar de funcionar, remova a linha.

### Jogos

```sh
PW_VPN_UDP='yes'
```

Jogos e voz precisam de UDP, e muitos servidores grátis não passam UDP. Com esse ajuste, o contêiner testa até oito servidores ativos depois de conectar e fica com o que passa UDP com menor atraso. Isso leva cerca de meio minuto, e downloads podem cair nesse meio tempo. Ele não troca de servidor enquanto alguém joga. `devices` e `steps` mostram o atraso.

## Verifique o IPv6

O contêiner trabalha só com IPv4. Se o seu roteador distribuir IPv6, os aparelhos mantêm o endereço IPv6 e o DNS IPv6 do roteador, então parte do tráfego sai direto pelo roteador fora da VPN, mesmo quando nenhum servidor VPN funciona.

- **Como perceber:** os detalhes de rede do aparelho mostram um endereço IPv6 ou DNS IPv6 (endereços longos com dois pontos `:`), um site de verificação de IP mostra seu endereço ou país real em vez do país da VPN, ou os sites continuam abrindo quando nenhum servidor VPN responde.
- **Como corrigir:** primeiro desligue o IPv6 nas configurações do roteador (a maioria das TVs, consoles e celulares não tem botão próprio de IPv6). No Windows, você também pode desmarcar **Protocolo IP Versão 6 (TCP/IPv6)** nas propriedades do adaptador de rede.

## Sem Linux: no Mac ou Windows

Se você não tem um computador Linux ligado o tempo todo, pode rodar um gateway web IPv4 em primeiro plano em um Mac ou Windows comum para aparelhos escolhidos:

```sh
python -m proxy_workbench.vpn.home.desktop gateway --host 192.168.1.10 --device 192.168.1.60 --port 19101 --ipv4-only
```

- `--host` é o endereço deste computador em uma rede doméstica privada (não um Wi-Fi público nem um adaptador virtual).
- `--device` é o endereço de cada aparelho autorizado a usar o gateway (repita `--device` para adicionar mais, até 16).
- `--port` é uma porta fixa de servidor pessoal aberta no Proxy Workbench (seu próprio servidor TLS, Reality ou WireGuard, nunca um servidor de desconhecidos).
- `--ipv4-only` confirma que o IPv6 está desligado no aparelho.

O que continua seguro:

- O programa não muda rotas, regras de firewall, proxy do sistema nem ARP neste computador, e não ativa encaminhamento de pacotes. O Compartilhamento de Internet deve ficar desligado.
- Quando você para com `Ctrl+C`, ou se o programa travar, a rede deste computador fica exatamente como estava antes.
- Se a porta do servidor VPN parar, mudar ou ficar indisponível, o gateway para e não envia o tráfego web do aparelho diretamente.

O que você precisa e limites sinceros:

- As portas 53, 80 e 443 precisam estar livres em `--host` (no macOS, usar portas abaixo de 1024 exige permissão de administrador, por exemplo `sudo`).
- Este modo trata só HTTP e HTTPS IPv4 com nome de site visível (SNI). UDP, jogos online e SNI oculto (ECH) não são compatíveis.
- Em cada aparelho, escolha IPv4 **Manual** (ou **Estático**). Mantenha o próprio endereço IP e máscara de sub-rede do aparelho. Coloque só **Gateway** e **DNS** como o endereço do computador (`--host`). Para voltar um aparelho à internet normal, mude o IP e o DNS de volta para **Automático**.

## Tráfego noturno dos aparelhos de casa

Você pode ver qual aparelho da casa baixa quanto entre meia-noite e 06:00 e de onde, contado só na memória deste computador. Fica desligado por padrão, é mantido por no máximo 24 horas (ou até o dia seguinte), limitado a 512 linhas, nunca gravado em arquivo e nunca enviado para fora. Funciona só no modo de gateway para a casa inteira, não no modo só DNS para TV.

- No Mac ou Windows, adicione `--night` ao comando `gateway` acima. Os totais aparecem quando você pressiona `Ctrl+C`.
- No gateway Docker no Linux, inicie o comando do contêiner com `python -m proxy_workbench.vpn.home.night --gateway` e leia os totais atuais com `python -m proxy_workbench.vpn.home.night show`.

## Quando um servidor para e como desfazer

O contêiner precisa ficar ligado o tempo todo enquanto os aparelhos o usam. No modo fechado padrão, o bloqueio vale desde o primeiro momento em que o contêiner inicia (fora um ou dois segundos da inicialização): enquanto nenhum servidor VPN responder, o tráfego **IPv4** desses aparelhos para em vez de sair direto. Com o IPv6 desligado no roteador ou no aparelho, nada sai direto.

Para voltar o aparelho à internet normal, mude o IP e o DNS de volta para **Automático** (na LG: ligue **Definir automaticamente** de novo).

Só a TV deve continuar funcionando, ou todos? Veja [A TV continua funcionando se a VPN cair](#a-tv-continua-funcionando-se-a-vpn-cair). `PW_VPN_WHEN_DOWN='direct'` deixa todos os aparelhos saírem direto.

Todos os ajustes e como funciona por dentro: [Implantação com Docker](../automation/docker.md#home-gateway).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
