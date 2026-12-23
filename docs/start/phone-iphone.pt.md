---
layout: guide
lang: pt
title: "Conectar um iPhone"
description: "Passe uma chave do computador para o iPhone escaneando um só código."
entrance: open
order: 6
---

# Conectar um iPhone

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

**Não é possível conectar um iPhone sem [uma chave](i-have-a-key.pt.md).** O Proxy Workbench não tem aplicativo próprio para iPhone. O seu computador mostra um código, e um aplicativo da App Store lê esse código. Depois disso, o celular funciona sem o computador.

**O botão que você procura: Mostrar código QR**

## O que fazer

1. No iPhone, instale um aplicativo da [lista abaixo](#qual-aplicativo-instalar). Confira o nome do desenvolvedor: existem imitações.
2. No computador, abra o Proxy Workbench. Escolha **Internet aberta**, depois **O celular e outras pessoas** e **Conectar um celular**.
3. Em **Aplicativo no celular**, escolha o mesmo aplicativo, na lista do iPhone. Em **Chave**, escolha a sua chave.
4. Clique em **Mostrar código QR**. Aparece um quadrado preto e branco.
5. No celular, abra o aplicativo, toque no sinal de mais e escolha escanear um código. Aponte a câmera para o quadrado.
6. Ative a conexão nesse aplicativo. O iPhone pergunta se o aplicativo pode adicionar uma configuração de VPN. Permita.
7. Abra o site que antes não abria.

<!-- screenshot: ../assets/screenshots/open/phone-qr.pt.png | alt: O computador mostra um código QR com uma chave para o celular -->

## Qual aplicativo instalar

- **Hiddify Proxy & VPN**, desenvolvedor Holistic Resilience. Grátis, escaneia o código.
- **Happ - Proxy Utility**, desenvolvedor Flyfrog LLC. Grátis, escaneia o código.
- **Streisand**, desenvolvedor ARCADIA ODYSSEY INC. Grátis, escaneia o código.
- **Shadowrocket**, desenvolvedor Shadow Launch Technology Limited. $2.99, escaneia o código. Também está na App Store russa.
- **Karing**, desenvolvedor Supernova Nebula LLC. Grátis, você cola a chave. Também está na App Store russa.

Isto é o que a App Store americana e a russa mostravam em 22 de dezembro de 2026. O preço é o da loja americana.

> O código é a sua chave. Não o mostre a desconhecidos nem publique uma foto dele. Estes aplicativos são feitos por outras pessoas, e este projeto não tem controle sobre eles.

## Se não deu certo

- **Não aparece nenhum código.** Para o Karing, o computador não mostra código. Envie a chave para você mesmo, por exemplo por e-mail, e copie no iPhone. No Karing, abra as configurações, adicione uma configuração, cole a chave, volte e conecte.
- **Você não tem computador.** Copie a chave no iPhone e cole em um destes aplicativos do mesmo jeito.
- **A App Store não tem esse aplicativo.** Pegue outro da lista.
- **Um aplicativo gratuito pede dinheiro logo de cara.** Provavelmente não é o certo. Confira o desenvolvedor.
- **“Chaves que este aplicativo não aceita.”** Escolha outro aplicativo ou outra chave.
- **O celular conecta, mas os sites não abrem.** Tente outra chave. Se só abrem bancos e serviços do governo, leia [Só abrem alguns sites permitidos](allowed-sites-only.pt.md).

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
