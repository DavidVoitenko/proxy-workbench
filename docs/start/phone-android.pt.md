---
layout: guide
lang: pt
title: "Abra sites bloqueados em um celular Android"
description: "Instale um aplicativo e toque em um botão. Você não precisa de computador nem de cadastro."
entrance: open
order: 2
---

# Abra sites bloqueados em um celular Android

[English](phone-android.md)

O celular tem um aplicativo gratuito próprio, o Workbench VPN. Você não precisa de computador nem de cadastro. Ele foi feito para celulares com Android 10 ou mais recente.

> **O aplicativo é novo.** O aplicativo para Android foi testado em um emulador com Android 10 e 14 e se conectou em um celular de verdade. Ainda não foi testado em uma rede com bloqueios reais. Talvez não funcione no seu celular. Você pode removê-lo quando quiser.

**O botão que você precisa: Conectar**

## O que fazer

1. No celular, abra a [página de download](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e toque no arquivo para Android. O nome termina em `.apk`. Baixe-o somente nessa página, nunca por um chat.
2. Abra o arquivo baixado. O Android pergunta se o navegador pode instalar aplicativos. Permita e toque em **Instalar**.
3. Abra o **Workbench VPN** e toque em **Começar** e depois em **Conectar**.
4. O aplicativo pergunta sobre servidores gratuitos. Toque em **Entendi, conectar** ou em **Sem servidores de terceiros**.
5. O Android avisa que o aplicativo pode monitorar seu tráfego. Ele mostra esse aviso para todas as VPNs. Aceite.
6. Quando aparecer **Conectado**, abra o site que não abria antes.
7. Retire a permissão que você deu na etapa 2: nas configurações do celular, pesquise “aplicativos desconhecidos”, escolha seu navegador e desative a permissão.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN no celular: conectado, com o país e a velocidade" width="260">

**É bom saber.** Os servidores gratuitos pertencem a desconhecidos, e o dono pode ver quais sites você acessa. Tudo bem para sites e vídeos, mas é melhor não usá-los para senhas nem para acessar o banco.

## O que mais o aplicativo faz

<p><img src="../assets/screenshots/open/android-countries.webp" alt="A página Países: Mais rápido e a lista; as barras mostram a rapidez de resposta de cada país" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="A página Meu proxy, com o botão Verificar e conectar" width="260"></p>

- **Outro país.** Toque em **Países** na parte de baixo e escolha um. No início, a opção é **Mais rápido**.
- **Deixar o banco fora da VPN.** Toque em **Mais** e depois em **Aplicativos que usam a VPN**. Desative o banco na lista.
- **Seu proxy.** Toque em **Mais** e depois em **Meu proxy**. Cole a linha do vendedor e toque em **Verificar e conectar**. [Saiba mais](own-proxy.pt.md).
- **ChatGPT e outros serviços de IA.** Toque em **Mais** e depois em **Serviços de IA**. Escolha os que você precisa; o aplicativo procura um servidor que permita acessar todos eles. [Saiba mais](ai-services.pt.md).
- **Conectar automaticamente.** Toque em **Mais** e depois em **Ativar automaticamente**. A página mostra duas etapas nas configurações do Android.
- **Passar o aplicativo para alguém por perto.** Toque em **Mais** e depois em **Compartilhar o app**. O código precisa de internet no outro celular. Sem internet, use **Compartilhar por Wi-Fi** ou **Enviar como arquivo**.
- **Sempre ocultar seu endereço.** Toque em **Mais** e depois em **Sites que usam a VPN**. Ative **Sempre ocultar meu endereço**. Assim, os sites só abrem por um servidor. Se o Android fechar o aplicativo sozinho, eles voltam a ver seu endereço. Ative **Bloquear conexões sem VPN** nas configurações de VPN do Android para evitar isso.
- **Receber novas versões.** O aplicativo se atualiza sozinho. Às vezes, o Android pede sua confirmação. Tudo fica em **Mais → Atualização**.

O aplicativo conecta você, mas não fornece uma lista de proxies. Para encontrar e copiar proxies, [use um computador](find-free-proxies.pt.md).

## Se não funcionar

- **O celular avisa sobre o arquivo.** “Desenvolvedor desconhecido” é um aviso comum para aplicativos de fora da loja. Se o celular disser que há um vírus ou que o aplicativo é perigoso, pare e não desative a proteção.
- **O arquivo não instala.** Nas configurações, abra **Sobre o telefone** e confira se você tem Android 10 ou mais recente.
- **“Ainda não foi possível conectar”.** Toque em **Tentar de novo**. Se aparecer **Escolher outra rede**, tente essa opção.
- **Um site não abre.** Toque em **Mais**, depois em **Ajuda** e **Um site não abre?**. Digite o endereço.
- **Outra VPN está ativa.** O Android permite usar uma por vez. Desative a outra.
- **Só alguns sites abrem, como os bancos.** Leia [só sites permitidos abrem](allowed-sites-only.pt.md).
- **O aplicativo está estranho.** [Conte para nós](it-does-not-work.pt.md#falar-com-outras-pessoas). Isso ajuda a corrigir o aplicativo para outras pessoas.

## Para quem entende do assunto

- **Seu próprio servidor.** O campo em **Mais → Meu proxy** também aceita links como `vless://…`. [Seu próprio servidor](i-have-a-key.pt.md).
- **Seus servidores do computador.** No computador, pressione **Conectar um celular**, escolha **Android** e aponte a câmera para o código: ele instala o aplicativo. Pressione **O aplicativo está instalado**. No próprio aplicativo, leia o próximo código com seus servidores: **Mais → Meu proxy → Escanear um código QR**.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
