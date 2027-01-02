---
layout: guide
lang: pt
title: "TV, console ou roteador"
description: "Use a VPN na TV, no PlayStation, no Switch, no Xbox, na Apple TV ou em toda a casa."
entrance: open
order: 16
---

# TV, console ou roteador

[English](tv-console-router.md)

Nem sempre dá para instalar uma VPN em um console ou uma TV. Um proxy é um endereço do celular ou do computador que passa o tráfego da internet pela VPN. Seu computador, celular Android ou roteador pode ajudar. Encontre seu aparelho.

| Aparelho | O que ajuda | O computador precisa ficar ligado? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.pt.md), [Nintendo Switch e Switch 2](nintendo-switch.pt.md), TV com configuração de proxy | Um endereço e uma porta do celular Android ou do computador | Sim (ou um celular) |
| [Um celular Android anterior ao 8](#old-phone) | Um endereço e uma porta do computador | Sim |
| [Android TV, Google TV, TV boxes, Fire TV](android-tv.pt.md) | Nosso app direto na TV | Não |
| [Xbox (Series X, Series S, One)](xbox.pt.md) | Wi-Fi temporário em um botão no Windows 11 24H2+, um ponto de acesso do Windows ou cabo Ethernet, um roteador ou um [gateway Linux cabeado](home-gateway.pt.md) | Sim, ou um roteador / Linux |
| [Apple TV (tvOS)](apple-tv.pt.md) | Um app grátis da App Store (tvOS 17+), um [gateway Linux cabeado](home-gateway.pt.md), um roteador, espelhamento por AirPlay ou HDMI | Não (app/roteador) / Linux |
| [TVs sem Android (Samsung, LG)](tv-samsung-lg.pt.md) | Um cabo HDMI, espelhamento da tela inteira, um roteador ou um [gateway Linux cabeado](home-gateway.pt.md) (proxy apenas em modelos raros) | Sim, ou um roteador / Linux |
| Tudo em casa | Um roteador e seu próprio servidor, ou um [gateway Linux cabeado](home-gateway.pt.md) | Não (roteador) / Linux |

Guias rápidos por aparelho: [PlayStation](playstation.pt.md) · [Nintendo Switch](nintendo-switch.pt.md) · [Xbox](xbox.pt.md) · [Apple TV](apple-tv.pt.md) · [Android TV, Fire TV, Apple TV, Samsung e LG](android-tv.pt.md) · [VPN para toda a casa](home-gateway.pt.md) · [Qual opção serve na minha TV](tv-brands.pt.md) · [Fire TV Stick](fire-tv.pt.md) · [Samsung e LG](tv-samsung-lg.pt.md).

## PlayStation, Nintendo Switch ou TV com configuração de proxy (pelo computador)

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o app? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador**, depois **TV e console** e **Console ou TV com configuração de proxy**.
3. Pressione **Mostrar endereço e porta**. Os campos **Endereço** e **Porta** aparecem nessa página (geralmente a porta `8888`, `8080` ou `3128`). Em uma rede Wi-Fi pública sem senha, o app pergunta antes, pois outras pessoas usam essa rede.
4. No console ou na TV, abra as configurações de rede, escolha sua rede doméstica, ative o servidor proxy e digite esse endereço e essa porta. Deixe o nome de usuário e a senha em branco.
5. Inicie o teste de internet no console. Ele pode falhar na primeira vez. O computador pergunta se o aparelho é seu: pressione **Sim, permitir**.
6. Faça o teste mais uma vez no console.

O computador mostra **Está funcionando pelo computador.** ao lado do aparelho. Até 8 aparelhos podem usar o proxy ao mesmo tempo, e o acesso continua salvo na mesma rede doméstica depois que o computador reinicia. Use **Remover** ao lado de um aparelho ou **Desativar para todos** para interromper o acesso. Os aparelhos só acessam a internet, nunca o próprio computador nem o restante da rede doméstica.

A loja, os vídeos e os downloads passam pelo computador. A maioria dos jogos online passa fora do proxy: para isso, você precisa de um roteador. Quando o computador estiver desligado, desative também o proxy no console, ou ele ficará sem internet.

<a id="old-phone"></a>

## Um celular Android anterior ao 8

1. Siga as etapas 1 a 3 acima no computador para obter o **Endereço** e a **Porta**.
2. No celular, abra **Configurações → Wi-Fi** (ou **Rede e internet → Wi-Fi**). Toque e segure sua rede Wi-Fi de casa, ou toque no ícone de configurações dela, e escolha **Modificar rede**.
3. Abra **Opções avançadas**, mude **Proxy** para **Manual**, digite o **Endereço** e a **Porta** do computador e toque em **Salvar**.
4. Abra uma página no navegador do celular. Pode falhar na primeira vez. No computador, pressione **Sim, permitir** e recarregue a página no celular.

Alguns apps ignoram o proxy do Wi-Fi e passam fora do computador. Quando o computador estiver desligado ou você sair de casa, volte **Proxy** para **Nenhum** nas mesmas configurações de Wi-Fi, senão o celular ficará sem internet nessa rede.

## Pelo celular Android

Em uma Android TV, Google TV ou TV box, instale o Workbench VPN direto na TV. Para um PlayStation, Switch, outra TV com menu de proxy ou um tablet na mesma rede Wi-Fi ou no ponto de acesso do celular, o celular pode compartilhar a VPN ([por que um ponto de acesso comum pula a VPN](android-hotspot-vpn.pt.md)):

1. Conecte o Workbench VPN no celular por um servidor. O modo direto sem servidor não permite compartilhar.
2. Na tela principal, toque em **Compartilhar VPN com uma TV** (ou abra **Mais → Compartilhar VPN**) e toque em **Ativar**. Os campos **Endereço** e **Porta** aparecem na página (geralmente a porta `8899`).
3. Na TV, no console ou no tablet, abra as configurações de rede, conecte-se à mesma rede Wi-Fi ou ao ponto de acesso, escolha um proxy manual e informe esse endereço e essa porta. Deixe o nome de usuário e a senha em branco.
4. Quando o aparelho se conectar, o celular perguntará se ele é seu. Toque em **Sim, permitir**. O aparelho aparecerá em **Aparelhos autorizados** e ficará autorizado somente durante esta sessão.

Com o proxy configurado na TV ou no console, a loja, os vídeos e os downloads passam pelo celular (somente TCP). Os jogos online e os apps que ignoram o proxy do aparelho passam direto. O compartilhamento para automaticamente quando a VPN ou o Wi-Fi cai. Você pode tocar em **Desconectar** ao lado de qualquer aparelho autorizado ou em **Desativar** para interromper o compartilhamento a qualquer momento. Depois, desative o proxy na TV ou no console para que volte a ter internet.

## Compartilhar a VPN com qualquer aparelho por código QR

1. No celular Android conectado à VPN por um servidor, abra **Compartilhar VPN** e ative o compartilhamento. O celular mostra um código QR, o endereço local e a porta.
2. No outro aparelho, conecte-se à mesma rede Wi-Fi ou ao ponto de acesso do celular.
3. Em um celular ou tablet, aponte a câmera para o código QR. Uma página se abre com as etapas para esse aparelho e botões para copiar o endereço e a porta. Um computador, uma TV ou um console não tem câmera: digite o endereço e a porta que aparecem na tela do celular.
   - **iPhone e iPad:** siga as etapas em **Ajustes → Wi-Fi → i → Configurar Proxy → Automático** usando o endereço `/proxy.pac` mostrado na página, ou configure um proxy manual.
   - **Outro celular Android:** se precisar, baixe o Workbench VPN direto do primeiro celular e toque em **Conectar por este celular** para adicionar este celular como servidor e se conectar. Chamadas e jogos online também funcionam pelo primeiro celular quando o servidor atual oferece suporte a UDP. Também aparecem as etapas para configurar o proxy manualmente no Wi-Fi.
   - **Windows, macOS e Linux:** use o endereço do script de configuração automática (`/proxy.pac`) nas configurações de proxy do sistema ou configure um proxy manual.
   - **ChromeOS, navegadores de TV e console:** digite o endereço e a porta manualmente e deixe o nome de usuário e a senha em branco.
4. Quando o outro aparelho realmente usar o proxy, o primeiro celular perguntará se ele é seu. Abrir a página de configuração ou `/proxy.pac` não dispara essa pergunta. Toque em **Sim, permitir** uma vez para esta sessão.

O arquivo `/proxy.pac` envia os sites públicos pelo celular sem recorrer a uma conexão direta e mantém diretos apenas os endereços da rede doméstica. Pelo proxy, o navegador, os vídeos e os downloads passam pelo celular, enquanto a maioria dos jogos online e alguns apps ignoram o proxy e passam direto. Outro celular Android com o Workbench VPN envia todos os apps pelo primeiro celular, inclusive chamadas e jogos por UDP quando o servidor oferece suporte a UDP. Quando o compartilhamento terminar, desative o proxy no outro aparelho para que volte a ter internet.

## Apple TV, Samsung, LG ou Xbox

- **Xbox (Series X|S, One):** não há configuração de proxy. Use o botão **Compartilhar a VPN pelo Wi-Fi** no Proxy Workbench no Windows 11 24H2+ (em **TV e console**, execute como administrador e configure o DNS manual `1.1.1.1` / `1.0.0.1` no console), um ponto de acesso móvel do Windows com **Todo o computador**, um cabo Ethernet com o compartilhamento de conexão com a internet do Windows ou um roteador. Veja [Xbox](xbox.pt.md).
- **Apple TV (tvOS):** os modelos comuns não têm um menu de proxy manual nas configurações de Wi-Fi (só perfis de configuração por MDM). Veja [Apple TV pela VPN](apple-tv.pt.md) para apps grátis da App Store (tvOS 17+), gateway doméstico em Linux, espelhamento por AirPlay, HDMI ou roteador.
- **Samsung (Tizen) e LG (webOS):** em geral, os modelos comuns não têm menu de proxy (só IP e DNS). Conecte um computador com um cabo HDMI e espelhe a tela inteira.
- O botão de transmissão ou AirPlay dentro de um player de vídeo não resolve: a TV carrega o vídeo diretamente, fora da VPN. Espelhe a tela inteira (alguns serviços pagos proíbem o espelhamento).

## Para quem entende do assunto: um roteador

O roteador precisa de [um servidor seu](i-have-a-key.pt.md). Servidores gratuitos param com frequência e, nesse caso, a casa inteira ficaria sem internet. Em **Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador → Roteador**, o app cria um arquivo para um roteador com WireGuard ou OpenClash e explica o que fazer com ele.

## Se não funcionou

- **O celular ou o computador não pergunta.** O console precisa estar na mesma rede doméstica. Uma rede de convidados mantém os aparelhos separados. Se o firewall do computador perguntar sobre conexões de entrada, permita-as.
- **Funcionou, mas parou.** O roteador pode ter dado outro endereço ao computador ou ao celular, ou o compartilhamento pelo celular pode ter parado. A página mostra o endereço atual: digite-o de novo no console.
- **Sem internet depois de parar.** Desative o proxy nas configurações de rede do console ou da TV.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
