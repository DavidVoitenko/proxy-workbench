---
layout: guide
lang: pt
title: "Configure seu próprio servidor"
description: "Alugue um servidor pequeno e o aplicativo o transforma em uma VPN só sua."
entrance: expert
order: 31
---

# Configure seu próprio servidor

[English](own-server.md)

Para quem entende do assunto. Você aluga um servidor pequeno em outro país e o aplicativo configura tudo. Só você usa esse servidor, e a velocidade fica toda para você.

> **Este processo é mais difícil que os outros guias.** Você vai digitar dois comandos e pagar a uma empresa de hospedagem — isto é, uma empresa que aluga servidores. Nunca abriu um terminal? Peça ajuda a alguém que possa sentar ao seu lado.

**O botão de que você precisa: Configurar o servidor**

## Primeiro, alugue o servidor

1. Abra o Terminal no Mac ou o PowerShell no Windows. Digite `ssh-keygen -t ed25519` e pressione Enter até o programa parar de perguntar. Isso cria um arquivo que permite acessar o servidor sem senha. Se o programa perguntar se você quer substituir o arquivo, digite `n`: você já tem um.
2. Digite `cat ~/.ssh/id_ed25519.pub`. Vai aparecer uma linha que começa com `ssh-ed25519`. Copie-a.
3. Peça o menor servidor no exterior com **Debian** ou **Ubuntu**. Confira o preço mensal e pague por mês, não por ano. Cole a linha no campo de chave SSH do pedido.

## Depois, deixe o aplicativo configurar tudo

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes**, depois **Para quem entende do assunto** e **Configurar meu próprio servidor**.
3. Cole o endereço do servidor novo em **Endereço do servidor**. Em **Arquivo da chave SSH neste computador**, digite `~/.ssh/id_ed25519`.
4. Em **Site de disfarce**, digite o endereço de um site grande do exterior que abra para você. As outras pessoas vão ver esse site no lugar do seu servidor.
5. Pressione **Ver o que vai mudar**. Compare a impressão digital com a do site de hospedagem. Se forem diferentes, pare.
6. Pressione **Configurar o servidor** e espere aparecer **Concluído**.
7. Pressione **Conectar**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Lista de alterações no servidor e a impressão digital -->

**É bom saber.** A empresa de hospedagem sabe quem paga, e o endereço pode ser bloqueado depois. O arquivo `id_ed25519` dá acesso ao servidor: nunca o envie a ninguém.

## Três entradas em um único servidor

Escolha esta instalação em vez do botão acima se você quiser entradas extras para um computador e um celular Android. Um único endereço oferece VLESS Reality com troca de chaves ML-KEM-768 e X25519, Hysteria 2 com ofuscação Salamander e AmneziaWG. Trocar de entrada não ajuda se o endereço inteiro estiver bloqueado.

No seu computador, abra a pasta do código-fonte do Proxy Workbench. Você precisa de Python 3.11 ou mais recente com os pacotes de `requirements.txt`, OpenSSH e a versão do Go indicada em `native/android-vpn/engine/go.mod`. O Go só é necessário durante a instalação. O servidor precisa ter Debian ou Ubuntu, processador x86-64 ou ARM64, Python 3, systemd e nftables ou iptables.

Na janela da versão 4.6, abra **Configurar meu próprio servidor**. Em **Método de instalação**, selecione **Servidor próprio com três formas de conexão**. Se o Go ou os arquivos de código-fonte não estiverem disponíveis, selecione **Usar a instalação padrão**.

1. Preencha os campos como acima. Pressione **Ver o que vai mudar**. Com a VPN desconectada, o aplicativo verifica o site de disfarce diretamente e solicita a chave do servidor se você deixou o campo em branco.
2. Confira as portas, os programas e a impressão digital SSH. Se a impressão digital for igual à do painel de hospedagem, confirme as alterações e pressione **Configurar as três formas de conexão**. O aplicativo espera sua confirmação antes de entrar no servidor.
3. Para o computador, pressione **Copiar as três chaves** e cole a linha no campo de chave. No celular, leia o código QR correspondente. Pressione **Ocultar chaves**. Os dois conjuntos continuam na pasta mostrada na tela.

