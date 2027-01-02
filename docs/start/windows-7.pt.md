---
layout: guide
lang: pt
title: "Windows 7: compartilhe a VPN de um computador mais novo"
description: "Direcione o tráfego do navegador de um PC com Windows 7 pelo Proxy Workbench rodando em um computador mais novo em casa."
entrance: open
order: 40
---

# Windows 7: compartilhe a VPN de um computador mais novo

[English](windows-7.md)

O Proxy Workbench não funciona no Windows 7, então um computador mais antigo com Windows 7 pode usar a VPN de um computador mais novo na mesma rede doméstica.

1. Em um computador mais novo com Windows, macOS ou Linux na mesma rede doméstica, abra o Proxy Workbench, vá para **Internet** e pressione **Conectar**.
2. Abra **Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador → TV e console → Console ou TV com configuração de proxy** e pressione **Mostrar endereço e porta**. Anote o **Endereço** e a **Porta** (geralmente `8888`, `8080` ou `3128`).
3. Conecte o PC com Windows 7 ao mesmo roteador doméstico (Wi-Fi ou cabo, nunca em rede de visitantes).
4. No Windows 7, abra **Painel de Controle → Rede e Internet → Opções da Internet → Conexões → Configurações da LAN**.
5. Marque **Usar um servidor proxy para a rede local**, digite o **Endereço** e a **Porta** do computador mais novo, marque **Ignorar servidor proxy para endereços locais** e clique em **OK** duas vezes.
6. Abra uma página no Windows 7 (ela pode falhar na primeira vez), pressione **Sim, permitir** no computador mais novo e recarregue a página.

A [Microsoft encerrou as atualizações de segurança do Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) em janeiro de 2020. Não use o Windows 7 para banco online, senhas de e-mail ou contas importantes, e não envie logins por servidores gratuitos de desconhecidos ([É seguro?](is-it-safe.pt.md)).

Alguns programas ignoram os ajustes de proxy da LAN do Windows. No Firefox, selecione **Usar as configurações de proxy do sistema** ou digite o mesmo endereço e porta. Quando o computador mais novo for desligado ou o compartilhamento parar, desmarque **Usar um servidor proxy para a rede local** no Windows 7 para ele voltar a acessar a internet.

## Se não funcionou

- **O computador mais novo não pede permissão.** Confirme que os dois PCs estão na mesma rede (não na de visitantes). Se o firewall do PC mais novo perguntar sobre conexões de entrada, permita-as.
- **Funcionou e parou depois de reiniciar.** O roteador pode ter dado um novo endereço ao computador mais novo. Confira a página e atualize o endereço no Windows 7.
- **Sem internet depois de parar.** Desmarque **Usar um servidor proxy para a rede local** em **Configurações da LAN** no Windows 7.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
