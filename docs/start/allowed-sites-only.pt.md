---
layout: guide
lang: pt
title: "Só abrem sites permitidos"
description: "Descubra se a sua rede só deixa alguns sites passarem e o que ainda dá para tentar."
entrance: both
order: 3
---

# Só abrem sites permitidos

[English](allowed-sites-only.md)

Em algumas redes, só abrem os sites de uma lista aprovada, como bancos, sites do governo e algumas grandes empresas do país. Os outros sites não respondem, e os servidores comuns também não. Isso acontece principalmente em redes móveis.

**Ninguém pode prometer uma saída desse tipo de rede, nem este aplicativo.** Tudo depende da operadora e da região e pode mudar em um dia.

Quando quase tudo está bloqueado e só alguns sites abrem, ninguém consegue sair dessa rede.

**O botão de que você precisa: Verificar se aqui só abrem sites permitidos**

## Em um celular Android

Nosso aplicativo [Workbench VPN](phone-android.pt.md) verifica a rede do próprio celular. Você não precisa de computador.

1. Desligue o Wi-Fi e qualquer outra VPN: agora o celular usa a internet móvel.
2. Abra o aplicativo e toque em **Mais**, depois em **Redes bloqueadas**.
3. Toque em **Testar agora**.
4. Leia a resposta. Ela também fica na página principal.
   - **“Rede comum.”** Toque em **Início** e **Conectar**: só isso basta.
   - **“Aqui, só sites autorizados abrem.”** Continue no passo 5.
   - **Sem uma resposta clara.** Faça um teste manual: se o banco abrir, mas `wikipedia.org` e `github.com` não, continue no passo 5.
5. Conecte-se a outra rede, por exemplo, ao Wi-Fi de casa, e toque em **Conectar**.
6. Não tem outra rede? Toque em **Conectar** aqui mesmo. O aplicativo tenta os servidores que guardou antes.

**Preparar com antecedência.** Na mesma página, você vê quantos servidores há na reserva e quando ela foi atualizada. O botão **Preparar** reúne os servidores de uma vez: faça isso em uma rede comum. O aplicativo também atualiza a reserva sozinho: permita servidores gratuitos uma vez com **Entendi, conectar** e abra o aplicativo de vez em quando usando o Wi-Fi. Uma vez por dia, ele renova uma reserva de até 100 servidores ativos, se houver listas para esse tipo de rede.

## No computador

1. No celular, desligue o Wi-Fi e qualquer VPN e ative o roteador Wi-Fi (no iPhone, **Acesso Pessoal**). Conecte o computador a ele: assim, o computador usa a internet móvel.
2. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Pressione **Todos os métodos e ajustes**, depois **Descobrir por que um site não abre**.
4. Pressione **Verificar se aqui só abrem sites permitidos** e leia a resposta.
   - **“Esta rede não tem lista de permitidos.”** [Um botão](connect.pt.md) basta.
   - **“Nesta rede, agora só abrem sites permitidos.”** Continue no passo 5.
   - **Sem uma resposta clara.** Por enquanto, o aplicativo conhece os sites aprovados de três países. Em outros lugares, faça um teste manual: se o banco abrir, mas `wikipedia.org` e `github.com` não, continue no passo 5.
5. Conecte-se a outra rede, por exemplo, ao Wi-Fi de casa, e pressione **Conectar**. Muitas vezes, a internet de casa não tem essa lista.
6. Não tem outra rede? Pressione **Conectar** aqui mesmo. O aplicativo tenta os servidores que guardou antes.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Resposta à verificação da lista de sites permitidos" width="440">

Está com um iPhone e sem computador por perto? Se o banco abre no celular, mas `wikipedia.org` e `github.com` não, parece que a rede tem essa lista.

## Prepare-se enquanto a internet ainda está liberada

Numa rede assim, não dá mais para baixar nada. Por isso, o aplicativo no computador guarda servidores com antecedência.

1. Pressione **Conectar** uma vez e permita o uso de servidores gratuitos com **Entendi, conectar**.
2. Abra o aplicativo de vez em quando. Uma vez por dia, ele atualiza uma reserva de até 200 servidores ativos e guarda tudo no computador.
3. Compartilhe a reserva com alguém próximo também: [passe o aplicativo adiante sem internet](without-internet.pt.md).

Enquanto a rede estiver liberada, ninguém sabe quais desses servidores vão conseguir passar quando ela for bloqueada. Alguns podem funcionar; às vezes, nenhum funciona.

## Última opção: seu próprio servidor de entrada

Você aluga dois servidores: um no exterior e outro dentro do país. Isso custa dinheiro, e cada endereço que não passa também custa. A empresa de hospedagem dentro do país sabe quem alugou o servidor e talvez tenha de informar as autoridades. As regras mudam de um país para outro: informe-se primeiro. [Veja como funciona](own-entry-server.pt.md).

## Se não funcionou

- **A verificação não dá uma resposta clara.** Por enquanto, isso é comum na maioria dos países: faça um teste manual como descrito acima. Caso contrário, espere alguns minutos e tente de novo; as restrições podem aparecer e sumir.
- **Funcionava ontem.** A lista muda. Tente outra rede mais uma vez.
- **Você só precisa ligar ou mandar uma mensagem.** Ligações comuns e SMS não precisam de internet.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
