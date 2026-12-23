---
layout: guide
lang: pt
title: "Android TV, Google TV, aparelhos de TV, Samsung e LG"
description: "Como instalar o app no Android TV, Google TV e Fire TV e o que fazer em TVs sem Android."
entrance: open
order: 18.4
---

# Android TV, Google TV, aparelhos de TV, Samsung e LG

[English](android-tv.md)

No Android TV, Google TV, aparelhos de TV e Fire TV (onde é possível instalar arquivos APK), o app é instalado diretamente na TV. Em TVs sem Android, use a configuração de proxy, se disponível, um cabo HDMI ou um roteador.

**O botão que você precisa: Conectar**

## No Android TV, Google TV, aparelho de TV ou Fire TV

Você precisa do Android 10 ou mais novo. Baixe `android-arm64.apk`. Se a TV não aceitar, baixe `android-armv7.apk`. Veja [qual arquivo baixar](phone-android.pt.md).

### Como passar o APK para a TV

- **Pelo navegador ou pelo Downloader na TV.** Abra um navegador ou o app Downloader na TV, acesse a [página de download](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e baixe o APK para Android.
- **Por um pendrive.** Baixe o APK em um computador, copie-o para um pendrive, conecte-o à TV e abra o arquivo em um gerenciador de arquivos.
- **De um celular Android, por Compartilhar por Wi-Fi.** No celular, abra o **Workbench VPN** e toque em **Mais → Compartilhar o app → Compartilhar por Wi-Fi**. No navegador da TV ou no Downloader, usando a mesma rede Wi-Fi, acesse o endereço que aparece no celular, digite o código e baixe o APK mesmo sem internet.

### Permitir a instalação e conectar com o controle remoto

Os nomes dos itens podem variar um pouco conforme a versão do sistema.

- No Android TV e no Google TV, abra Configurações → Apps → Segurança e restrições (ou Acesso especial a apps → Instalar apps desconhecidos) e permita a instalação pelo navegador, Downloader ou gerenciador de arquivos. Se o item estiver oculto, abra Configurações → Sistema → Sobre, pressione OK 7 vezes em Número da versão do sistema operacional Android TV e confira de novo.
- No Fire TV, abra Configurações → Meu Fire TV (ou Dispositivo e software) → Sobre, pressione Selecionar 7 vezes no nome do dispositivo para liberar Opções de desenvolvedor e ative Instalar apps desconhecidos (ou Apps de fontes desconhecidas) para o Downloader ou navegador.

1. Instale o APK e abra o **Workbench VPN** na lista de apps da TV.
2. Um contorno claro mostra o item selecionado. O botão grande **Conectar** vem selecionado: pressione **OK**.
3. Use as setas para escolher **Entendi, conectar** ou **Só sem servidores de outros** e confirme a solicitação de permissão de VPN do Android. Voltar retorna à tela anterior; pressionar para baixo depois da última linha leva às abas inferiores.
4. Depois da instalação, desative a permissão para instalar apps desconhecidos no navegador ou Downloader.
5. Para iniciar a VPN automaticamente depois que a TV reiniciar, abra **Mais → Ativar automaticamente** e ative VPN sempre ativa nas configurações do Android.

Quando o app funciona diretamente na TV, a loja, os vídeos, os downloads e os apps passam pela VPN. Os apps desativados em **Mais → Aplicativos que usam a VPN** acessam a internet diretamente. Jogos online por UDP funcionam se o servidor escolhido permitir UDP.

## TVs sem Android: Samsung, LG e outras

A maioria das TVs domésticas Samsung (Tizen) e LG (webOS) não tem configuração de proxy no menu de rede: só há opções para IP e DNS. Um proxy manual só aparece em alguns modelos antigos ou comerciais.

- **Se a TV tiver configuração de proxy.** Compartilhe a VPN de um celular Android (**Mais → Compartilhar a VPN com uma TV**) ou de um computador (**Celular e outros dispositivos → TV e console**). Digite o endereço e a porta no menu de proxy da TV, deixe o nome de usuário e a senha em branco e toque em **Sim, permitir**. Pelo proxy, a loja, os vídeos e os downloads passam pela VPN. Jogos online por UDP e apps que ignoram o proxy da TV ficam fora dela. Quando parar de compartilhar, desative o proxy na TV para ela voltar a acessar a internet.
- **Cabo HDMI.** Conecte à TV um computador com o Proxy Workbench e abra o vídeo no computador. O botão de transmissão dentro do player não ajuda, porque a TV carrega o vídeo sem passar pela VPN. Espelhe a tela inteira (alguns serviços pagos proíbem o espelhamento).
- **Roteador.** Um roteador com WireGuard ou OpenClash e [seu próprio servidor](i-have-a-key.pt.md) funciona com o computador desligado. Veja [TV, videogame ou roteador](tv-console-router.pt.md).

## Se não funcionou

- **O APK não instala.** Tente `android-armv7.apk` e confira se o dispositivo usa Android 10 ou mais novo.
- **O aparelho de TV não mostra a solicitação de permissão da VPN do Android.** Alguns aparelhos removem essa janela, e o app avisa. Use um cabo HDMI ou um roteador.
- **A Samsung ou LG não tem menu de proxy.** Isso é normal nos modelos domésticos Tizen e webOS. Use um cabo HDMI ou um roteador.
- **A TV ficou sem internet depois que o compartilhamento parou.** Desative o proxy manual nas configurações de rede da TV.

Algo não funcionou? Pergunte a uma IA ou [escreva para o projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
