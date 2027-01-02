---
layout: guide
lang: pt
title: "VPN grátis para Windows sem cadastro"
description: "Instale o Proxy Workbench no Windows 10 ou 11 sem conta nem anúncios, confira o arquivo e conecte com um botão."
entrance: open
order: 61
---

# VPN grátis para Windows sem cadastro

[English](free-vpn-windows.md)

O Proxy Workbench é uma VPN grátis e de código aberto para Windows 10 e 11 (64 bits), sem conta, sem anúncios e sem documentos. Pressione **Conectar** e o app procura um servidor ou proxy funcionando, mantendo os ajustes do navegador fáceis de restaurar.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

## Como conectar no Windows

1. Abra **Configurações → Sistema → Sobre → Tipo de sistema**. Na [página de download](https://proxyworkbench.com/download.pt.html), escolha um arquivo com `windows-x64` para processador x64. Para ARM, escolha `windows-arm64` se a versão incluir esse arquivo. O Windows 11 em ARM também consegue rodar a versão x64 por emulação; o Windows 10 em ARM não.
2. [Confira o SHA-256](../program/download-warnings.md) exatamente desse arquivo. Execute o instalador terminado em `setup.exe` na sua própria conta e mantenha a pasta sugerida. A instalação não precisa de permissão de administrador. Você também pode [instalar com um comando](connect.pt.md#one-command) no PowerShell (`irm https://proxyworkbench.com/install.ps1 | iex`).
3. Abra o Proxy Workbench, escolha **Internet** à esquerda e pressione **Conectar**.
4. Leia o aviso inicial sobre servidores grátis: desconhecidos mantêm esses servidores e veem quais sites você abre. Pressione **Entendi, conectar**, ou **Só sem servidores de outros** para pulá-los.
5. Espere aparecer **Você está conectado** ou **Ativado, sem servidor**. Para apps fora do navegador, ative [**Todo o computador**](whole-computer.pt.md). Pressione **Desconectar** ao terminar.

Servidores grátis pertencem a desconhecidos: bons para páginas públicas e vídeos, não para senhas, banco nem documentos de trabalho ([É seguro?](is-it-safe.pt.md)). O código-fonte é aberto sob AGPL-3.0-only.

## Por que o Windows SmartScreen avisa sobre o instalador?

O SmartScreen pode mostrar “Editor desconhecido” para um programa sem assinatura. Se a soma de verificação bater, você confiar na fonte e o único aviso for sobre editor desconhecido, escolha **Mais informações → Executar assim mesmo**. Se o antivírus apontar uma ameaça, pare e [confira o aviso](../program/download-warnings.md). Mantenha a proteção ativada.

## Como rodar o ZIP sem instalar

Escolha **Extrair tudo** e abra `proxy-workbench-gui.exe` na pasta extraída. Mantenha todos os arquivos juntos, incluindo o arquivo do Mihomo. Se você abrir o programa dentro do ZIP, ele pede para extrair os arquivos primeiro. Por padrão, o ZIP e o app instalado usam os mesmos dados do usuário atual do Windows em `%LOCALAPPDATA%\proxy-workbench`. Outra pessoa pode entrar na própria conta do Windows para ter um perfil separado.

Quer guardar os dados ao lado do programa? Antes de abrir pela primeira vez, extraia o ZIP para uma pasta local privada fora do OneDrive. Abra o PowerShell nessa pasta e execute `.\proxy-workbench-cli.exe --portable`. A pasta passa a guardar também as suas configurações — mantenha-a privada. Se o OneDrive deixar os arquivos só online, baixe o ZIP inteiro e extraia de novo em uma pasta local vazia.

## Como atualizar ou desinstalar

Fechar a aba do navegador deixa o app rodando. Salve seu trabalho e pressione **Desconectar** antes de atualizar. Se o instalador pedir para fechar o app, **Sim** continua a atualização e **Não** deixa o app rodando. Você também pode escolher **Iniciar → Quit Proxy Workbench**. Espere qualquer comando em terminais abertos terminar.

Ao desinstalar em **Configurações → Aplicativos**, escolha **Não** quando perguntar se quer apagar os dados caso queira manter seus servidores e configurações. Para apagá-los também, primeiro [restaure as configurações do computador e apague seus dados](remove-the-app.pt.md). Na cópia em ZIP, depois disso você pode apagar a pasta extraída.

## Funciona no Windows 7 ou com o Smart App Control?

Um PC antigo com Windows 7 pode usar a conexão compartilhada de um computador mais novo na mesma rede de casa ([guia do Windows 7](windows-7.pt.md)). Se o Smart App Control bloquear o app sem assinatura, mantenha a proteção ativada e use outro computador ou um [celular Android](phone-android.pt.md).

## Posso direcionar só um programa do Windows pela VPN?

Sim. Em **Todos os métodos e ajustes → Escolher quais sites usam a conexão → Programas**, escolha **Só estes programas pela VPN**, adicione o programa e ative **Computador inteiro, todos os programas (VPN)** ([detalhes](one-program.pt.md)).

## Se não funcionou

- **O antivírus apaga um arquivo que começa com `mihomo-`.** Confira [o nome do arquivo e o aviso](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Mantenha o antivírus ativado.
- **Só o navegador usa a VPN.** Ative [**Todo o computador**](whole-computer.pt.md) e confirme a janela de permissão do Windows.
- **Depois da suspensão ou de trocar o Wi-Fi.** Espere a rede conectar e confira o status em **Internet**. Se a rede pedir login, siga as instruções do app. Mantenha o bloqueio sem VPN ativado enquanto investiga.
- **Sem internet após uma falha ou queda de energia.** Quando você sai da conta, reinicia ou desliga o computador, o app volta o proxy anterior sozinho. Depois de uma falha ou queda de energia, abra de novo a mesma cópia na mesma conta do Windows: o app vai tentar restaurar o proxy anterior da sua conexão. Se aparecer um aviso de recuperação, escolha **Verificar recuperação** e confira os ajustes antes de pressionar **Restaurar configurações anteriores**. Se outro programa mudou o proxy, abra [Corrigir a internet após uma VPN](fix-internet.pt.md) e pressione **Verificar** (isso não altera nada). Não tem mais o app? No Windows, abra **Configurações → Rede e internet → Proxy → Usar um servidor proxy**. Se o endereço for `127.0.0.1`, desligue o proxy.
- **O app não inicia com o Windows.** Ative [iniciar ao entrar no Windows](../program/windows-login.md) no app de novo, mesmo que você tenha desativado no Gerenciador de Tarefas.
- **Proxy do trabalho e IPv6.** Mantenha as configurações da empresa e o IPv6 como estão. Se uma política ou script de configuração controlar o proxy, pergunte ao administrador como usar uma VPN nessa rede.
- **Sites abrem no Windows, mas falham no WSL 2.** No Windows 11 compilação 22621 ou mais nova, você pode [aplicar os ajustes do WSL 2](fix-internet.pt.md#4-wsl-2-e-docker) separadamente e reverter com **Desfazer**. Salve seu trabalho e reinicie o WSL depois de qualquer mudança.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
