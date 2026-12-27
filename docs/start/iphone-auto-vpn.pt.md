---
layout: guide
lang: pt
title: "Iniciar VPN automaticamente no iPhone: Wi-Fi desconhecido e apps escolhidos"
description: "Como ligar a VPN automaticamente no iPhone com Atalhos, Conectar sob Demanda e o que o nosso gerador de perfis de configuração suporta."
entrance: open
order: 14.1
---

# Iniciar VPN automaticamente no iPhone: Wi-Fi desconhecido e apps escolhidos

[English](iphone-auto-vpn.md)

Sem computador, seu iPhone pode ligar a VPN sozinho quando você abre um app escolhido ou sai do Wi-Fi de casa usando o app **Atalhos** da Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) e o [Karing](https://apps.apple.com/app/id6472431552). Para manter a VPN sempre ligada, use **Conectar sob Demanda** do iOS ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Ao abrir um app escolhido

O Hiddify não tem ação no Atalhos para iniciar o túnel fora do app, então use o **Karing**. Conecte manualmente no Karing uma vez primeiro para que o iOS salve a configuração de VPN.

1. Abra **Atalhos** e vá para a aba **Automação**.
2. Toque em **+** e escolha **App**.
3. Escolha o app desejado, mantenha **For Aberto**, selecione **Executar Imediatamente** e toque em **Seguinte**.
4. Toque em **Nova Automação em Branco**, pesquise por **Karing**, adicione a ação de alternar VPN e deixe **ON** ativado.
5. Toque em **OK**. Para desligar a VPN ao fechar o app, crie uma segunda automação com **For Fechado** e a chave desligada.

Em algumas versões do iOS, a ação do Karing nos Atalhos pode não atualizar o estado: se isso acontecer, toque diretamente no escudo dentro do Karing.

## Em redes Wi-Fi desconhecidas

O Atalhos dispara em redes com nome conhecido, e não em qualquer Wi-Fi desconhecido, então configure a sua rede de casa:

1. No **Atalhos**, abra **Automação → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Escolha sua rede de casa, marque a desconexão dela, escolha **Executar Imediatamente** e adicione a ação do **Karing** para ligar a VPN.
3. Crie uma segunda automação que desliga o **Karing** quando você se conecta ao Wi-Fi de casa.

Para manter a VPN conectada o tempo todo, abra **Ajustes → VPN**, toque no “i” ao lado do **Karing** e ative **Conectar sob Demanda** (ou **Always keep connected** dentro do Karing).

Se a VPN continuar ligando sozinha e você quiser parar isso, veja [Como desativar ou remover qualquer VPN](turn-off-vpn.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
