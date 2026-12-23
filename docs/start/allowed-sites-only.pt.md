---
layout: guide
lang: pt
title: "Só abrem alguns sites permitidos"
description: "Descubra se a sua rede tem uma lista de sites permitidos e o que você pode fazer."
entrance: open
order: 9
---

# Só abrem alguns sites permitidos

[English](allowed-sites-only.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

Algumas redes móveis só abrem sites de uma lista aprovada: serviços do governo, bancos, algumas empresas grandes. Todo o resto fica sem resposta, e as chaves comuns também.

**Ninguém pode garantir uma saída de uma rede assim, e este aplicativo também não.** Uma coisa decide tudo: se a rede deixa passar o endereço do **servidor de entrada**, o primeiro servidor ao qual a sua conexão chega. A resposta depende da operadora e da região e pode mudar no mesmo dia.

**O botão que você procura: Verificar se aqui só abrem sites permitidos**

## O que verificar primeiro

1. No celular, desligue o Wi-Fi e qualquer VPN. Depois, nas configurações, ative o compartilhamento de internet (no iPhone, **Acesso Pessoal**). No computador, escolha o celular na lista de redes Wi-Fi. Agora o computador usa a internet móvel.
2. No Proxy Workbench, escolha **Internet aberta** e clique em **Por que este site não abre?**
3. Clique em **Verificar se aqui só abrem sites permitidos** e leia a resposta.

<!-- screenshot: ../assets/screenshots/open/allowed-check.pt.png | alt: A resposta da verificação da lista de sites permitidos -->

- **“Esta rede não tem lista de permitidos.”** Uma [chave comum](i-have-a-key.pt.md) basta.
- **“Nesta rede, agora só abrem sites permitidos.”** Tente primeiro outra rede. A internet de casa muitas vezes não tem essa lista. Não há outra rede? Peça a quem deu a chave uma outra, feita para redes com lista de sites permitidos.

Não tem computador? Se o seu banco abre no celular, mas `wikipedia.org` e `github.com` não, parece ser uma lista de sites permitidos.

## Antes de pagar por seu próprio servidor de entrada

- **Quanto custa.** Você paga por dois servidores, um no exterior e outro dentro do país. Cada endereço que não passa também custa dinheiro. Alugue por hora e defina um limite para você.
- **Quem vai saber quem você é.** A empresa de hospedagem dentro do país sabe quem aluga o servidor e pode informar as autoridades. O aplicativo não consegue esconder isso. Na Rússia, essas empresas [são obrigadas a identificar os clientes](https://legalacts.ru/doc/postanovlenie-pravitelstva-rf-ot-29112023-n-2011-ob-utverzhdenii/) desde dezembro de 2023.
- **As chances podem ser menores do que antes.** Em janeiro de 2026, [a imprensa informou](https://kod.ru/vpn-fail-bely-spisok) que muitos desses servidores tinham parado de funcionar. O motivo não foi confirmado oficialmente.

Ainda quer tentar? Vá para [Seu próprio servidor de entrada](own-entry-server.pt.md).

## Se não deu certo

- **A verificação não dá uma resposta clara.** Espere alguns minutos e tente de novo. As restrições vão e voltam.
- **Ontem funcionava.** A lista muda. Faça a verificação de novo e tente a outra rede mais uma vez.
- **Você só precisa ligar ou escrever.** Ligações telefônicas comuns e SMS não precisam de internet.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
