---
layout: guide
lang: pt
title: "Conectar um iPhone: três maneiras"
description: "Com servidores gratuitos pelo computador, sem aplicativo no mesmo Wi-Fi ou com seu próprio proxy."
entrance: open
order: 3
---

# Conectar um iPhone: três maneiras

[English](phone-iphone.md)

**Celular e outros dispositivos → iPhone e Apple TV → VPN com troca automática de servidor**

Instale o aplicativo gratuito sing-box no iPhone ou iPad. Escolha “Novo perfil” → “Escanear código QR”. Salve o perfil e permita a conexão VPN. Funciona sem este computador. A lista é atualizada automaticamente. Os responsáveis pelos servidores públicos podem ver quais sites você acessa.

[sing-box · Perfil com opções](iphone-auto-switch.pt.md) · [Sem aplicações nem App Store](iphone-built-in-vpn.pt.md) · [Adicionar o Proxy Workbench à Tela de Início](iphone-home-screen.pt.md)

Sem computador? [Configure uma VPN grátis no iPhone sem computador](iphone-without-computer.pt.md). Não sabe qual opção serve? [Responda a três perguntas rápidas](iphone.pt.md).

**Primeiro, no computador:** abra o Proxy Workbench, escolha **Internet**, pressione **Todos os métodos e ajustes**, depois em **Conectar um celular, uma TV, um console ou um roteador** e **iPhone e Apple TV**. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | O que você precisa | Funciona fora de casa |
| --- | --- | --- |
| [1. Com servidores gratuitos](#1-com-servidores-gratuitos) | Nada próprio | Sim, enquanto os servidores da lista funcionarem |
| [2. Sem aplicativos, usando este Wi-Fi](#2-sem-aplicativos-usando-este-wi-fi) | Um computador ligado | Não |
| [3. Com meu próprio proxy](#3-com-meu-próprio-proxy) | Um proxy comprado | Sim |

## 1. Com servidores gratuitos

1. No computador, escolha **Com servidores grátis** e pressione **Encontrar servidores e mostrar o código**. O computador procura servidores gratuitos, verifica se funcionam e mostra um código.
2. Aponte a câmera do iPhone para o código e abra a página. O Safari avisa que a conexão não é privada. Isso é esperado, pois a página está no seu computador: toque em **Mostrar detalhes** e depois em **visitar este site**.
3. A página preenche os dados sozinha. Só se ela pedir um código, digite o que aparece no computador e toque em **Receber**.
4. Toque em **Instalar** ao lado do nome do aplicativo e baixe-o na App Store.
5. Volte à página e toque em **Adicionar ao** ao lado do mesmo nome.
6. Ative a conexão nesse aplicativo. O iPhone pergunta sobre a configuração de VPN. Toque em **Permitir**.
7. Abra o site que não abria antes.

<img src="../assets/screenshots/open/phone-qr.webp" alt="O computador mostra um código para o iPhone" width="440">

A lista no celular se atualiza enquanto o computador está ligado e os dois aparelhos usam a mesma rede Wi-Fi. Fora de casa, o celular mantém a última lista; os servidores gratuitos podem parar de funcionar rapidamente.

Esses servidores são mantidos por desconhecidos, que podem ver quais sites você acessa. Não digite senhas nem acesse o banco por eles.

## 2. Sem aplicativos, usando este Wi-Fi

**Wi-Fi de casa**

Para iPhone e iPad nesta rede. Mantenha o computador ligado e use um servidor para acessar todos os sites. O perfil configura o Wi-Fi e o proxy. A senha fica no perfil do dispositivo. Sem este computador, as páginas no Safari ficam carregando ou mostram um erro. Aplicativos que ignoram o proxy podem se conectar diretamente. O compartilhamento continua ativo até você desativá-lo.

**Mostrar código QR** · Um único download na rede de casa em até 5 minutos. Não mostre o código a outras pessoas. Abra o link do código no Safari na mesma rede. Se aparecer um aviso, compare o endereço e a impressão digital do certificado. Permita o download. Em até 8 minutos, acesse Ajustes → Perfil Baixado → Instalar.

**Parar de compartilhar com todos os dispositivos** · Compartilhamento desativado. Remova o perfil de Wi-Fi nos ajustes do dispositivo para restaurar o acesso anterior.

### Outras opções com este computador

1. No computador, pressione **Conectar** e espere aparecer **Você está conectado**.
2. Escolha **Sem aplicativos, por este Wi‑Fi**. Um código aparecerá.
3. Leia o código com o iPhone e toque em **Copiar endereço** na página.
4. No iPhone, abra **Ajustes → Wi-Fi** e toque no “i” ao lado da sua rede.
5. No fim da página, abra **Configurar Proxy**, escolha **Automático**, cole o endereço no campo **URL** e toque em **Salvar**.
6. Volte à página e toque em **Verificar**.

Isso funciona no Safari e na maioria dos aplicativos. Chamadas, jogos, e-mail e alguns mensageiros não passam pelo computador. A mesma página tem um botão próprio para o Telegram. Isso funciona até você desligar o compartilhamento no computador, em até oito dispositivos ao mesmo tempo: pressione **Mais um celular** para adicionar o próximo. Se o computador estiver desligado ou ficar sem conexão por cerca de um minuto e meio, o iPhone não avisa: ele acessa a internet diretamente, e os sites veem seu endereço real. Quando a conexão voltar, o mesmo endereço funcionará novamente. Você só precisa de um código novo e de um endereço novo se o roteador tiver dado outro ao computador.

**Quando terminar,** escolha **Desligado** no mesmo lugar. Caso contrário, quando o computador estiver desligado, os sites vão abrir devagar, não vão abrir ou vão abrir direto e mostrar seu endereço.

## 3. Com meu próprio proxy

1. No computador, [adicione seu proxy](own-proxy.pt.md) e conecte.
2. Pressione **Todos os métodos e ajustes**, depois em **Conectar um celular, uma TV, um console ou um roteador**, **iPhone e Apple TV** e **Com o meu servidor**. Um código aparecerá.
3. No iPhone, siga as etapas 2 a 7 da primeira opção.

Depois disso, o celular funciona sem o computador. O código dá acesso ao seu proxy, então não o mostre a desconhecidos. Um link do [seu próprio servidor](i-have-a-key.pt.md) também pode ser enviado ao celular da mesma forma.

## Se não funcionar

- **A página não abre no celular.** Confira se ele está na mesma rede Wi-Fi. Uma rede de convidados muitas vezes impede que os aparelhos se comuniquem.
- **A App Store não tem o aplicativo.** A seleção depende do país da sua conta. No computador, pressione **Escolher outro aplicativo**.
- **O aplicativo pede dinheiro logo no início.** Confira se o nome do desenvolvedor é o mesmo que aparece na página: há cópias falsas. Alguns aplicativos legítimos também são pagos; nesse caso, escolha outro.
- **O celular está conectado, mas os sites não abrem.** Mostre o código de novo e envie uma lista atualizada, ou use a segunda opção.
- **Seu proxy não serve.** O computador explica o motivo. Pressione **Escolher outro aplicativo**.
- **Você não tem computador.** Use o [guia para configurar uma VPN grátis sem computador](iphone-without-computer.pt.md). Para a terceira opção com seu próprio proxy, o computador de alguém próximo basta uma vez.

Esses aplicativos são feitos por outras pessoas, e o projeto não é responsável por eles.

Veja também: [DNS criptografado em um arquivo e proxy no Wi-Fi](iphone-dns-proxy.pt.md) · [cinco apps grátis sem computador](iphone-apps.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
