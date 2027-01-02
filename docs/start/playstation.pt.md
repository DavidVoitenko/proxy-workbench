---
layout: guide
lang: pt
title: "PlayStation: PS5 e PS4 pela VPN"
description: "Digite o endereço e a porta de um celular Android ou computador nas configurações de rede do PlayStation."
entrance: open
order: 17
---

# PlayStation: PS5 e PS4 pela VPN

[English](playstation.md)

Não é possível instalar um app de VPN no PlayStation, mas você pode configurar um proxy ([guia da Sony](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). O PlayStation não aceita redes somente IPv6.

**O que você precisa:** um PS5 ou PS4 e um celular Android ou computador na mesma rede doméstica (não no Wi-Fi para convidados).

**O botão que você precisa: Compartilhar VPN** (Android)

## Com um celular Android

1. Conecte o **Workbench VPN** no celular por um servidor (o modo direto não permite compartilhar; [guia de instalação](phone-android.pt.md)).
2. Abra **Mais → Compartilhar VPN** e toque em **Ativar**. Aparecem **Endereço** e **Porta** (geralmente `8899`).
3. Conecte o PlayStation ao mesmo Wi-Fi, ao ponto de acesso do celular ou ao roteador doméstico por cabo LAN.
4. Abra os campos de proxy:
   - PS5: Configurações → Rede → Configurações → Configurar conexão com a Internet. Destaque sua rede, pressione Options no controle, escolha Configurações avançadas e depois Servidor proxy.
   - PS4: Configurações → Rede → Configurar conexão com a Internet → Personalizado (deixe IP, DHCP, DNS e MTU em Automático até aparecer Servidor proxy).
5. Defina Servidor proxy como Usar e preencha os campos exatos: Endereço (em **Endereço** no celular ou computador) e Número da porta (em **Porta**). Não há campos de login. Selecione Concluir.
6. Inicie Testar conexão com a Internet. Toque em **Sim, permitir** no celular e faça o teste novamente no PlayStation.

**Como confirmar que funciona:** o teste de conexão do PlayStation é concluído, o endereço do console aparece em **Aparelhos autorizados** no celular e a loja ou o vídeo abre no país da VPN.

## Com um computador

1. Abra o Proxy Workbench no computador e escolha **Internet** à esquerda. Ainda não tem o app? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador**, depois **TV e console**, **Console ou TV com configuração de proxy** e **Mostrar endereço e porta**. Nessa página aparecem **Endereço** e **Porta**. A porta geralmente é `8888`, `8080` ou `3128`. Em uma rede Wi-Fi pública sem senha, o app pergunta antes porque outras pessoas também usam essa rede.
3. Digite esse endereço e essa porta no PS5 ou PS4, no mesmo menu Servidor proxy, e escolha Usar.
4. Inicie Testar conexão com a Internet no PlayStation. Pressione **Sim, permitir** no computador e repita o teste de conexão no console.

**Como confirmar que funciona:** o computador mostra **Está funcionando pelo computador.** ao lado do endereço do console, e o teste do PlayStation é concluído.

No Windows 11 24H2 ou mais recente, você também pode compartilhar a própria VPN por uma rede Wi-Fi temporária, sem configuração de proxy: execute o Proxy Workbench como administrador, conecte-se por um servidor com **Computador inteiro** e **Sempre ocultar meu endereço**, pressione **Compartilhar a VPN pelo Wi-Fi** em **TV e console**, conecte o PlayStation a essa rede e defina o DNS manualmente como `1.1.1.1` e `1.0.0.1`. Isso também transmite UDP (jogos online e bate-papo por voz) e bloqueia a internet direta se a VPN cair. Para parar, pressione **Desativar o compartilhamento de Wi-Fi e restaurar as configurações**.

## O que passa pela VPN e como voltar

- A PlayStation Store, os apps de vídeo e os downloads de jogos passam pela VPN, somente por TCP.
- Os jogos online usam principalmente UDP, que passa fora do proxy. Para jogar online, você precisa de [seu próprio servidor](i-have-a-key.pt.md) em um roteador, da rede Wi-Fi temporária no Windows 11 24H2+ (descrita acima) ou de uma [VPN para toda a casa](home-gateway.pt.md) em um computador Linux ligado por cabo com seu próprio servidor (servidores grátis servem para loja, vídeo e downloads, não para jogar online com amigos). Veja [TV, videogame ou roteador](tv-console-router.pt.md).
- No celular Android, a autorização vale só para a sessão atual. Se a VPN ou o Wi-Fi cair, o compartilhamento para automaticamente. Toque em **Desconectar** ao lado do dispositivo ou em **Desativar** para encerrar.
- No computador, o acesso continua salvo na mesma rede doméstica após reiniciar, para até 8 dispositivos ao mesmo tempo. Use **Remover** ao lado do dispositivo ou **Desativar para todos** para encerrar.
- Quando o compartilhamento parar ou o computador estiver desligado, o PlayStation ficará sem internet. Abra o mesmo menu Servidor proxy e selecione Não usar.

## Se não funcionou

- **O celular ou computador não pergunta nada.** O console precisa estar na mesma rede doméstica, não no Wi-Fi para convidados. Permita conexões de entrada se o firewall do computador perguntar.
- **Funcionou, mas parou.** O roteador pode ter dado outro endereço ao celular ou computador, ou o compartilhamento no celular pode ter parado. Confira a tela e digite no console o endereço e a porta atuais.
- **A loja abre, mas o jogo online não.** O tráfego de jogos por UDP passa fora do proxy. Para jogar online, você precisa de um roteador com seu próprio servidor.
- **Não há internet depois de desativar o compartilhamento.** No PlayStation, volte ao menu Servidor proxy e selecione Não usar.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
