---
layout: guide
lang: pt
title: "Conectar um iPhone: três maneiras"
description: "Use o sing-box, conecte-se ao seu próprio servidor IKEv2 ou configure o Wi-Fi de casa em um único perfil."
entrance: open
order: 3
---

# Conectar um iPhone: três maneiras

[English](phone-iphone.md)

No Proxy Workbench, abra **Celular e outros dispositivos → iPhone e Apple TV** para configurar um iPhone ou iPad. Para o sing-box, você só precisa de acesso à internet. Para transferir um perfil privado, conecte os dois aparelhos à mesma rede doméstica. Não é preciso ter conta paga do Apple Developer.

[sing-box · Perfil com opções](iphone-auto-switch.pt.md) · [Sem apps nem App Store](iphone-built-in-vpn.pt.md) · [Adicionar o Proxy Workbench à Tela de Início](iphone-home-screen.pt.md)

Sem computador? [Configure uma VPN grátis no iPhone sem computador](iphone-without-computer.pt.md). Não sabe qual opção serve? [Responda a três perguntas rápidas](iphone.pt.md).

**Primeiro, no computador:** abra o Proxy Workbench, escolha **Internet**, pressione **Todos os métodos e ajustes**, depois em **Conectar um celular, uma TV, um console ou um roteador** e **iPhone e Apple TV**. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | O que você precisa | Funciona fora de casa |
| --- | --- | --- |
| [sing-box](#1-com-servidores-gratuitos) | Um aplicativo gratuito | Sim, a lista é atualizada pela internet |
| [VPN integrada](iphone-built-in-vpn.pt.md) | Seu servidor IKEv2 | Sim |
| [Wi-Fi de casa](#2-sem-aplicativos-usando-este-wi-fi) | Um computador ligado | Não |
| [Com meu próprio proxy](#3-com-meu-próprio-proxy) | Um proxy comprado | Sim |

## 1. Com servidores gratuitos

Escolha o sing-box. Instale o [aplicativo gratuito](https://apps.apple.com/app/sing-box-mt/id6785326793), abra-o, toque em **Install Network Extension**, depois em **Allow**, e digite o código do iPhone. Em seguida, escolha **New Profile** → **Scan QR Code**, leia o código no computador e toque em **Create**. A atualização automática já vem ativada. Toque em ▶︎ para iniciar a VPN. O app Câmera do iPhone também lê esse código. Se o leitor não estiver disponível, [adicione o perfil pelo celular](iphone-auto-switch.pt.md). O [perfil troca de servidor automaticamente](iphone-auto-switch.pt.md) e é atualizado mesmo longe do computador.

Em um Mac com macOS 13 ou mais recente, instale o [sing-box para macOS](https://sing-box.sagernet.org/en/docs/clients/apple/). Pressione **Copiar link** no Proxy Workbench. Crie um perfil do tipo Remote no sing-box, cole o link, salve e ative a VPN. Você pode transferir o perfil para a [Apple TV](apple-tv.pt.md) a partir de um iPhone ou iPad.

Se você tem [seu próprio servidor IKEv2](iphone-built-in-vpn.pt.md), escolha **VPN integrada**. Depois de instalar o perfil, você pode se conectar sem computador nem aplicativo extra. [Configure um início rápido com o app Atalhos](iphone-auto-vpn.pt.md).

### Uma lista deste computador para outro aplicativo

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

### Instalar um perfil

1. Conecte o computador por um servidor para todos os sites. Use este método apenas na sua própria rede. Conecte o iPhone ou iPad à mesma rede Wi-Fi de casa. Escolha **Wi-Fi de casa** na janela.
2. Digite o nome exato da rede e a senha WPA2 ou WPA3. Pressione **Mostrar código QR**. O perfil inclui a senha. O Proxy Workbench não a salva no computador.
3. Use a câmera para abrir o código no Safari. Mantenha o código em segredo, pois ele dá acesso à senha. O link permite um único download em até cinco minutos. Se o Safari avisar sobre o certificado, compare o endereço e a impressão digital SHA-256 com os da tela do computador. Cancele se forem diferentes ou se você não conseguir conferir.
4. Permita o download. Em até oito minutos, acesse Ajustes → Perfil Baixado, confira o nome da rede e toque em Instalar. Nos ajustes de Wi-Fi, verifique se Configurar Proxy está em Automático. Abra um site no Safari. Para ver a lista de dispositivos no computador, feche e abra novamente **Celular e outros dispositivos**.

Quando o computador está desligado, os sites no Safari normalmente ficam carregando ou mostram um erro. Você pode marcar a opção para permitir acesso direto se o proxy falhar. Nesse caso, os sites podem ver seu endereço. Essa permissão continua no aparelho mesmo se você mudar a proteção no computador depois. Para cancelar essa permissão, instale um novo perfil com a opção desmarcada. Aplicativos que ignoram o proxy do sistema continuam acessando a internet diretamente. Use VPN para esses aplicativos.

Pressione **Cancelar download** para anular o link antes do download. Para desfazer a configuração depois da instalação, remova o perfil em Ajustes → Geral → VPN e Gerenciamento de Dispositivos. Talvez seja preciso conectar novamente ao Wi-Fi. **Parar de compartilhar com todos os dispositivos** no computador encerra o compartilhamento, mas mantém o perfil instalado. Se o computador ou o celular mudar de endereço, gere um novo código.

### Configurar manualmente com acesso direto se falhar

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
3. No iPhone, siga as etapas 2 a 7 da lista deste computador.

Depois disso, o celular funciona sem o computador. O código dá acesso ao seu proxy, então não o mostre a desconhecidos. Um link do [seu próprio servidor](i-have-a-key.pt.md) também pode ser enviado ao celular da mesma forma.

## Se não funcionar

- **A página não abre no celular.** Confira se ele está na mesma rede Wi-Fi. Uma rede de convidados muitas vezes impede que os aparelhos se comuniquem.
- **A App Store não tem o aplicativo.** A seleção depende do país da sua conta. No computador, pressione **Escolher outro aplicativo**.
- **O aplicativo pede dinheiro logo no início.** Confira se o nome do desenvolvedor é o mesmo que aparece na página: há cópias falsas. Alguns aplicativos legítimos também são pagos; nesse caso, escolha outro.
- **O celular está conectado, mas os sites não abrem.** Mostre o código de novo e envie uma lista atualizada, ou use a segunda opção.
- **Seu proxy não serve.** O computador explica o motivo. Pressione **Escolher outro aplicativo**.
- **Você não tem computador.** Use o [guia para configurar uma VPN grátis sem computador](iphone-without-computer.pt.md). Para a terceira opção com seu próprio proxy, o computador de alguém próximo basta uma vez.

Esses aplicativos são feitos por outras pessoas, e este projeto não os controla.

Veja também: [DNS criptografado em um arquivo e proxy no Wi-Fi](iphone-dns-proxy.pt.md) · [cinco apps grátis sem computador](iphone-apps.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
