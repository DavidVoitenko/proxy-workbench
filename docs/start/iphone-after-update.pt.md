---
layout: guide
lang: pt
title: "A VPN parou após atualizar o iPhone: confira passo a passo"
description: "Seis verificações, da mais simples à mais avançada, quando a VPN para de conectar ou de abrir sites depois de uma atualização do iOS."
entrance: open
order: 14.3
---

# A VPN parou após atualizar o iPhone: confira passo a passo

[English](iphone-after-update.md)

Depois de uma atualização do iOS, a VPN quase sempre para porque a lista de servidores grátis venceu, o app precisa de atualização na App Store ou a configuração de VPN salva precisa ser recriada. Siga os passos abaixo, do mais simples ao mais avançado, e pare assim que os sites voltarem a abrir.

## 1. Teste a internet normal e reinicie o iPhone

Desligue a VPN no app e abra qualquer site comum. Se nada carregar, verifique seu Wi-Fi ou dados celulares primeiro e depois reinicie o iPhone.

## 2. Atualize a lista de servidores

Servidores grátis não duram muito.

- No [Hiddify](https://apps.apple.com/app/id6596777532), toque no botão com duas setas no cartão do perfil.
- No [Karing](https://apps.apple.com/app/id6472431552), abra **Meus Perfis** (My Profiles) e toque na nuvem com uma seta.
- Se não resolver, escolha outro país (exceto o seu) na [página de servidores](https://proxyworkbench.com/servers.pt.html).

## 3. Atualize o app na App Store

Abra a App Store e instale as atualizações de [Hiddify](https://apps.apple.com/app/id6596777532), [Karing](https://apps.apple.com/app/id6472431552), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215), [Streisand](https://apps.apple.com/app/id6450534064) ou [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690). Depois de grandes atualizações do iOS, os desenvolvedores costumam lançar correções para o túnel.

## 4. Confira uma segunda VPN, o proxy do Wi-Fi, o DNS e a data

- Abra **Ajustes → Geral → VPN e Gerenciamento de Dispositivo** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)). Desative qualquer outra VPN e verifique **DNS**: um perfil antigo pode entrar em conflito.
- Abra **Ajustes → Wi-Fi**, toque no “i” ao lado da sua rede e confira **Configurar Proxy**. Se você não estiver compartilhando do computador, deixe em **Desativado**.
- Confirme que data e hora estão no automático: um relógio errado quebra conexões criptografadas.

## 5. Apague e recrie a configuração de VPN

1. Abra **Ajustes → Geral → VPN e Gerenciamento de Dispositivo → VPN** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).
2. Toque no “i” ao lado do app, toque em **Apagar VPN** e confirme.
3. Abra o app de novo, toque em conectar, depois em **Permitir** e digite o código do iPhone.

Se você usa um perfil IKEv2, saiba que a partir do iOS 26 a Apple removeu métodos de criptografia antigos (DES, 3DES, SHA-1 e grupos de chaves fracos). Você precisa de um perfil moderno com AES-256-GCM e SHA2-256.

## 6. Tente um segundo app ou redefina os ajustes de rede

Se um app continuar falhando, adicione a mesma lista a um segundo app da [tabela de cinco apps](iphone-apps.pt.md). Em último caso, abra **Ajustes → Geral → Transferir ou Redefinir o iPhone → Redefinir → Redefinir Ajustes de Rede** ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios)). Isso apaga senhas de Wi-Fi salvas e VPNs manuais, mas mantém suas fotos, apps e arquivos.

Guias relacionados: [Como desativar ou remover qualquer VPN](turn-off-vpn.pt.md) · [Conectado, mas nada abre](connected-but-nothing-opens.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
