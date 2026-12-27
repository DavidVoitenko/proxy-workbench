---
layout: guide
lang: pt
title: "Seu servidor de entrada para uma rede com sites permitidos"
description: "Teste um endereço antes de pagar por mais e depois una dois servidores para criar uma saída."
entrance: expert
order: 32
---

# Seu servidor de entrada para uma rede com sites permitidos

[English](own-entry-server.md)

Leia primeiro [Só abrem sites permitidos](allowed-sites-only.pt.md). Lá você encontra os custos, quem pode saber que é você e por que ninguém pode garantir que funcione.

Até agora, o aplicativo só conhece os sites permitidos de um país, e este método precisa deles. Em outros lugares, a primeira verificação não dá uma resposta clara.

Você precisa de [um servidor seu no exterior](own-server.pt.md) e dinheiro para alugar outro dentro do país, o servidor de entrada. Antes de continuar, o aplicativo verifica se a rede deixa o endereço dele passar.

**O botão de que você precisa: Verificar deste computador**

## O que fazer

Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Todos os métodos e ajustes → Descobrir por que um site não abre** e depois **Aqui só abrem alguns sites**. O aplicativo orienta você em sete passos.

1. **Verificar a rede.** Desligue qualquer VPN e conecte o computador ao [roteador Wi-Fi do celular](allowed-sites-only.pt.md#no-computador). Pressione **Verificar deste computador**.
2. **Um servidor no exterior.** Escolha o seu servidor no exterior e pressione **Continuar**.
3. **Em nome de quem está o servidor.** Leia o aviso. Só continue se estiver de acordo: marque **Entendo que o provedor sabe quem eu sou** e pressione **Continuar**.
4. **Alugar um servidor dentro do país.** Peça o mais barato, por hora. O aplicativo mostra uma linha que começa com `ssh-ed25519`: cole-a no campo de chave SSH do pedido. Digite o endereço do servidor novo e pressione **Continuar**.
5. **Verificar o endereço dele.** Conecte o computador de novo ao roteador Wi-Fi do celular e pressione **Verificar deste computador**. Esta verificação é decisiva.
   - **O endereço abre.** Vá para o passo 6.
   - **Não abre.** Primeiro peça um endereço novo. Exclua o servidor antigo só depois, para não receber o mesmo endereço de novo. Digite o novo endereço e pressione **Usar outro endereço**.
6. **Configure o servidor.** Conecte o computador à internet de sempre e pressione **Começar a configurar**. Compare a impressão digital com a que aparece no site de hospedagem. São iguais? Pressione **São iguais**, leia a lista de alterações e pressione **Configurar o servidor**.
7. **Verificar os dois servidores juntos.** Volte para o roteador Wi-Fi do celular e pressione **Verificar deste computador**. Quando aparecer **Tudo funciona**, pressione **Conectar**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: O aplicativo mostra se a rede deixa passar o endereço do servidor de entrada -->

**É bom saber.** Decida antes quanto está disposto a perder. O aplicativo soma os valores que você pagou para mostrar quanto já gastou.

## Se não funcionou

- **Três endereços seguidos não passaram.** Pressione **Outro provedor** ou pare por aqui. Tentar mais vezes no mesmo lugar raramente ajuda.
- **Você não consegue verificar deste computador.** **Pedir a alguém que está lá** cria um link. A pessoa abre o link na cópia dela do aplicativo e manda a resposta.
- **Funcionou, mas depois parou.** Abra a mesma seção e verifique de novo. O aplicativo mostra qual dos dois servidores não responde.
- **Você desistiu.** Exclua os dois servidores nos sites de hospedagem para não continuar pagando.

Não deu certo? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
