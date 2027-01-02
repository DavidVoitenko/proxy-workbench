---
layout: guide
lang: pt
title: "Servidor IKEv2 próprio para dispositivos Apple"
description: "Configure o strongSwan IKEv2 no seu servidor Linux e instale um perfil VPN .mobileconfig pronto, sem apps extras."
entrance: open
order: 14.95
---

# Servidor IKEv2 próprio para iPhone, iPad, Mac e Apple TV

[English](iphone-own-server.md)

Você quer uma VPN no iPhone, iPad, Mac ou Apple TV usando apenas a seção nativa **Ajustes → VPN** da Apple, sem instalar nenhum aplicativo da App Store. Um único comando instala o strongSwan IKEv2 a partir dos pacotes do sistema no seu servidor Debian ou Ubuntu e cria um perfil `.mobileconfig`.

- **O que você precisa:** um servidor Linux barato (Debian ou Ubuntu com systemd), acesso por chave SSH e as portas UDP 500 e 4500 abertas no painel da hospedagem. Se quiser um certificado Let's Encrypt, aponte também um domínio para o servidor e abra a porta TCP 80.
- **Duas opções de certificado:** `--cert ca` cria a sua própria autoridade certificadora no seu computador (a chave privada nunca sai dele) e funciona tanto com endereço IP quanto com domínio. `--cert letsencrypt --domain vpn.example.org` obtém um certificado público Let's Encrypt e configura a renovação automática.
- **Limite importante:** o IKEv2 não disfarça o tráfego. Em redes que bloqueiam protocolos de VPN (UDP 500/4500), ele pode ficar em “Conectando” ou cair. Nesse caso, use um servidor com tráfego disfarçado: veja [Seu iPhone: uma maneira que serve](iphone.pt.md) e [VPN nativa do iPhone](iphone-built-in-vpn.pt.md).

## 1. Conferir o plano e instalar no servidor

Primeiro, consulte a chave do servidor e compare a impressão digital com a do painel da hospedagem:

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

Veja tudo o que será mudado, sem alterar o servidor:

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

Instale o strongSwan e salve o seu primeiro perfil `.mobileconfig` (o comando pede confirmação antes de mudar qualquer coisa):

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

Para usar Let's Encrypt, acrescente `--cert letsencrypt --domain vpn.example.org`.

Cada perfil envia todo o tráfego pela sua VPN (`IncludeAllNetworks`, mantendo acessíveis os aparelhos da rede local de casa) e liga sozinho sob demanda. Adicione `--except-wifi "Home"` para não usar a VPN no Wi-Fi de casa, ou `--no-always` para conectar apenas manualmente.

## 2. Instalar o perfil nos aparelhos Apple

Para enviar o perfil pelo Wi-Fi local com um código QR, execute:

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone e iPad:** abra o link no **Safari** (outros navegadores apenas salvam o arquivo), toque em **Permitir** e, em até 8 minutos, abra **Ajustes → Perfil Baixado → Instalar**. Ative a VPN em **Ajustes → VPN**.
- **Mac:** abra o arquivo `.mobileconfig`, vá em **Ajustes do Sistema → Geral → Gerenciamento de Dispositivo** e instale o perfil. Ative a VPN em **Ajustes do Sistema → Rede → VPN**.
- **Apple TV:** o tvOS não tem navegador para baixar perfis diretamente. Instale o arquivo `.mobileconfig` com o Apple Configurator ou por um endereço de perfil MDM e depois ative a VPN em **Ajustes → Geral → Rede → VPN**.

## 3. Adicionar ou revogar um dispositivo

Cada dispositivo recebe seu próprio usuário e senha, então perder um celular não afeta os outros:

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

Revogar atualiza o servidor e desconecta na hora apenas a sessão ativa daquele dispositivo.

## 4. Verificar ou remover por completo

Confira se o strongSwan está rodando e ouvindo nas portas UDP 500 e 4500:

```sh
proxy-workbench unblock ikev2 status
```

Remova a configuração, as regras de firewall e NAT, restaure o encaminhamento e desinstale apenas os pacotes adicionados por este comando:

```sh
proxy-workbench unblock ikev2 remove
```

Em cada aparelho Apple, abra **Ajustes → Geral → VPN e Gerenciamento de Dispositivo** e toque em **Remover Perfil**.

## Se não funcionou

- **A VPN fica em “Conectando”.** Confira se as portas UDP 500 e 4500 estão abertas no painel da hospedagem. Se a rede filtrar IKEv2, mude para um protocolo disfarçado em [Seu iPhone: uma maneira que serve](iphone.pt.md).
- **O Let's Encrypt falhou.** Confira se o domínio aponta para o IP do servidor e se a porta TCP 80 está livre e aberta. Caso contrário, use `--cert ca`.
- **O perfil baixado sumiu.** Instale-o pelo **Safari** e, em até 8 minutos, abra **Ajustes → Perfil Baixado**.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
