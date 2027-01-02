---
layout: guide
lang: pt
title: "O que escolher: proxy, VPN, Tor ou DNS"
description: "O que é uma VPN, o que o seu provedor vê e o que cada opção esconde do provedor, do site e do dono do servidor."
entrance: open
order: 4.5
---

# O que escolher: proxy, VPN, Tor ou DNS

[English](vpn-proxy-tor-dns.md)

## O que é uma VPN e o que o provedor vê

Uma VPN é um caminho criptografado do seu aparelho até outro computador, o servidor. Os sites são abertos a partir dele. O seu provedor de internet vê que você se conecta ao servidor, quando e quantos dados passam, mas não quais sites você abre. Quem vê isso é o dono do servidor. Por isso uma VPN não deixa você invisível: ela transfere a sua confiança do provedor para o dono do servidor.

<!-- who-sees -->

## O que fica escondido de quem

| Opção | Do provedor: quais sites você abre | Do site: seu endereço | Do dono do servidor |
| --- | --- | --- | --- |
| Proxy | Normalmente não fica escondido | Escondido, no programa que usa o proxy | Vê seu endereço e os sites |
| VPN | Escondido | Escondido | Vê seu endereço e os sites |
| Tor | Escondido | Escondido | Nenhum dono sozinho vê os dois |
| DNS criptografado | Só as consultas: o provedor muitas vezes ainda descobre o site | Não fica escondido | O serviço de DNS vê seu endereço e os nomes que você pede |

**Proxy.** É um intermediário para um único programa, como o navegador. A maioria dos proxies gratuitos não usa criptografia, então o provedor também vê os sites.

**VPN.** Leva o navegador, ou o computador inteiro, por um servidor. Chamadas no navegador e alguns programas podem passar por fora, a menos que [todo o computador](whole-computer.pt.md) esteja coberto.

**Tor.** Passa a conexão por vários servidores de pessoas diferentes. É lento. Seu provedor pode ver que você usa Tor, e muitos sites desconfiam desses endereços. O último servidor vê o site, mas não o seu endereço. [Tor no app](../vpn/tor-and-warp.md).

**DNS criptografado.** Esconde apenas a pergunta “qual é o endereço deste site” e impede que ela seja trocada. Ajuda contra bloqueios simples, mas não é uma VPN.

Em qualquer uma dessas opções, o site reconhece você depois que você faz login. Com `https://`, o dono do servidor vê o nome do site, mas não o que você lê ou digita. Servidores gratuitos pertencem a desconhecidos: nada de banco ou senhas por eles. Mais: [É seguro?](is-it-safe.pt.md)

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
