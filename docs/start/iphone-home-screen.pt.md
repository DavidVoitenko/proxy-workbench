---
layout: guide
lang: pt
title: "Proxy Workbench na Tela de Início do iPhone"
description: "Adicione o ícone pelo Safari, importe o perfil de um país e conecte-se com um atalho. Confira qual país os sites veem e guarde o último resultado offline."
entrance: open
order: 14.06
---

# Proxy Workbench na Tela de Início do iPhone

[English](iphone-home-screen.md)

No iPhone ou iPad, abra o [Proxy Workbench](https://proxyworkbench.com/my.pt.html) no Safari. Toque em **Compartilhar → Adicionar à Tela de Início**. Se aparecer **Abrir como App da Web**, mantenha a opção ativada. Toque em **Adicionar**. Abra a página pelo novo ícone enquanto estiver online.

Buscamos, verificamos e atualizamos os servidores. Quem ativa a VPN é o [app sing-box da SagerNet e de seus colaboradores](https://github.com/SagerNet/sing-box-for-apple). Ele é distribuído sob a [licença GPL 3 ou posterior](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Desconhecidos administram os servidores grátis e podem ver quais sites você acessa. Evite digitar senhas e acessar seu banco.

## Primeira conexão

1. Toque em **Configurar** e depois em [**Instalar sing-box pela App Store**](https://apps.apple.com/app/id6785326793). Se já tiver o app, pule a instalação.
2. Mantenha **Todos os países** ou toque em **Escolher país**. Toque em **Adicionar ao sing-box**, depois em **Abrir** e confirme a importação. No sing-box, toque em **Import** e depois em **Create**.
3. Na primeira vez, toque em **Install Network Extension** no sing-box, depois em **Permitir**, e digite o código do iPhone. Selecione o novo perfil e toque em ▶︎. Na página de configuração, toque em **Verificar VPN**.

Quer escolher um país para sites específicos ou bloquear anúncios? No passo 2, mantenha **Todos os países** e marque **Perfil com opções**. A opção vem desativada. A página verifica a lista no GitHub. Se o perfil não estiver lá, o perfil padrão continua selecionado. Desmarque a opção para voltar ao perfil padrão. No sing-box, abra [Groups](iphone-auto-switch.pt.md). Se já tiver adicionado os dois perfis, volte ao perfil padrão no sing-box.

## Como se conectar pelo botão grande

1. No app **Atalhos**, toque em **+** e procure **sing-box**. Adicione **Start sing-box** e escolha o perfil do Proxy Workbench que acabou de usar.
2. Dê ao atalho o nome **Proxy Workbench**. Execute-o no app Atalhos e confira a conexão no sing-box.
3. No nosso app da web, abra **Conectar com um toque** e ative **Usar meu atalho do Proxy Workbench**. Agora o botão **Conectar** [executa esse atalho](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). O iOS pode pedir confirmação. Desative a opção para voltar a exibir o botão **Configurar**. Para se desconectar, use o sing-box.

A ação [Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) foi criada para o iOS 16 e versões posteriores. As ações disponíveis dependem das versões do app e do iOS. Se essa ação não aparecer, a partir do iOS 16.4 você pode tentar a ação [Definir VPN](https://support.apple.com/en-us/101583) da Apple. Escolha **Conectar** e a configuração de VPN **sing-box**. Se ela não aparecer na lista, conecte-se pelo sing-box. O link de importação só adiciona um perfil.

Para mudar de país, adicione o novo perfil e selecione-o no sing-box. Se o atalho indicar um perfil, selecione o novo nele também.

## Como interpretar a verificação

Ao tocar em **Verificar VPN**, a página pergunta à Cloudflare qual país ela identifica pelo seu endereço IP. Compare esse país com o seu. Se você repetir a verificação sem fechar a página, também verá se o endereço mudou. O resultado é apenas uma pista. A VPN pode usar um servidor no seu país e um proxy também pode mudar seu endereço. Só o iOS e o sing-box podem confirmar se a VPN está ativa. Para saber mais, [verifique a conexão](https://proxyworkbench.com/vpn-check.pt.html).

Abra a página pelo ícone e, em **Adicionar à Tela de Início**, ative **Guardar uma cópia offline**. Espere aparecer **Disponível offline**. O aparelho guarda a página, o nome do perfil escolhido, o último país detectado, a hora da verificação e os dados públicos sobre a quantidade de servidores. Seu endereço IP não é salvo. Desative a opção para remover a cópia. O Safari e o app da web podem ter ajustes diferentes. Offline, você só vê os resultados da última verificação.

## Não funcionou?

- **Mesmo país?** O servidor pode estar no seu país. Confira o perfil e o botão da VPN no sing-box. Escolha outro país e toque em **Verificar VPN** novamente.
- **Sem internet?** Conecte-se ao Wi-Fi ou ative os dados celulares e toque em **Verificar VPN**.
- **A lista tem mais de um dia?** Toque em **Atualizar lista** e atualize o perfil no sing-box.

1. Se a importação falhar, abra a seção **Não funcionou?** e copie o endereço para um novo perfil remoto no sing-box. Dê a ele o nome **Proxy Workbench**.
2. Se o atalho falhar, confira o nome e o perfil. Tente ativar a VPN pelo sing-box.
3. Atualize a lista de países e tente outro perfil. Veja [VPN no iPhone sem computador](iphone-without-computer.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
