---
layout: guide
lang: pt
title: "Proxy grátis que funciona no Telegram"
description: "Abra um proxy SOCKS5 ou MTProto verificado no Telegram, use uma ponte local no computador ou conecte-se a uma VPN."
entrance: open
order: 7.5
---

# Proxy grátis que funciona no Telegram

[English](free-telegram-proxy.md)

## Como abrir um proxy no Telegram

1. Acesse a página [Proxies grátis para o Telegram](https://proxyworkbench.com/telegram-proxy.pt.html). Confira o horário da verificação da lista.
2. Toque em **Abrir no Telegram** e confirme com **Conectar proxy** no app. Se o app não abrir, tente **Abrir pelo t.me**.
3. Para salvar opções de reserva, escolha **Adicionar um por vez**. Cada toque abre um dos três proxies mais rápidos disponíveis. Confirme no Telegram e volte à página para adicionar o próximo. Só um proxy fica ativo por vez.

O dono do proxy pode ver seu endereço IP e o horário da conexão. O Telegram criptografa as mensagens, por isso o dono do proxy não consegue ler o conteúdo. Nunca compartilhe seu código de login.

Se um proxy MTProto promover um canal, você verá esse canal na lista de conversas. O verificador não consegue saber isso antes do login. Você pode trocar de proxy ou desativá-lo.

## Se as mensagens pararem de chegar

Nas configurações de proxy do Telegram, escolha um endereço de reserva que você salvou. Ou volte à página, toque em **Próximo**, abra o novo endereço e confirme de novo. Se nenhum proxy responder, atualize a página para ver se há uma lista mais recente ou tente a ponte local descrita abaixo.

## Como desativar ou remover um proxy

No celular, abra **Configurações → Dados e Armazenamento → Configurações de Proxy**. No Telegram Desktop, abra **Configurações → Avançado → Tipo de conexão**.

Desative a opção **Usar proxy** ou escolha **Desativar proxy**. Para remover um endereço salvo, abra o menu dele e escolha **Excluir**. As configurações dos outros apps não mudam.

## Como verificamos a lista

Para cada proxy SOCKS5 ou MTProto, o programa no GitHub envia a solicitação inicial do Telegram duas vezes pelo proxy. O intervalo entre os envios é de pelo menos 10 segundos. A página mostra até 20 endereços e o maior dos dois tempos de resposta de cada um. Na sua rede, os resultados podem variar. A verificação termina antes do login, sem testar chamadas nem confirmar a identidade do servidor.

As listas públicas vêm de [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) e [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)).

## Ponte local no computador (sem servidor de terceiros)

É a melhor opção para trocar mensagens no computador sem passar o tráfego por servidores de desconhecidos.

1. Abra o Proxy Workbench e escolha **Internet**.
2. Abra **Todos os métodos e ajustes → Formas grátis: sem servidor, Telegram → Telegram**.
3. Pressione **Ativar para o Telegram** e depois **Abrir no Telegram**.
4. No Telegram, pressione **Conectar proxy** (`127.0.0.1`). Deixe o Proxy Workbench aberto enquanto conversa.

Veja o passo a passo e como desativar a ponte em [Como voltar a usar o Telegram](telegram.pt.md).

## Outras formas de encontrar proxies SOCKS5

Essas listas se baseiam em testes de acesso a páginas da web. Você ainda precisa testar o proxy no Telegram.

- **Na página de servidores**, abra [servers.pt.html](https://proxyworkbench.com/servers.pt.html#links-proxies) e copie `proxies/socks5.txt`. As verificações no GitHub atualizam o arquivo a cada 3 horas. Se o GitHub não abrir, use o link **espelho**. Cole um endereço nas configurações de proxy do Telegram.
- **No app de computador:** escolha **Teste → Mais configurações**, selecione **Página web do Telegram** em **Para que precisa do proxy?** e pressione **Procurar**. Pressione **Copiar** para obter a lista de endereços que funcionam, ou ative **Gateway** (`127.0.0.1:8899`) e pressione **Abrir no Telegram Desktop**. Veja [Encontre proxies gratuitos](find-free-proxies.pt.md) e [Um endereço para o meu programa](one-address.pt.md).
- **No celular Android:** no **Workbench VPN**, abra **Mais → Proxies gratuitos → Encontrar proxies**, filtre por **SOCKS5**, copie um endereço e cole nas configurações de proxy do Telegram.

## O que você precisa saber sobre proxies grátis para o Telegram

- **Chamadas de voz e vídeo:** a opção **Página web do Telegram** só testa o acesso à página pública. Ela não testa chamadas. A maioria dos proxies SOCKS5 grátis e o gateway local não aceitam tráfego UDP. Para fazer chamadas, conecte-se com um clique e ative [**Todo o computador**](whole-computer.pt.md) (ou use o **Workbench VPN** no Android com um servidor que aceite tráfego UDP).
- **Vida curta:** proxies grátis param de funcionar rápido. Faça um novo teste logo antes de usar o proxy.
- **Segurança:** desconhecidos controlam os proxies grátis. O Proxy Workbench nunca pede código de login nem senha do Telegram ([FAQ do Telegram](https://telegram.org/faq)). O próprio Telegram criptografa suas mensagens, como sempre.
- **Seus próprios proxies:** se você tem uma lista própria de SOCKS5 ou MTProto, veja [Transferir ajustes pessoais de SOCKS5 e MTProto](../gateway/telegram-profile.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