### Pelo terminal

Substitua `SERVER` pelo endereço do servidor e `COVER` pelo nome de um site de disfarce sem `https://`. Execute este comando no seu computador.

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. Compare a impressão digital SSH com a do painel de hospedagem. Se for igual, digite `yes`. Os valores padrão são `root`, porta 22 e `~/.ssh/id_ed25519`. Para alterá-los, adicione `--user ubuntu`, `--ssh-port 2222` ou `--identity PATH` com seus valores a cada comando. O usuário precisa ter acesso de administrador sem pedir senha.
2. Confira as alterações. As portas padrão são 443 para TCP e UDP e 51820 para UDP. Para escolher outras, use `--port` e `--awg-port`. O programa ajusta o firewall do servidor. Se a sua hospedagem tiver um firewall separado, abra as mesmas portas lá também. Digite `yes` para instalar. O computador baixa os módulos do Go que faltarem, e o servidor baixa o Mihomo do GitHub. Os dois serviços funcionam com uma conta separada chamada `pwb-strong`.
3. Abra a pasta mostrada. Cole a linha inteira de `computer.txt` no campo de chave em **Internet**. Para troca automática, selecione **O primeiro que funcionar, na ordem**. No Android, abra o leitor de QR do Workbench VPN e leia `phone.svg` na tela do computador. Confira se há três entradas e mantenha a seleção automática ativada. Se a sua lista já tiver outros servidores, o aplicativo também pode escolhê-los.
4. Cada aparelho recebe um conjunto próprio. Os arquivos `.txt` e `.svg` dão o mesmo acesso. Trate-os como senhas e não os deixe em pastas compartilhadas.

### Trocar portas, site de disfarce e chaves

Escolha duas novas portas livres e substitua `NEW-COVER` por outro nome de site.

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

As entradas anteriores continuam abertas. Adicione os novos conjuntos nos dois aparelhos e teste cada nova entrada. As chaves antigas continuam valendo até você desativá-las. Depois, escolha um dos comandos:

- Para desativar as entradas antigas e manter as novas, execute `python3 -m proxy_workbench.unblock.servers.strong finish SERVER`.
- Para manter apenas as entradas anteriores, execute `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER`.

### Atualizações e remoção

As atualizações automáticas vêm desativadas. Execute `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER` para verificar todo dia na lista do projeto no GitHub se há uma nova versão do Mihomo. O servidor confere as somas de verificação SHA-256 do arquivo e do programa e testa a configuração. Ao reiniciar, as conexões Reality e Hysteria 2 podem cair. Se a nova versão não conseguir abrir as portas, a versão anterior é restaurada. Uma nova instalação recompila o AmneziaWG separadamente. Para desativar as atualizações, execute `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER`.

Execute `python3 -m proxy_workbench.unblock.servers.strong remove SERVER` para remover do servidor os serviços, o agendador, os arquivos, as regras de firewall e a conta desta instalação. Apague as entradas e os arquivos antigos dos seus aparelhos e feche as portas que você abriu no painel de hospedagem. A cobrança continua até você cancelar o aluguel do servidor.

## Se não funcionou

- **“Não foi possível trabalhar com o servidor.”** Confira o endereço. Algumas empresas usam outro nome no lugar de `root`, como `ubuntu`: digite-o em **Usuário**.
- **Você recebeu só uma senha.** Abra o console do servidor no site de hospedagem e entre. Execute este comando, substituindo `LINE` pela sua linha: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **O site de hospedagem não mostra uma impressão digital.** No mesmo console, execute `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **“Este site não serve como disfarce.”** Digite o endereço de outro site grande.
- **Funcionou, mas depois parou.** Pressione **Verificar o servidor**. Se ele estiver funcionando, talvez o endereço tenha sido bloqueado. Peça outro à empresa de hospedagem.
- **Você não precisa mais dele.** Pressione **Remover do servidor**. Depois, exclua o servidor no site de hospedagem para não continuar pagando.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
