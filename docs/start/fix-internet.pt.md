---
layout: guide
lang: pt
title: "Recuperar a internet após uma VPN"
description: "Descubra o que uma VPN desativada ou removida deixou no Windows, macOS ou Linux, restaure os ajustes com seu consentimento e consulte códigos de erro de VPN do Windows."
entrance: both
order: 6.5
---

# Recuperar a internet após uma VPN

[English](fix-internet.md)

Você desativou ou removeu uma VPN, e os sites pararam de abrir. Outro programa pode ter deixado um proxy ou endereço DNS para trás. Para desativar ou apagar uma VPN primeiro, veja [Como desativar ou remover qualquer VPN](turn-off-vpn.pt.md).

**O cartão que você precisa: Recuperar a internet após uma VPN**

## 1. Verificar sem mudar nada

Abra o cartão **Recuperar a internet após uma VPN** e clique em **Verificar**. A checagem acontece só no seu computador, não altera nada e não abre nenhum site.

Ela examina:
- O proxy do sistema e a seleção automática de proxy (PAC ou WPAD) no Windows, macOS e Linux.
- Os endereços de DNS, inclusive os que apontam para `127.0.0.1` ou para um endereço inválido quando nenhum serviço de DNS está ativo.
- Rotas padrão e adaptadores de rede deixados por apps de VPN.
- Serviços em segundo plano de ferramentas conhecidas de VPN e proxy.
- Variáveis de ambiente de proxy (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- O proxy de serviços do Windows (WinHTTP) e as regras de DNS do Windows (NRPT).
- Apps de inicialização e tarefas agendadas que podem reativar o proxy.

Os nomes de apps mostrados ao lado de cada linha são pistas. A causa real pode ser outra.

## 2. Corrigir com consentimento e desfazer

Após a verificação, o app mostra uma lista de mudanças seguras que pode fazer. Nada vem marcado por padrão.

1. Leia a lista e marque apenas os passos que você quer aplicar.
2. Clique em **Aplicar selecionados**. Antes de cada passo, o app salva o valor anterior em `~/.proxy-workbench/repair/undo.json`.
3. Para voltar atrás, clique em **Verificar**, marque os passos salvos e clique em **Desfazer**.

Repetir a verificação nunca estraga as cópias salvas. Se outra ferramenta alterou um ajuste depois da cópia, o app deixa tanto o ajuste quanto a cópia como estão.

**Computador de trabalho ou gerenciado.** Se houver políticas de grupo, perfis MDM ou regras NRPT, o cartão fica apenas no modo de verificação. Fale com o administrador.

**O próprio Proxy Workbench.** Se a conexão, a proteção ou a recuperação do próprio app estiver ativa, o cartão apenas verifica para não interferir na restauração dele. Para remover tudo o que o Proxy Workbench ajustou, veja [Remover o app](remove-the-app.pt.md).

## 3. O proxy volta a ligar sozinho

Alguns programas reativam o proxy do sistema ao entrar na conta ou em horários programados. A verificação destaca:
- **Windows:** itens de inicialização e tarefas agendadas ativas cujos nomes ou comandos mencionam uma VPN ou alteração de proxy (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty` ou `reg add`).
- **macOS:** arquivos `.plist` ativos em `~/Library/LaunchAgents`.
- **Linux:** arquivos `.desktop` ativos em `~/.config/autostart`.

Linhas marcadas como gravação de proxy indicam que o comando parece alterar os ajustes de proxy. Abra Inicialização, Agendador de Tarefas, Itens de Início ou os ajustes de início automático do seu sistema, procure esse nome e desative o proxy automático dentro do programa.

## 4. WSL 2 e Docker

Os dois ajustes são oferecidos separadamente e só se aplicam quando você os marca.

- **WSL 2 (Windows 11 build 22621 ou mais recente):** adiciona `dnsTunneling=true` e `autoProxy=true` em `[wsl2]` no arquivo `~/.wslconfig`, mantendo comentários, quebras de linha e outras seções intactos. Salve seu trabalho e reinicie o WSL depois de aplicar ou desfazer.
- **Docker:** cria `~/.proxy-workbench/repair/docker-proxy.list` para `docker run --env-file`, apontando para `http://host.docker.internal:<port>`. O app nunca abre credenciais do Docker. No Linux Engine, adicione `--add-host=host.docker.internal:host-gateway`. Se você definiu `DOCKER_HOST`, `DOCKER_CONTEXT` ou `DOCKER_CONFIG`, revise esses ajustes diretamente no Docker.

## 5. Códigos de erro de VPN do Windows

Digite um código no campo **Código de erro de VPN do Windows** no cartão de reparo ou execute este comando offline:

```sh
proxy-workbench diagnose vpn-error 809
```

Códigos compatíveis:

- **628:** O servidor encerrou a conexão. Abra **Configurações → Rede e internet → VPN**. Selecione a conexão, confira o endereço e o tipo de VPN com seu provedor e tente de novo.
- **691:** O acesso foi recusado. Em VPN, selecione a conexão → **Opções avançadas** → **Limpar informações de entrada**. Digite seus dados de novo. Se continuar, confirme o acesso com o administrador.
- **720:** Falha ao negociar o protocolo de rede. Pressione Win+R, digite `ncpa.cpl` e abra as propriedades da VPN → **Rede**. Confira se o protocolo IPv4 ou IPv6 exigido pelo provedor está ativado.
- **789:** Falha na negociação de segurança L2TP/IPsec. Abra as propriedades da VPN → **Segurança** → **Configurações avançadas**. Confira o método de autenticação, o certificado ou a chave compartilhada com o administrador.
- **806:** O servidor respondeu, mas o túnel falhou. No PPTP, peça ao administrador para verificar o GRE (protocolo 47). Nas configurações de VPN, escolha outro tipo se seu provedor oferecer.
- **809:** O servidor VPN não respondeu a tempo. Abra VPN → **Opções avançadas** → **Editar** e confira o endereço. No IPsec, peça ao administrador para verificar as portas UDP 500 e 4500.
- **868:** O DNS não encontrou o nome do servidor. Abra VPN → **Opções avançadas** → **Editar** e confira o nome. Se estiver certo, clique em **Verificar** no cartão de reparo e verifique o DNS.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
