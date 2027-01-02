---
layout: guide
lang: pt
title: "Prepare-se antes de uma viagem"
description: "Salve o aplicativo, uma reserva de servidores e os arquivos offline enquanto sua internet comum ainda funciona."
entrance: open
order: 35
---

# Prepare-se antes de uma viagem

[English](before-a-trip.md)

Você vai viajar para um lugar onde a página de download ou os servidores comuns podem estar bloqueados, então é bom deixar o aplicativo e servidores que funcionem prontos antes de sair.

## Montar um kit de viagem em um clique

1. Abra **Ferramentas** e pressione **Kit de viagem**.
2. Escolha o país de destino, o formato de saída (**Arquivo ZIP** ou **Pasta**), os instaladores de que você precisa (Windows, Mac, Linux, Android) e mantenha **Adicionar arquivos de configuração para iPhone** marcado se você leva um iPhone.
3. Pressione **Mostrar tamanho e conteúdo**. O aplicativo mostra o tamanho total, o tamanho do download e o método de verificação antes de baixar qualquer coisa. Instaladores já verificados neste computador são reaproveitados sem baixar de novo.
4. Pressione **Criar kit**. O aplicativo:
   - salva listas recentes de servidores assinados (`servers/`), dando prioridade ao país escolhido, além de um arquivo `.pwopen` criptografado (a senha aparece separadamente e **não** é salva dentro do kit);
   - baixa os instaladores escolhidos, compara com as somas de verificação SHA-256 da versão e confere o tipo de cada arquivo (`installers/`);
   - adiciona perfis para iPhone (`iphone/`: JSON do sing-box e YAML do Clash);
   - grava uma nota curta no seu idioma (`README-<lang>.html` e `README-<lang>.txt`) e o arquivo `SHA256SUMS.txt`.
5. Anote a senha do `.pwopen` em separado no papel e copie a pasta ou o ZIP para um pendrive ou celular.

A mesma ferramenta funciona pela linha de comando (troque `XX` pelo código ISO de duas letras do país):

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

Se você já tiver um arquivo `.pwpack` ([Passe o aplicativo adiante sem internet](without-internet.pt.md)), passe `--pack file.pwpack` para montar o kit sem baixar de novo.

## Passos manuais

1. Atualize o Proxy Workbench no computador e no celular Android enquanto ainda tem internet comum. Salve o instalador em um pendrive ou no celular pela [página de download](https://proxyworkbench.com/download.pt.html) e [compare a soma de verificação](../program/download-warnings.md).
2. Abra **Internet → País** (no Android: **Países**), confira alguns países de que você pode precisar e toque na estrela nos servidores que funcionam para que o aplicativo tente esses primeiro ([Escolha um país](choose-country.pt.md)).
3. Monte uma reserva em um Wi-Fi comum: no computador, pressione **Conectar** uma vez e permita servidores gratuitos com **Entendi, conectar** para que o aplicativo salve até 200 servidores; no Android, abra **Mais → Redes bloqueadas** e toque em **Preparar** ([Só abrem sites permitidos](allowed-sites-only.pt.md)).
4. Se você tiver o seu próprio servidor, adicione-o em **Tenho meu próprio proxy** e confirme que ele conecta ([Conecte seu servidor](i-have-a-key.pt.md)). Servidores gratuitos aparecem e somem o tempo todo e não são seguros para senhas ou banco.
5. Crie um arquivo de backup offline `.pwopen` em **Todos os métodos e ajustes → Compartilhar o app → O GitHub não abre? → Compartilhar sem internet → Criar um arquivo** e anote a senha separadamente no papel ([Passe o aplicativo adiante sem internet](without-internet.pt.md)).
6. Se quiser proteção automática no Wi-Fi de cafés e hotéis, abra **Todos os métodos e ajustes → Escolha quais sites passam pela conexão → Redes desconhecidas** e ative **Ligar a VPN em redes que não marquei como minhas**. Antes de viajar, confira as regras locais ([VPN é legal onde você mora?](is-vpn-legal.pt.md)).

## Se não funcionou

- **A reserva está vazia ou desatualizada.** Permita servidores gratuitos uma vez em um Wi-Fi comum no computador ou toque em **Preparar** novamente no Android antes de sair.
- **A página de download não abre depois da chegada.** Instale pelo pendrive ou pelo arquivo `.pwopen`, ou compartilhe o aplicativo de um segundo aparelho via Wi-Fi ([Passe o aplicativo adiante sem internet](without-internet.pt.md)).
- **Seu destino restringe o uso de VPN.** Confira as leis locais primeiro e mantenha o aplicativo desligado onde for exigido ([VPN é legal onde você mora?](is-vpn-legal.pt.md)).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
