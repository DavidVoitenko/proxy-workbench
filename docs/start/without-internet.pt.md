---
layout: guide
lang: pt
title: "Passe o aplicativo adiante sem internet"
description: "Passe o aplicativo e os servidores num pendrive, por Bluetooth ou no mesmo Wi-Fi. Confira um arquivo assinado para quatro sistemas."
entrance: open
order: 15
---

# Passe o aplicativo adiante sem internet

[English](without-internet.md)

A outra pessoa não consegue abrir a página de download. Entregue o aplicativo e os servidores que funcionam diretamente a ela.

> **Alguém está dando o aplicativo para você?** Aceite só de alguém que conhece. Um programa de desconhecidos pode fazer qualquer coisa no seu aparelho.

**O botão de que você precisa: Compartilhar o app**

Para montar um kit de viagem em um clique com o país escolhido, instaladores, perfis para iPhone e uma nota curta, veja [Prepare-se antes de uma viagem](before-a-trip.pt.md).

## Um arquivo para quatro sistemas

Um arquivo `.pwpack` reúne instaladores para Windows, Mac, Linux e Android e uma lista de servidores públicos conferida pelo projeto. Qualquer pessoa pode copiá-lo por pendrive, Bluetooth ou pela rede local. Dá para verificá-lo sem internet. Uma VPN continua precisando de internet funcionando.

A partir da próxima atualização após a 4.8.0, o projeto publica o início assinado (`one/head`) e a lista de servidores (`one/fresh.txt`) na branch `spare`. Quem consegue abrir o GitHub pode montar o arquivo `.pwpack` completo com `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` (ou preparar um [kit de viagem](before-a-trip.pt.md)). As versões padrão a partir da 4.8.0 já trazem a chave pública dedicada de atualizações do projeto; `--public-key-file publisher.pub` só é necessário para uma chave própria. Nunca use uma chave ou um verificador que venha junto com um arquivo desconhecido.

