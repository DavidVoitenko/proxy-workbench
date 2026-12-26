---
layout: guide
lang: pt
title: "Steam Deck: primeira atualização e VPN no Gaming Mode"
description: "Atualize um Steam Deck novo por uma rede com VPN e mantenha uma VPN WireGuard ativa no Gaming Mode sem alterar o SteamOS."
entrance: open
order: 19.5
---

# Steam Deck: primeira atualização e VPN no Gaming Mode

[English](steam-deck.md)

Um Steam Deck novo não baixa a primeira atualização em uma rede restrita, ou a VPN cai quando você volta para o Gaming Mode.

## Primeiro uso e atualização

A tela de configuração inicial não tem campo de proxy, e um ponto de acesso comum do Android pula a VPN. Conecte o Steam Deck a uma rede que já usa VPN:

- Um [roteador com seu próprio servidor](home-router.pt.md), ou um [gateway doméstico em Linux](home-gateway.pt.md).
- Um computador Windows rodando o Proxy Workbench com **Todo o computador** e compartilhamento de internet configurado para o ponto de acesso (veja [Xbox](xbox.pt.md)).

Segundo o [guia da Valve](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28), os modelos LCD vêm no modo de armazenamento da bateria: conecte o carregador por um instante antes de ligar o Deck.

## VPN no Gaming Mode

Adicionar um perfil WireGuard no Desktop Mode mantém a configuração dentro do NetworkManager, sem mexer nos arquivos somente leitura do SteamOS ([FAQ do Desktop no Steam Deck](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. Pressione STEAM → Power → Switch to Desktop (o trackpad direito move o mouse; STEAM + X abre o teclado).
2. Salve um arquivo `.conf` do WireGuard para [seu próprio servidor](i-have-a-key.pt.md) e copie-o para o Steam Deck.
3. Abra System Settings → Connections (ou Network) → + → Import VPN connection, selecione o arquivo `.conf` e salve.
4. Clique em Connect na nova conexão VPN e confira se um site abre no navegador.
5. Dê um clique duplo em Return to Gaming Mode na área de trabalho. Confira se a VPN ainda está ativa depois de trocar de modo. Não espere que ela continue ativa após suspensão ou reinício. Para desligá-la, volte ao Desktop Mode e desconecte.

Sem um servidor próprio, você pode definir um proxy manual HTTP/HTTPS nas configurações de rede do Desktop Mode usando o **Endereço** e a **Porta** de [Compartilhar VPN no Android](share-from-phone.pt.md) ou de um computador. Só aplicativos que usam proxy enviam tráfego TCP por ele. Jogos online via UDP podem mostrar seu endereço.

## Se não funcionou

- A VPN sumiu depois da suspensão ou de uma atualização. Volte ao Desktop Mode e reconecte o perfil WireGuard salvo. Não instale ferramentas de VPN via `pacman`, porque atualizações do SteamOS apagam mudanças no sistema.
- Sem internet depois de parar o compartilhamento. Desative o proxy manual nas configurações de rede do Desktop Mode.
- A primeira atualização trava. Tente um adaptador Ethernet com fio ligado a um roteador com VPN, ou um servidor mais próximo.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
