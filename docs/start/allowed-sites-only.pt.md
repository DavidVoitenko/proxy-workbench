---
layout: guide
lang: pt
title: "Só abrem sites permitidos"
description: "Descubra se a sua rede só deixa alguns sites passar e o que ainda dá para tentar."
entrance: open
order: 10
---

# Só abrem sites permitidos

[English](allowed-sites-only.md)

Em algumas redes, só abrem os sites de uma lista aprovada, como bancos, sites do governo e algumas grandes empresas do país. Os outros sites não respondem, e os servidores comuns também não. Isso acontece principalmente em redes móveis.

**Ninguém pode prometer uma saída desse tipo de rede, nem este aplicativo.** Tudo depende da operadora e da região e pode mudar em um dia.

**O botão de que você precisa: Verificar se aqui só abrem sites permitidos**

## O que fazer

1. No celular, desligue o Wi-Fi e qualquer VPN. Depois, ative o roteador Wi-Fi (no iPhone, **Acesso Pessoal**). Conecte o computador a ele: assim, o computador usa a internet móvel.
2. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download).
3. Pressione **Um site não abre?**
4. Pressione **Verificar se aqui só abrem sites permitidos** e leia a resposta.
   - **“Esta rede não tem uma lista de sites permitidos.”** Basta [um botão](connect.pt.md).
   - **“Só abrem agora sites de uma lista permitida nesta rede.”** Continue no passo 5.
   - **Não há uma resposta clara.** Por enquanto, o aplicativo conhece os sites aprovados de um só país. Em outros lugares, faça um teste: se o banco abrir, mas `wikipedia.org` e `github.com` não, continue no passo 5.
5. Conecte-se a outra rede, por exemplo, ao Wi-Fi de casa, e pressione **Conectar**. Muitas vezes, a internet de casa não tem essa lista.
6. Não tem outra rede? Pressione **Conectar** aqui mesmo. O aplicativo tenta usar os servidores que guardou antes.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Resposta à verificação da lista de sites permitidos" width="440">

Está sem computador? Se o banco abre no celular, mas `wikipedia.org` e `github.com` não, pode ser uma rede com essa lista.

## Prepare-se enquanto a internet ainda está liberada

Numa rede assim, não dá mais para baixar nada. Por isso, o aplicativo guarda servidores com antecedência.

1. Pressione **Conectar** uma vez e permita o uso de servidores gratuitos com **Entendi, conectar**.
2. Abra o aplicativo de vez em quando. Uma vez por dia, ele atualiza uma reserva de até 200 servidores ativos e guarda tudo no computador.
3. Compartilhe a reserva com alguém próximo também: [passe o aplicativo adiante sem internet](without-internet.pt.md).

Enquanto a rede estiver liberada, ninguém sabe quais desses servidores vão conseguir passar quando ela for bloqueada. Alguns podem funcionar; às vezes, nenhum funciona.

## Última opção: seu próprio servidor de entrada

Você aluga dois servidores: um no exterior e outro dentro do país. Isso custa dinheiro, e cada endereço que não passa também custa. A empresa de hospedagem dentro do país sabe quem alugou o servidor e talvez tenha de informar as autoridades. As regras mudam de um país para outro: informe-se primeiro. [Veja como funciona](own-entry-server.pt.md).

## Se não funcionou

- **A verificação não dá uma resposta clara.** Por enquanto, isso é comum na maioria dos países: faça um teste como no passo 4. Caso contrário, espere alguns minutos e tente de novo; as restrições podem aparecer e sumir.
- **Funcionava ontem.** A lista muda. Tente outra rede mais uma vez.
- **Você só precisa ligar ou mandar uma mensagem.** Ligações comuns e SMS não precisam de internet.
