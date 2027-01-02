---
layout: guide
lang: pt
title: "VPN grátis para Linux sem cadastro"
description: "Inicie o AppImage sem FUSE, instale com pipx, mostre um ícone na bandeja no Wayland e restaure os ajustes de proxy no GNOME e no KDE Plasma."
entrance: open
order: 64
---

# VPN grátis para Linux sem cadastro

[English](free-vpn-linux.md)

Você pode usar o Proxy Workbench sem conta e sem instalação. No Ubuntu, Debian, Fedora, Arch Linux, Linux Mint e openSUSE, comece pelo AppImage. Basta um navegador para abrir a interface.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

## Iniciar o AppImage sem FUSE

1. Escolha o arquivo para o seu processador na [página de download](https://proxyworkbench.com/download.pt.html). Execute `uname -m` para conferir. Escolha x86_64 para `x86_64` ou ARM64 para `aarch64`.
2. Salve em uma pasta sua onde você possa gravar arquivos. Os exemplos usam o nome `Workbench.AppImage`. Compare o resultado de `sha256sum Workbench.AppImage` com a soma de verificação publicada para o seu download.
3. Abra um terminal nessa pasta e execute estes comandos com o seu usuário comum.

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

O primeiro comando só é necessário uma vez. O segundo descompacta o programa para esta execução. Se o FUSE estiver disponível, você pode abrir o arquivo diretamente. Seus dados ficam ao lado dele em `Workbench.AppImage.profile`. Mantenha os dois nomes ao mover o par.

Prefere instalar? Tente o [instalador com um comando](connect.pt.md#one-command). Para Python 3.11 ou mais recente com pipx, execute `pipx install proxy-workbench` e depois `proxy-workbench`.

## Conectar e restaurar os ajustes

1. No **GNOME**, abra o app normalmente. Use uma conta comum com permissão para alterar os ajustes do GNOME. O AppImage precisa dos comandos `gsettings` e `gdbus`.
2. No **KDE Plasma**, o proxy do sistema começa desligado. Para ativá-lo, feche o app por completo e inicie com o comando abaixo. Com pipx, use `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench`.

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. Abra **Internet** e pressione **Conectar**. Leia o aviso. Para usar apenas seus próprios servidores, escolha **Só sem servidores de outros**. Quem mantém servidores grátis pode ver os destinos e os dados sem criptografia. [Leia sobre os riscos](is-it-safe.pt.md).
4. **Desconectar** restaura os ajustes anteriores. No KDE, omita `PROXY_WORKBENCH_SYSTEM_PROXY=1` na próxima vez que abrir o app para deixar essa opção desligada.

O proxy do sistema afeta apenas apps que seguem os ajustes de HTTP e HTTPS do ambiente gráfico. As exceções de sites continuam valendo. Outros apps e pedidos de DNS ainda podem sair direto. O KDE precisa da pasta `~/.config` padrão, sem proxy já configurado nem política de administrador. Reinicie qualquer app que ainda use o endereço antigo.

Depois de uma falha inesperada, um processo separado tenta restaurar seus ajustes. Se um aviso continuar aparecendo, abra a mesma cópia na mesma conta. Para uma conexão feita pelo **Gateway**, selecione **Verificar recuperação** se aparecer e depois **Restaurar configurações anteriores**. O app preserva edições manuais. Confira-as nos ajustes de rede do ambiente gráfico.

## Todo o computador e suspensão

Para ferramentas de terminal e apps com ajustes próprios, abra **Internet → Todos os métodos e ajustes → [Todo o computador](whole-computer.pt.md)** e aprove o pedido do sistema. Você precisa do `pkexec` e de um diálogo do polkit. Execute o app de desktop com o seu usuário comum. Se houver outra VPN instalada, confira o estado dela antes de trocar.

Confira a conexão depois de sair da suspensão ou trocar de Wi-Fi. Para proteção durante quedas, ative antes **Ficar offline se a conexão cair**. Em um servidor sem tela, comece pelo [teste de cinco minutos](linux-whole-system.pt.md). Para um arquivo WireGuard, veja [WireGuard no Linux com janela](wireguard-linux-window.pt.md).

## Enviar só um app pela VPN

Nos ajustes de rotas, escolha **Programas → Só estes programas pela VPN**, adicione o arquivo do programa e ative **Todo o computador**. No terminal, passe `--device --only-app /path/to/program`. Outros apps e os pedidos de DNS deles saem direto. [Leia sobre como escolher apps](whole-computer.pt.md#só-alguns-programas).

## Ícone na bandeja no Wayland

Se você quiser o ícone, instale com `pipx install --system-site-packages 'proxy-workbench[tray]'`. Isso permite que o app use bibliotecas Python do sistema. Você precisa de GTK 3, PyGObject, AppIndicator e de um painel com suporte a StatusNotifier. Em **Como funciona**, marque **Mostrar ícone na bandeja do sistema** e pressione **Aplicar**. Sem painel, reabra a interface usando o mesmo arquivo ou comando.

## Atualizar ou desinstalar

- Antes de atualizar, desconecte e feche o app. Faça backup do AppImage e da pasta `.profile` juntos. Para atualizar em uma pasta separada, use os [comandos que conferem as duas cópias](../program/portable.md#manage-a-linux-appimage-without-a-python-installation). Para uma instalação padrão com pipx, execute `pipx upgrade proxy-workbench`.
- Antes de desinstalar, [restaure as configurações do computador](remove-the-app.pt.md). Depois exclua o AppImage ou execute `pipx uninstall proxy-workbench`. Se você usou o instalador com um comando, execute `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`. Você pode manter os dados separadamente.

## Se não funcionou

- **O AppImage não abre.** Confira o espaço livre e a permissão para executar arquivos tanto na pasta do app quanto na pasta temporária. Para uma verificação offline, execute `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0`.
- **Só os nomes de sites falham.** Confira qual serviço cuida do DNS. Use `resolvectl status` para systemd-resolved ou `nmcli device show` para NetworkManager. Esses comandos só mostram o estado. Mantenha a saída completa privada.
- **Servidores grátis caem com frequência.** Para uso regular, você pode conectar [seu próprio servidor](own-server.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
