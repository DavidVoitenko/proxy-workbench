---
layout: guide
lang: pt
title: "VPN nativa do iPhone: o que ela faz e o que não faz"
description: "Instale um perfil do VPN Gate no Safari, troque de servidor manualmente ou remova o perfil. Veja quando usar seu próprio servidor IKEv2."
entrance: open
order: 14.9
---

# VPN integrada no iPhone sem a App Store

[English](iphone-built-in-vpn.md)

Se você consegue instalar um aplicativo, teste primeiro o [perfil automático](iphone-auto-switch.pt.md). Ele troca de servidor quando um para de funcionar. Você também pode usar o [seu próprio servidor IKEv2](iphone-own-server.pt.md). A opção VPN Gate abaixo não precisa de aplicativo nem de conta de desenvolvedor.

## Transferir seu próprio perfil IKEv2 com um código QR

1. Conecte o iPhone e o computador à mesma rede Wi-Fi de casa. No Proxy Workbench, abra **Celular e outros dispositivos → iPhone e Apple TV → VPN integrada**.
2. Se já houver um servidor IKEv2 configurado no aplicativo, selecione o seu dispositivo. Caso contrário, escolha um arquivo `.mobileconfig` XML existente de até 256 KB. Perfis podem conter senhas e certificados: use apenas um arquivo do seu próprio servidor.
3. Clique em **Mostrar código QR** e não mostre o código a outras pessoas. Em até cinco minutos, use a câmera para abri-lo no Safari. Se o navegador avisar sobre o certificado, compare o endereço e a impressão digital SHA-256 com os da tela do computador. Cancele se forem diferentes ou se você não puder conferi-los. O link fecha após o primeiro download.
4. Permita o download, abra Ajustes → Perfil Baixado e confira o endereço do servidor, os certificados e as regras sob demanda. Instale o perfil em até oito minutos e ative a VPN. Depois disso, o computador pode ser desligado.

Clique em **Cancelar download** para invalidar o link. Para remover um perfil instalado, abra Ajustes → Geral → VPN e Gerenciamento de Dispositivo, selecione o perfil e toque em Remover Perfil.

## Antes de se conectar ao VPN Gate

Os voluntários que mantêm os servidores do [VPN Gate](https://www.vpngate.net/en/) são desconhecidos. Eles podem ver os endereços dos sites e o tráfego sem criptografia. O VPN Gate [guarda registros de conexão por pelo menos três meses](https://www.vpngate.net/en/about_abuse.aspx). O L2TP/IPsec usa criptografia antiga e uma chave compartilhada pública. Evite enviar senhas ou dados bancários por essa conexão.

Quando você liga essa VPN, o perfil pede ao celular para enviar todo o tráfego pelo servidor escolhido. Se a conexão cair, o tráfego pode passar fora da VPN. O celular não troca de servidor nem atualiza essa lista sozinho.

## Instalar e escolher um servidor

1. No **Safari**, abra [Sem aplicações nem App Store](https://proxyworkbench.com/iphone.pt.html#builtin). Expanda a seção e toque em “Ver última verificação”. Confira a data e os países. Se o perfil não estiver disponível, veja a configuração manual abaixo.
2. Toque em “Descarregar perfil VPN”. Se o Safari salvar `iphone-builtin.mobileconfig`, abra o arquivo em Downloads. Toque em **Permitir**. Em até [8 minutos](https://support.apple.com/102400), abra **Ajustes → Perfil Baixado**.
3. O perfil não tem assinatura. Confira se “Proxy Workbench · VPN Gate” lista apenas conexões VPN, sem certificados nem gerenciamento do dispositivo. Toque em **Instalar** e confirme com o código do iPhone.
4. Abra **Ajustes → Geral → VPN e Gerenciamento de Dispositivo → VPN**. Escolha VPN Gate 01 e ative a VPN. Para trocar manualmente, desligue-a, selecione outra entrada e conecte novamente. As letras indicam o país de saída no momento da verificação.

Para desconectar, desative a VPN. Para remover todas as entradas desse perfil, vá em **Ajustes → Geral → VPN e Gerenciamento de Dispositivo**, selecione “Proxy Workbench · VPN Gate” e toque em **Remover Perfil**.

## Se não funcionou

- **Sem perfil ou data antiga.** O verificador usa a [lista do VPN Gate](https://www.vpngate.net/api/iphone/) e ignora servidores marcados apenas para uso acadêmico. Ele testa o endereço de saída, o país, a resposta de sites e a velocidade duas vezes, com um minuto entre as rodadas. Se menos de três servidores passarem, o perfil anterior continua disponível. Um servidor pode sair do ar depois. Para atualizar a lista no celular, baixe e instale o novo perfil.
- **Configurar uma conexão manualmente.** No [VPN Gate](https://www.vpngate.net/en/), encontre um servidor público marcado como L2TP/IPsec e leia os termos de quem o mantém. Na lista de VPN, toque em “Adicionar Configuração de VPN”, escolha L2TP e digite o endereço do servidor. O [usuário, a senha e a chave compartilhada públicos](https://www.vpngate.net/en/howto_l2tp.aspx) são todos `vpn`. Escolha se quer enviar todo o tráfego e salve.
- **Sem conexão.** Algumas redes bloqueiam L2TP/IPsec ou IKEv2. Tente outro servidor, o [proxy no Wi-Fi](iphone-dns-proxy.pt.md) ou um [app para iPhone](iphone.pt.md). VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC e WireGuard precisam de um app. O DNS criptografado sozinho não é uma VPN.

## O que o iOS suporta

A [Apple lista](https://support.apple.com/guide/platform-support/sup7e57396ba/web) L2TP, IPsec e IKEv2. Do iOS 17 ao 27, o [esquema de perfis da Apple](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml) permite várias entradas de VPN (`com.apple.vpn.managed`) em um único perfil instalado manualmente. Uma verificação feita no Linux não garante que o seu iPhone vai se conectar.

Para L2TP sobre IPsec, a [Apple documenta](https://support.apple.com/guide/deployment/depae3d361d0/web) senha MS-CHAPv2 e chave compartilhada. O celular negocia a criptografia com o servidor: o perfil L2TP não permite escolher a cifra. O verificador usa AES-128 ou AES-256 com SHA-1. A Apple não confirma explicitamente o Conectar sob Demanda para essa configuração L2TP. Conecte-se manualmente.

Para conexões automáticas, use um perfil IKEv2 compatível de um servidor confiável. Na configuração manual, escolha IKEv2 em “Adicionar Configuração de VPN” e informe o endereço do servidor, o ID remoto e a conta. Em sistemas atuais, use AES e SHA-2. A partir do iOS 26, a Apple removeu DES, 3DES e SHA-1 das configurações de perfil IKEv2.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