1. Copie o arquivo para o computador. Estes comandos usam o nome `one.pwpack`. Confira as assinaturas, a validade e as somas SHA-256 antes de passar adiante.

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. Procure `"ok": true`. O campo `bytes` mostra o tamanho total. Confira os nomes em `files` para o processador certo. Para salvar os instaladores numa nova pasta chamada `apps`, execute

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   Nada abre sozinho. [Abra o arquivo correspondente com segurança](../program/download-warnings.md#step-3-open-the-file). Para Android, copie o APK certo para o celular.

3. Quando a internet voltar, você pode testar os servidores no computador que recebeu o arquivo. Isso precisa do componente de rede do Workbench.

   **Os testes rodam fora da VPN do Workbench.** Servidores públicos podem ver seu endereço. Só execute se concordar:

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   Só os servidores que responderem entram na reserva pública. O comando para se o aplicativo estiver usando o perfil ou se regras de proteção impedirem os testes. Mantenha sua proteção ativada.

O arquivo vence três dias depois que o projeto assinou a lista de servidores. Se a verificação falhar, confira o relógio e peça um arquivo novo. Use sempre o mesmo perfil do Workbench para ele lembrar versões e listas mais recentes.

### Se você prepara o arquivo ou o GitHub está indisponível

Quem publica coloca na mesma pasta os instaladores de uma versão, o `SHA256SUMS` dela e o `fresh.txt` assinado. No código-fonte, execute `python packaging/offline_pack.py --help` para ver as opções. Informe a versão e um SHA-256 conferido à parte do `SHA256SUMS`. Tire `--output` para ver o tamanho exato antes de assinar. Só quem publica precisa assinar. Todo mundo pode passar o mesmo arquivo adiante.

Os comandos opcionais `fetch-list` e `fetch-update` precisam de `--allow-network` para baixar fora da VPN do Workbench. Por exemplo, para obter uma nova lista assinada na pasta atual, execute

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

Com `--allow-backup`, o comando tenta o GitHub primeiro e depois qualquer endereço alternativo configurado pelo projeto. Se a troca der certo, ele a mantém por uma hora. Você também pode indicar seu próprio endereço com `--mirror https://…` (isso ativa `--allow-backup`). Tire a opção para usar só o GitHub. Se não houver endereço alternativo configurado, só o GitHub fica disponível. Uma assinatura inválida interrompe o download. No Windows e no Mac, `python -m proxy_workbench.delivery.offline_pack fetch-update --help` mostra as opções para salvar uma atualização assinada. Você precisa da versão e de um SHA-256 conferido à parte do `updates.json`.

### Locais alternativos no computador e no Android

Sem nenhuma configuração, o aplicativo lê as listas de servidores do GitHub e, se ele não responder, de cópias no jsDelivr e em outros sites. Por padrão, as atualizações vêm apenas do GitHub. Os locais alternativos adicionam `raw.githubusercontent.com`, `cdn.jsdelivr.net` e seu próprio endereço HTTPS para atualizações, e `proxyworkbench.com` e seu endereço para listas de servidores.

A partir da próxima atualização após a 4.8.0, quando o GitHub não responder, o aplicativo também procura uma nova versão nesses locais alternativos. Cada local guarda apenas uma nota curta assinada com a chave dedicada de atualizações do projeto (separada da chave das listas de servidores). Ela traz a versão mais recente, a soma de cada arquivo e parte e as versões retiradas. O aplicativo confia apenas nessa nota e nunca oferece uma versão antiga ou retirada. Se esses locais também estiverem bloqueados, peça o arquivo a alguém com acesso ao GitHub, ou passe-o [por Wi-Fi](#vocês-estão-no-mesmo-lugar-usem-o-wi-fi) ou [em um pen drive](#leve-num-pendrive).

- **No computador:** abra **Como funciona → Atualizações → Locais de download alternativos**, ative a opção e, se quiser, informe seu próprio endereço HTTPS. Nossas listas vindas de outro endereço só são aceitas com nossa assinatura. Uma atualização só é aceita com a assinatura do projeto e o SHA-256 correto. Arquivos grandes chegam em partes verificadas e um download interrompido continua da próxima parte. **Diagnóstico** mostra de onde vieram a última lista e a última atualização (seu endereço próprio nunca entra no pacote de diagnóstico).
- **No Android:** abra **Mais → Para quem entende do assunto → Atualização → Mais detalhes → Locais alternativos para download**. O aplicativo consulta os endereços do projeto só quando o GitHub não responde, ou quando o GitHub informa uma versão nova sem entregar o arquivo. Ele consulta seu próprio endereço a cada verificação. Cada endereço consultado vê seu IP. Um arquivo só é aceito com a assinatura do nosso aplicativo. A origem das últimas listas de servidores e atualizações aparece em **Está tudo certo?** e no relatório em texto simples (sem seu endereço próprio).

## Vocês estão no mesmo lugar: usem o Wi-Fi

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes**, depois **Compartilhar o app**. Abra **O GitHub não abre?** e pressione **Compartilhar sem internet**.
3. Em **Incluir o aplicativo para**, escolha o sistema do outro aparelho.
4. Pressione **Compartilhar por Wi-Fi**. Você verá um código QR e um número.
5. A outra pessoa se conecta ao mesmo Wi-Fi, aponta a câmera para o código QR e abre a página. O navegador pode avisar sobre o certificado: isso é esperado, a página está no seu computador. Depois, ela digita o número.
6. Ela baixa o aplicativo nessa página e abre o arquivo.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Código e número para o outro aparelho" width="440">

Num celular Android é mais simples: toque em **Mais**, depois em **Compartilhar o app**, **O GitHub não abre?** e **Compartilhar por Wi-Fi**. O Wi-Fi não precisa ter internet; o ponto de acesso do celular basta.

## Leve num pendrive

1. Baixe o aplicativo para o outro computador na [página de downloads](https://proxyworkbench.com/download.pt.html). [Confira a soma de verificação](../program/download-warnings.md#step-2-compare-the-checksum) e copie o arquivo para o pendrive.
2. Abra o Proxy Workbench, escolha **Internet**, depois **Todos os métodos e ajustes** e **Compartilhar o app**. Abra **O GitHub não abre?**, pressione **Compartilhar sem internet** e escolha os servidores em **Quais servidores passar**.
3. Pressione **Criar um arquivo**. Vai aparecer um arquivo com nome terminado em `.pwopen` e uma senha.
4. Copie o arquivo para o pendrive. Anote a senha num papel e guarde-a em outro lugar.
5. No outro computador, copie os dois arquivos do pendrive e [abra o aplicativo com segurança](../program/download-warnings.md#step-3-open-the-file).
6. No aplicativo, abra o mesmo lugar: **Compartilhar o app → O GitHub não abre? → Compartilhar sem internet**. Pressione **Recebi um arquivo**, escolha o arquivo que termina em `.pwopen` e digite a senha.
7. Pressione **Verificar o arquivo** e depois **Adicionar os servidores e salvar os arquivos**. Por fim, pressione **Conectar**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Arquivo salvo e senha mostrada pelo aplicativo -->

**É bom saber.** Quem recebe os seus servidores pode usá-los como você. Passe-os apenas a pessoas de confiança.

## Se não funcionou

- **Você não encontra o arquivo salvo.** Pressione **Copiar** ao lado do caminho. No Mac, pressione Cmd+Shift+G no Finder e cole o caminho. No Windows, cole-o na barra de endereço de uma pasta, apague o nome do arquivo no fim e pressione Enter.
- **O outro computador diz que falta uma parte do aplicativo.** Um antivírus provavelmente a removeu: [saiba o que fazer](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Ou pressione **Usar um arquivo** e escolha o arquivo `.pwopen`, se você colocou nele o aplicativo para esse sistema.
- **A senha não confere.** Compare com o papel, grupo por grupo. Ela nunca contém as letras I, L, O ou U.
- **O navegador avisa sobre o certificado da página.** Isso é esperado: a página está no seu computador. Confira o número.
- **A outra pessoa tem iPhone.** Veja [Conectar um iPhone](phone-iphone.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
