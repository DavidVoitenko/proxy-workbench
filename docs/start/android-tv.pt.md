---
layout: guide
lang: pt
title: "Android TV, Google TV, TV Box, Apple TV, Samsung e LG"
description: "Como instalar o app no Android TV, Google TV e Fire TV e o que funciona na Apple TV, Samsung e LG."
entrance: open
order: 20
---

# Android TV, Google TV, TV Box, Apple TV, Samsung e LG

[English](android-tv.md)

No Android TV, Google TV, TV Box e Fire TV (onde é possível instalar arquivos APK), o app é instalado diretamente na TV. Em TVs sem Android e na Apple TV, use um roteador, espelhamento da tela inteira, um cabo HDMI ou uma configuração de proxy, se disponível.

Não tem certeza de qual sistema a sua TV usa? [Qual opção serve para a minha TV](tv-brands.pt.md). Para Fire TV Stick, veja [Fire TV](fire-tv.pt.md) (é preciso ter Fire OS 8 ou mais recente). Para Tizen e webOS, veja [Samsung e LG](tv-samsung-lg.pt.md).

**O botão que você precisa: Conectar**

## No Android TV, Google TV, TV Box ou Fire TV

Você precisa do Android 10 ou mais novo. Baixe `android-arm64.apk`. Se a TV não aceitar, baixe `android-armv7.apk`. Veja [qual arquivo baixar](../phone/personal-vpn-android.md#which-file-to-take).

### Como passar o APK para a TV

- **Pelo navegador ou pelo Downloader na TV.** Abra um navegador ou o app Downloader na TV, acesse a [página de download](https://proxyworkbench.com/download.pt.html) e baixe o APK para Android.
- **Por um pendrive.** Baixe o APK em um computador, copie-o para um pendrive, conecte-o à TV e abra o arquivo em um gerenciador de arquivos.
- **De um celular Android, por Compartilhar por Wi-Fi.** No celular, abra o **Workbench VPN** e toque em **Mais → Compartilhar o app → O GitHub não abre? → Compartilhar por Wi-Fi**. No navegador da TV ou no Downloader, usando a mesma rede Wi-Fi, acesse o endereço que aparece no celular, digite o código e baixe o APK mesmo sem internet.

### Permitir a instalação e conectar com o controle remoto

Os nomes dos itens podem variar um pouco conforme a versão do sistema.

- No Android TV e no Google TV, abra Configurações → Sistema → Sobre (no Android TV mais antigo: Configurações → Preferências do dispositivo → Sobre), destaque Número da versão do sistema operacional Android TV (ou Número da versão) e pressione OK 7 vezes para liberar as Opções do desenvolvedor. Depois, abra Configurações → Apps → Segurança e restrições (ou Acesso especial a apps → Instalar apps desconhecidos) e permita a instalação pelo navegador, Downloader ou gerenciador de arquivos.
- No Fire TV, abra Configurações → Meu Fire TV (ou Dispositivo e software) → Sobre, pressione Selecionar 7 vezes no nome do dispositivo para liberar Opções do desenvolvedor, pressione Voltar, abra Opções do desenvolvedor e ative Instalar apps desconhecidos (ou Apps de fontes desconhecidas) para o Downloader ou navegador.

1. Instale o APK e abra o **Workbench VPN** na lista de apps da TV.
2. Um contorno claro mostra o item selecionado. O botão grande **Conectar** vem selecionado: pressione **OK**.
3. Use as setas para escolher **Entendi, conectar** ou **Sem servidores de outras pessoas** e confirme a solicitação de permissão de VPN do Android. Voltar retorna à tela anterior; pressionar para baixo depois da última linha leva às abas inferiores.
4. Depois da instalação, desative a permissão para instalar apps desconhecidos no navegador ou Downloader.
5. Para iniciar a VPN automaticamente depois que a TV reiniciar, abra **Mais → Ativar automaticamente** e ative VPN sempre ativa nas configurações do Android.

Quando o app funciona diretamente na TV, a loja, os vídeos, os downloads e os apps passam pela VPN. Os apps desativados em **Mais → Aplicativos que usam a VPN** acessam a internet diretamente. Jogos online por UDP funcionam se o servidor escolhido permitir UDP.

Se não quiser instalar o app, Android TV e Google TV também têm proxy manual em Configurações → Rede e Internet → sua rede Wi-Fi → Configurações de proxy → Manual. Compartilhe a conexão de um celular ou computador como descrito em [TV, videogame ou roteador](tv-console-router.pt.md), embora seja melhor instalar o app diretamente.

## TVs sem Android: Samsung, LG e outras

A maioria das TVs domésticas Samsung (Tizen) e LG (webOS) não tem configuração de proxy no menu de rede: só há opções para IP e DNS. Um proxy manual só aparece em alguns modelos antigos ou comerciais.

- **Apple TV (tvOS).** Os modelos de Apple TV para consumidores não têm menu de proxy manual nas configurações de Wi-Fi ou Rede (no tvOS, os proxies só são configurados com MDM ou perfis de configuração do Apple Configurator). Use um app grátis de VPN da App Store (tvOS 17 ou mais recente), o gateway doméstico, um roteador, espelhamento da tela inteira por AirPlay ou um cabo HDMI. Veja [Apple TV pela VPN](apple-tv.pt.md).
- **Se a TV tiver configuração de proxy.** Compartilhe a VPN de um celular Android (**Mais → Compartilhar VPN**) ou de um computador (**Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador → TV e console**). Digite o endereço e a porta no menu de proxy da TV, deixe o nome de usuário e a senha em branco e toque em **Sim, permitir**. Pelo proxy, a loja, os vídeos e os downloads passam pela VPN (somente TCP); jogos online por UDP e apps que ignoram o proxy da TV não passam por ela. Quando parar de compartilhar, desative o proxy na TV para ela voltar a acessar a internet.
- **Cabo HDMI ou espelhamento da tela inteira.** Conecte à TV um computador com o Proxy Workbench e abra o vídeo no computador. O botão de transmissão ou AirPlay dentro do player não ajuda, porque a TV carrega o vídeo sem passar pela VPN. Espelhe a tela inteira (alguns serviços pagos proíbem o espelhamento).
- **Gateway doméstico em Linux.** Se você tem um computador Linux sempre ligado, conectado ao roteador por cabo Ethernet e rodando Docker, pode usar a [VPN para a casa inteira](home-gateway.pt.md) e digitar só IP, Gateway e DNS em uma TV Samsung, LG ou Apple TV, sem mexer no roteador.
- **Roteador.** Um roteador com WireGuard ou OpenClash e [seu próprio servidor](i-have-a-key.pt.md) funciona com o computador desligado. Veja [TV, videogame ou roteador](tv-console-router.pt.md).

## Se não funcionou

- **O APK não instala.** Tente `android-armv7.apk` e confira se o dispositivo usa Android 10 ou mais novo.
- **O TV Box não mostra a solicitação de permissão da VPN do Android.** Alguns aparelhos removem essa janela, e o app avisa. Use um cabo HDMI ou um roteador.
- **A Samsung, LG ou Apple TV não tem menu de proxy.** Isso é normal nos modelos domésticos Tizen, webOS e tvOS. Use um roteador, espelhamento da tela inteira ou um cabo HDMI.
- **A TV ficou sem internet depois que o compartilhamento parou.** Desative o proxy manual nas configurações de rede da TV.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
