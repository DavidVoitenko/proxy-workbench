---
layout: guide
lang: pt
title: "VPN para iPhone que troca de servidor automaticamente"
description: "Adicione um perfil uma única vez a um app grátis. Depois, o app atualiza a lista e muda sozinho para um servidor que esteja funcionando."
entrance: open
order: 14.05
---

# VPN para iPhone que troca de servidor automaticamente

[English](iphone-auto-switch.md)

Um servidor grátis pode parar de responder a qualquer momento. Nosso perfil oferece até 48 servidores verificados. O app testa os servidores e muda para um que esteja funcionando. O perfil é atualizado automaticamente.

## A partir de um computador

Abra **Celular e outros dispositivos → iPhone e Apple TV → VPN com troca automática de servidor**. Instale o app grátis sing-box no iPhone ou iPad. Abra o app e toque em **Install Network Extension** na primeira vez. Depois, escolha **New Profile → Scan QR Code**. [Escaneie o código no iPhone ou iPad](phone-iphone.pt.md), salve o perfil e, se quiser, [passe o perfil para a Apple TV](apple-tv.pt.md). No Mac, pressione **Copiar link** e cole em um perfil do tipo Remote. Depois da configuração, o computador pode ficar desligado.

## Como configurar

Abra a [página da VPN para iPhone](https://proxyworkbench.com/iphone.pt.html) no Safari.

1. Toque em **Instalar sing-box pela App Store**. Se já tiver o app, vá para o próximo passo.
2. Mantenha **Todos os países** ou toque em **Escolher país**. Toque em **Adicionar ao sing-box**, depois em **Abrir** e confirme a importação. No sing-box, toque em **Import** e depois em **Create**.
3. Na primeira vez, toque em **Install Network Extension** no sing-box, depois em **Permitir**, e digite o código do iPhone. Selecione o novo perfil e toque em ▶︎. Na página de configuração, toque em **Verificar VPN**.

Quer escolher um país para sites específicos ou bloquear anúncios? No passo 2, mantenha **Todos os países** e marque **Perfil com opções**. A opção vem desativada. A página verifica a lista no GitHub. Se o perfil não estiver lá, o perfil padrão continua selecionado. Desmarque a opção para voltar ao perfil padrão.

Você também pode escolher Karing, Hiddify ou Clash Mi. O botão mostra o nome do app. O perfil com opções está disponível para sing-box e Clash Mi.

## Como mudar os ajustes no mesmo perfil

No sing-box 1.14, abra **Groups**. No Clash Mi, abra os grupos de proxies. O perfil padrão no endereço antigo continua igual. Se você escolher o perfil com opções, o app verifica mais servidores e usa a VPN para baixar do GitHub uma lista de endereços de anúncios. Se a lista estiver indisponível, a primeira tentativa de conexão pode falhar.

- **País**. A opção inicial é **Mais rápido**. Cada bandeira representa pelo menos dois servidores naquele país. O app escolhe um deles. Os nomes dos países agora aparecem no idioma do perfil. Se uma atualização substituir o código antigo por **Mais rápido**, escolha o país pelo nome. Os grupos de sites podem voltar para **Como os outros**.
- **Sites**. Há grupos separados para YouTube, Instagram e Facebook, TikTok, X, Telegram, ChatGPT e outras IA, filmes e vídeos, música e jogos. Escolha um país ou volte para **Como os outros**.
- **Anúncios e rastreamento**. A opção inicial é **Mostrar**. Escolha **Bloquear** para impedir conexões com os endereços da lista. Anúncios incorporados aos vídeos ainda podem aparecer.
- **Bancos e lojas**. A opção inicial é **Por VPN**. Se escolher **Direto** aqui ou em um grupo de sites, esses sites verão seu endereço IP. As listas só incluem nomes de domínio conhecidos. Os demais endereços e os apps que se conectam por IP continuam usando a VPN.
- **Dupla proteção**. Vem desativada. Abra **Mode** na tela principal do sing-box ou o grupo **Dupla proteção** no Clash Mi. Quando você ativa a opção, as novas conexões passam por dois servidores em países diferentes. A escolha de país e as exceções de acesso direto ficam suspensas. No sing-box, o bloqueio de anúncios também fica suspenso. Os sites só voltam a carregar quando há um par de servidores disponível. Procuramos indícios de que os servidores tenham o mesmo dono, mas não conseguimos confirmar a quem pertence cada um.

Depois de mudar de modo, encerre as conexões abertas e abra o site de novo. Para restaurar os ajustes iniciais, desative a dupla proteção e escolha a primeira opção de cada grupo. Para interromper as verificações extras e o download da lista, volte ao perfil padrão.

## Como ativar a VPN automaticamente

No sing-box, abra **Settings** → **On Demand Rules** e escolha **Always On**. O iPhone vai reativar a VPN ao sair do repouso e ao trocar de rede. Veja [como iniciar a VPN automaticamente](iphone-auto-vpn.pt.md).

## É bom saber

- Se o servidor cair com a VPN ativa, os sites só voltam a carregar quando a conexão é restabelecida. A exceção são os sites para os quais você escolheu **Direto**.
- A impressora e a TV da sua rede Wi-Fi continuam acessíveis.
- Desconhecidos administram os servidores e veem quais sites você acessa. Não digite senhas nem acesse seu banco por esses servidores. Os apps são de outros desenvolvedores.

## Se não funcionar

- **Mesmo país?** O servidor pode estar no seu país. Confira o perfil e o botão da VPN no sing-box. Escolha outro país e toque em **Verificar VPN** novamente.
- **Sem internet?** Conecte-se ao Wi-Fi ou ative os dados celulares e toque em **Verificar VPN**.
- **A lista tem mais de um dia?** Toque em **Atualizar lista** e atualize o perfil no sing-box.
- **Nada abriu ao tocar no botão.** Primeiro instale o app e depois toque de novo.
- **A página não carrega a lista.** No fim da página, abra a seção **O botão não funcionou?** e copie o endereço do perfil para o app.
- **Os servidores antigos continuam no app.** Abra o perfil no sing-box e ative **Auto Update**.

Estes endereços servem apenas para o perfil comum com todos os países. Para usar um só país ou o perfil com opções, faça a escolha antes de copiar o link na página de configuração.

O endereço do perfil para sing-box, Karing e Hiddify é `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`. Para o Clash Mi, é `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Veja também [VPN no iPhone sem computador](iphone-without-computer.pt.md) · [apps grátis para iPhone](iphone-apps.pt.md).

Para parar, desative a VPN no sing-box. Se ela voltar a conectar, desative **Conectar sob Demanda** nos ajustes da VPN.

[Adicionar o Proxy Workbench à Tela de Início](iphone-home-screen.pt.md) · [Sem apps nem App Store](iphone-built-in-vpn.pt.md) · [Telegram](iphone-telegram.pt.md)

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
