---
layout: guide
lang: pt
title: "Desinstale o aplicativo"
description: "Um botão devolve ao computador os ajustes dele. Depois, você apaga o programa."
entrance: both
order: 5
---

# Desinstale o aplicativo

[English](remove-the-app.md)

Não precisa mais do Proxy Workbench? Primeiro, deixe o aplicativo devolver ao computador os ajustes dele. Depois, apague o aplicativo.

**O botão de que você precisa: Remover tudo deste computador**

## No computador

1. Abra o aplicativo e escolha **Internet** à esquerda. Pressione **Todos os métodos e ajustes** e depois **Remover tudo deste computador**.
2. Pressione **Restaurar tudo**. O aplicativo desconecta, restaura os ajustes de internet, fecha o acesso de outras pessoas e deixa de iniciar com o computador. Ele verifica cada item.
3. Espere aparecer **As configurações do computador foram restauradas.** Uma linha sem marca indica o que falta fazer.
4. Também quer apagar seus servidores, senhas e resultados? Marque **Entendo que não será possível recuperar nada** e pressione **Apagar tudo e fechar o app**. Não será possível recuperá-los.
5. Você ativou o Telegram aqui? No Telegram, escolha **Configurações → Avançado → Tipo de conexão** e **Desativar proxy**.
6. Feche o aplicativo e apague o programa.
   - **Windows:** abra **Configurações → Aplicativos → Aplicativos instalados**, encontre **Proxy Workbench** e pressione **Desinstalar**. Usa a versão portátil? Apague a pasta dela.
   - **Mac:** em **Aplicativos**, arraste **Proxy Workbench** para o Lixo. Não está lá? Você o instalou por comando: no Finder, pressione `Shift + Command + G` e digite `~/Applications`.
   - **Linux:** apague o arquivo AppImage.

O aplicativo configurou um servidor para você? Antes da etapa 1, pressione **Remover do servidor**, como [explicado aqui](own-server.pt.md#se-não-funcionou). Depois, encerre o aluguel do servidor no site da empresa para não continuar pagando.

## No celular

- **Android:** abra o Workbench VPN e toque em **Desconectar**. Depois, apague-o como qualquer outro aplicativo.
- **iPhone:** apague o aplicativo pela App Store. Usou o método sem aplicativos? Abra **Ajustes → Wi-Fi**, toque no “i” ao lado da sua rede, depois em **Configurar Proxy** e **Desativado**.

## Se não funcionar

- **A internet parou.** Instale o aplicativo de novo, abra-o e deixe-o [restaurar os ajustes](it-does-not-work.pt.md#a-internet-sumiu-por-completo). Depois, apague-o mais uma vez.
- **Você já apagou o programa.** Instale-o de novo, siga as etapas 1 a 3 e apague-o mais uma vez.
- **O Telegram não conecta.** O proxy dele continua ativado: siga a etapa 5.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
