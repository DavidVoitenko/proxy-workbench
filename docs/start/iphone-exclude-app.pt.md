---
layout: guide
lang: pt
title: "Desativar a VPN para um app no iPhone"
description: "Por que o iOS geralmente não permite excluir um app da VPN e quais alternativas práticas existem no iPhone."
entrance: open
order: 14.4
---

# Desativar a VPN para um app no iPhone

[English](iphone-exclude-app.md)

O iOS geralmente não deixa um app comum de VPN excluir outro app pelo nome. A Apple restringe as regras de VPN por app a aparelhos gerenciados por uma organização via MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Por isso, nem o [Hiddify](https://apps.apple.com/app/id6596777532) nem o [Karing](https://apps.apple.com/app/id6472431552) têm uma lista de exclusão de apps como no Android.

## O que usar no lugar

### 1. Regra pelo nome do site (domínio)

Se um serviço recusar a VPN, adicione o domínio dele (por exemplo, o do seu banco) às regras de rota direta no [Karing](https://apps.apple.com/app/id6472431552) ou no [Streisand](https://apps.apple.com/app/id6450534064). Os acessos a esse domínio vão direto, enquanto o restante continua na VPN.

### 2. Desligar a VPN enquanto o app estiver aberto

Com o app **Atalhos** da Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) e o **Karing**, crie duas automações:

1. **Automação → + → App**: escolha o app, marque **É Aberto**, selecione **Executar Imediatamente** e adicione a ação do **Karing** para desligar a VPN.
2. Crie uma segunda automação com **É Fechado** que liga o **Karing** de novo.

Veja o passo a passo completo em [Iniciar VPN automaticamente no iPhone](iphone-auto-vpn.pt.md). Note que, enquanto esse app estiver aberto, todo o tráfego do iPhone sai direto, sem VPN.

### 3. Regras regionais dentro do app

Escolha seu país atual na configuração: **Região** (Region) no [Hiddify](https://apps.apple.com/app/id6596777532) ou **País ou Região** (Country Or Region) no [Karing](https://apps.apple.com/app/id6472431552). Isso envia automaticamente muitos sites locais diretamente, sem precisar montar uma lista.

### 4. Pelo computador em casa

Quando o iPhone se conecta pelo Proxy Workbench com **Sem aplicativos, por este Wi‑Fi** ([guia](phone-iphone.pt.md#2-sem-aplicativos-usando-este-wi-fi)), abra **Todos os métodos e ajustes → Escolha quais sites passam pela conexão → Todos, exceto** no computador, adicione os domínios e clique em **Salvar**.

No Android e em computadores, excluir um único app pelo nome funciona diretamente ([Um programa pela VPN](one-program.pt.md)).

## Tenha em mente

Qualquer site ou app que se conecte diretamente vê seu endereço IP real, e seu provedor de internet vê que você o abriu. Para bancos, senhas e pagamentos, acessar diretamente costuma ser mais seguro do que usar servidores grátis mantidos por desconhecidos.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
