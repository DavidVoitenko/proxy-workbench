---
layout: guide
lang: pt
title: "Seu próprio servidor de entrada para uma rede com sites permitidos"
description: "Teste um endereço antes de pagar por mais e depois junte dois servidores em uma só saída."
entrance: open
order: 10
---

# Seu próprio servidor de entrada para uma rede com sites permitidos

[English](own-entry-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

Leia primeiro [Só abrem alguns sites permitidos](allowed-sites-only.pt.md): lá você vê quanto isto custa, quem vai saber quem você é e por que ninguém pode garantir o resultado.

Você precisa de [uma chave de um servidor no exterior](own-server.pt.md) e de dinheiro para um segundo servidor, dentro do país. Antes de você continuar, o aplicativo verifica se a rede deixa passar o endereço dele.

**O botão que você procura: Verificar deste computador**

## O que fazer

Escolha **Internet aberta**, depois **Por que este site não abre?** e **Aqui só abrem alguns sites**. O aplicativo guia você em sete passos.

1. **Verificar a rede.** Desligue qualquer VPN e conecte o computador à [internet compartilhada do seu celular](allowed-sites-only.pt.md#o-que-verificar-primeiro). Clique em **Verificar deste computador**.
2. **Um servidor no exterior.** Escolha a chave do seu servidor no exterior e clique em **Continuar**.
3. **Em nome de quem está o servidor.** Leia o aviso. Siga adiante só se você aceitar isso: marque **Entendo que o provedor sabe quem eu sou** e clique em **Continuar**.
4. **Alugar um servidor dentro do país.** Contrate o mais barato, por hora. O aplicativo mostra uma linha que começa com `ssh-ed25519`: ao fazer o pedido, cole essa linha no campo da chave SSH. Digite o endereço do novo servidor e quanto você pagou. Depois clique em **Continuar**.
5. **Verificar o endereço dele.** De novo pela internet do celular, clique em **Verificar deste computador**. Esta verificação decide tudo.
   - **O endereço abre.** Vá para o passo 6.
   - **Não abre.** Primeiro consiga um novo endereço e só depois apague o servidor antigo. Senão, você pode receber o mesmo de volta. Depois digite o novo endereço e clique em **Usar outro endereço**.
6. **Configurar o servidor.** Conecte o computador à internet de sempre e clique em **Começar a configurar**. Compare a impressão digital com a que está no site da hospedagem. São iguais? Clique em **São iguais**, leia a lista de mudanças e clique em **Configurar o servidor**.
7. **Verificar os dois servidores juntos.** Volte para a internet do celular e clique em **Verificar deste computador**. Quando aparecer **Tudo funciona**, clique em **Conectar**.

<!-- screenshot: ../assets/screenshots/open/entry-check.pt.png | alt: O aplicativo mostra se a rede deixa passar o endereço do servidor de entrada -->

O aplicativo soma o que você pagou, e assim você vê quanto já gastou.

## Se não deu certo

- **Três endereços seguidos não passaram.** Escolha **Outro provedor** ou pare aqui. Insistir no mesmo lugar raramente ajuda.
- **Você não consegue verificar deste computador.** O botão **Pedir a alguém que está lá** cria um link. Essa pessoa abre o link no aplicativo dela e envia a resposta a você.
- **Funcionava e parou.** Abra a mesma seção e verifique de novo. O aplicativo diz qual dos dois servidores não responde.
- **Você desistiu.** Apague os dois servidores nos sites de hospedagem, senão você continua pagando.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
