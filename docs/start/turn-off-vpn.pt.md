---
layout: guide
lang: pt
title: "Como desativar ou remover qualquer VPN"
description: "Desative ou apague uma VPN no iPhone, Android, Windows ou Mac e recupere a internet se ela cair."
entrance: both
order: 6
---

# Como desativar ou remover qualquer VPN

[English](turn-off-vpn.md)

Desativar uma VPN mantém o app no aparelho. Removê-la apaga a configuração. Um plano pago continua cobrando de qualquer jeito: veja [como cancelar](cancel-vpn-subscription.pt.md). O aparelho é do trabalho ou da escola? Pergunte antes a quem cuida dele.

## iPhone e iPad

1. Abra **Ajustes → Geral → VPN e Gerenciamento de Dispositivo**.
2. Para desativar uma VPN, desconecte-a por lá.
3. Para removê-la, toque no “i” ao lado dela, depois em **Apagar VPN** e confirme ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Apague o app da VPN também: toque e segure o ícone, escolha **Remover App** e apague ([Apple](https://support.apple.com/en-us/101550)).

## A VPN no iPhone liga sozinha

- **Conectar sob Demanda.** Toque no “i” ao lado da VPN. Se vir **Conectar sob Demanda**, desative.
- **O app.** Um app de VPN pode adicionar a VPN de novo. Desative a conexão automática dentro dele ou apague o app.
- **Um perfil.** Em **Ajustes → Geral → VPN e Gerenciamento de Dispositivo**, toque no perfil que você não quer, depois em **Apagar Perfil** e reinicie o iPhone. Os ajustes e apps que vieram com o perfil também somem ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Abra **Configurações → Rede e internet → VPN**. Os nomes variam entre celulares: se não encontrar, pesquise por “VPN” nas configurações.
2. Toque na engrenagem ao lado da VPN e desative-a. **VPN sempre ativa** está ligada? Desative também.
3. Para remover, toque em **Esquecer** ([Google](https://support.google.com/android/answer/9089766)).
4. Veio com um app? No **Google Play**, toque na foto do seu perfil, em **Gerenciar apps e dispositivos**, **Gerenciar**, escolha o app e toque em **Desinstalar** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Para desativar, selecione o ícone de rede na barra de tarefas e desligue a VPN. As mesmas VPNs ficam em **Configurações → Rede e internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. VPN com programa próprio: abra **Configurações → Aplicativos → Aplicativos instalados**, encontre o app, clique nos três pontos e em **Desinstalar** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Uma conexão adicionada manualmente no Windows pode ser removida pelo PowerShell: `Get-VpnConnection` mostra os nomes, `Remove-VpnConnection -Name "the name"` remove a escolhida ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Abra **Ajustes do Sistema** e clique em **VPN** à esquerda. Desative a chave.
2. Para remover, clique no “i” ao lado e depois em **Remover Configuração** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Conectar sob demanda** fica na mesma página: desative se a VPN voltar.
3. Um perfil: **Ajustes do Sistema → Geral → Gerenciamento de Dispositivos**, escolha o perfil e remova ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. O app: use o desinstalador dele, se houver, ou arraste de **Aplicativos** para o Lixo ([Apple](https://support.apple.com/en-us/102610)).

## Sem internet depois de usar uma VPN

Uma VPN pode deixar um proxy ou DNS alterado. Reinicie o computador primeiro e depois confira aqui. Em computadores do trabalho, esses ajustes podem ser intencionais.

- **Windows, proxy.** **Configurações → Rede e internet → Proxy**: clique em **Configurar** ao lado de **Usar um servidor proxy**, desative e clique em **Salvar**. Faça o mesmo em **Usar script de configuração** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Configurações → Rede e internet → Wi-Fi** ou **Ethernet**, abra sua rede, clique em **Editar** ao lado de **Atribuição de IP**, escolha **Automático (DHCP)** e clique em **Salvar** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Anote os valores antigos antes.
- **Mac, proxy.** **Ajustes do Sistema → Rede**, sua conexão, **Detalhes → Proxies**: desative os proxies que você não configurou e clique em **OK**.
- **Mac, DNS.** Nos mesmos **Detalhes**, depois em **DNS**: selecione o servidor que você não adicionou e clique no botão de menos ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Se a VPN era o Proxy Workbench

- **Desconectar** restaura os ajustes de internet que o app mudou.
- Após um travamento, abra o app de novo. Se avisar que os ajustes não voltaram, clique em **Detalhes** e depois em **Restaurar os ajustes**.
- Você ativou DNS criptografado para todo o computador? Clique em **Restaurar os ajustes anteriores**.
- Para remover tudo, siga [Remover o app](remove-the-app.pt.md).

O app desfaz apenas o que ele mesmo alterou. O que outra VPN deixou para trás precisa ser removido manualmente como acima.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
