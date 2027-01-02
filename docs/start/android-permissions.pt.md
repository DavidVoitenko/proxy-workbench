---
layout: guide
lang: pt
title: "De quais permissões o Workbench VPN precisa no Android?"
description: "Veja por que o Android pergunta sobre acesso à VPN, câmera, notificações e atualizações."
entrance: open
order: 2.1
---

# De quais permissões o Workbench VPN precisa no Android?

[English](android-permissions.md)

Seu celular avisa que o aplicativo pode monitorar o tráfego, e você precisa decidir se permite ou não.

1. Confira se o aviso apareceu depois de tocar em **Conectar** no [Workbench VPN](phone-android.pt.md). Cancele se você não iniciou uma conexão.
2. Decida em quem você confia para a conexão. O acesso à VPN permite que o aplicativo direcione o tráfego. Quem administra um servidor pode ver quais sites você acessa. [Quem vê o quê](is-it-safe.pt.md)
3. Compare os outros pedidos com a lista abaixo. Revise as permissões nas configurações do celular usando as [instruções do Android](https://support.google.com/android/answer/9431959).

## Para que servem as permissões

| Permissão | Finalidade |
| --- | --- |
| Internet e estado da rede | Conectar a servidores e perceber mudanças de rede. |
| Serviço em primeiro plano e tipo especial para VPN | Manter a conexão ativa quando você sai do aplicativo. |
| Notificações | Mostrar o estado da conexão e os controles da VPN. |
| Iniciar após reiniciar | Conferir o estado anterior da VPN e reconectar ou avisar que ela está desligada. |
| Câmera | Ler um código QR quando você pedir. Você também pode colar um link. |
| Biometria | Pedir ao sistema para confirmar sua identidade se você ativou o bloqueio do aplicativo. |
| Instalar pacotes e atualizar sem novo aviso | Entregar ao Android uma atualização verificada do próprio Workbench VPN. O Android pode instalá-la automaticamente quando permitido. |

Para deixar você escolher aplicativos, a VPN pergunta ao Android quais apps estão instalados. Os nomes ficam só no seu celular. A lista de permissões do [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) não inclui microfone, contatos, mensagens, localização nem acesso a todos os arquivos. Abrir um arquivo que você escolheu dá acesso apenas a esse arquivo. Veja [Privacidade](../privacy.md) para saber o que o aplicativo armazena e com o que se conecta.

## Se um aviso parecer estranho

Cancele e [confira de onde veio o aplicativo](phone-android.pt.md). Não dê permissões extras só porque alguém pediu em um chat. Para pedir ajuda, compartilhe só o texto do aviso, sem códigos nem dados pessoais.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
