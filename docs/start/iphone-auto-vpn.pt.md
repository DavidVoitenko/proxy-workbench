---
layout: guide
lang: pt
title: "Iniciar VPN automaticamente no iPhone: Wi-Fi desconhecido e apps escolhidos"
description: "Crie um botão de VPN no Atalhos e conecte-se automaticamente ao abrir um app ou entrar em um Wi-Fi desconhecido."
entrance: open
order: 14.1
---

# Iniciar VPN automaticamente no iPhone: Wi-Fi desconhecido e apps escolhidos

[English](iphone-auto-vpn.md)

No iPhone ou iPad, configure o [sing-box](iphone-auto-switch.pt.md) ou o [seu próprio perfil IKEv2](iphone-built-in-vpn.pt.md). Conecte-se uma vez, permita a configuração de VPN e confira se ela aparece em Ajustes → VPN. O perfil de proxy no Wi-Fi não cria uma conexão de VPN.

## Um botão para conectar ou alternar

1. Abra o app **Atalhos**, toque em **+**, procure por VPN e escolha Definir VPN. Essa ação do sistema está disponível a partir do iOS 16.4. Escolha Conectar e a VPN salva. Use Conectar nas automações para que uma segunda execução mantenha a VPN ligada.
2. Dê ao atalho o nome “Ativar VPN”. Toque no botão de executar e confira o status da VPN em Ajustes. Se o app não aparecer na lista, abra-o e inicie a conexão uma vez. Com o [Karing](https://apps.apple.com/app/id6472431552), você também pode usar a ação própria do app definida como ON.
3. Para usar com um toque, abra o menu do atalho e escolha Adicionar à Tela de Início. Para ter um botão manual de ligar e desligar, duplique o atalho e escolha Alternar em vez de Conectar. Um segundo toque pode desconectar você e mostrar seu endereço real. Deixe esse botão separado das automações.
4. Para trocar para outra VPN salva, duplique “Ativar VPN” e escolha a outra configuração. Para trocar de servidor dentro do sing-box, escolha um perfil no próprio app. O perfil automático consegue trocar de servidor sozinho.

## Ao abrir um app

1. Em **Atalhos → Automação**, toque em **+**, escolha **App** e selecione um ou mais apps.
2. Escolha **É Aberto** e **Executar Imediatamente**, se aparecer. Toque em **Seguinte** e escolha “Ativar VPN”. Se aparecer uma automação em branco, adicione Executar Atalho e selecione “Ativar VPN”.
3. Salve, abra um dos apps escolhidos e confira em Ajustes → VPN. Isso liga a VPN para todo o aparelho. A conexão pode levar um instante; se até o primeiro acesso precisar passar pela VPN, conecte-se antes de abrir o app.

## Ao entrar em um Wi-Fi desconhecido

1. Em **Atalhos → Automação**, toque em **+**, escolha **Wi-Fi**, depois entrar em uma rede e Qualquer Rede. Se disponível, escolha **Executar Imediatamente**.
2. Abra **Nova Automação em Branco** e adicione Obter Detalhes da Rede. Escolha Wi-Fi e Nome da Rede. Permita o acesso quando o iPhone pedir, para que o atalho consiga ler o nome.
3. Adicione Se. Se Nome da Rede for exatamente o nome do seu Wi-Fi de casa, use Parar Este Atalho. Em Caso Contrário, adicione Executar Atalho → “Ativar VPN”. Salve. Assim, uma conexão já ativa em casa não é alterada. Se você também quiser VPN em casa, execute “Ativar VPN” ao entrar em qualquer Wi-Fi, sem a condição.
4. Teste em outra rede de confiança. Um nome de rede pode ser copiado por terceiros. Se não houver a opção Qualquer Rede, selecione redes específicas ou ative a VPN ao sair da sua rede de casa. Em versões mais antigas do iOS, talvez seja necessário confirmar cada execução.

[Guia da Apple sobre gatilhos de automação](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios) · [Conectar sob Demanda](https://support.apple.com/guide/platform-support/sup7e57396ba/web)

## Como desativar

Abra **Atalhos → Automação**, selecione a regra e desative-a, ou deslize para a esquerda para apagá-la. Isso mantém uma VPN já ligada ativa. Para voltar à internet comum, desconecte-se no app ou em Ajustes → VPN. Se a VPN reconectar sozinha, confira a opção Conectar sob Demanda nos ajustes da VPN ou [remova a configuração](turn-off-vpn.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
