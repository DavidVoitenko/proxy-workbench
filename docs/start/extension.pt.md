---
layout: guide
lang: pt
title: "Extensão de navegador com um botão"
description: "Carregue a extensão no Chrome, Edge, Brave, Opera ou Firefox para encaminhar somente este navegador por proxies grátis verificados, pelo seu proxy ou pelo gateway local."
entrance: open
order: 3.5
---

# Extensão de navegador com um botão

[Русский](extension.ru.md)

A extensão serve para um computador onde não é possível instalar nada. Ela muda o endereço usado somente por este navegador e não precisa de permissões de administrador.

**O botão de que você precisa: Conectar**

## Criar o arquivo compactado

Gere arquivos ZIP reproduzíveis a partir do código-fonte:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Isso cria arquivos ZIP para Chrome e Firefox em `dist/extension`, arquivos auxiliares `.sha256` e as pastas descompactadas `chrome` e `firefox`. Confira a soma de verificação antes de carregar a extensão.

## Instalar no Chrome, Edge, Brave e Opera

1. Descompacte `proxy-workbench-extension-chrome-*.zip` em uma pasta (ou use `dist/extension/chrome`).
2. Abra a página de extensões: `chrome://extensions`, `edge://extensions`, `brave://extensions` ou `opera://extensions`.
3. Ative o **Modo do desenvolvedor**.
4. Clique em **Carregar sem compactação** e escolha a pasta que contém `manifest.json`.
5. Fixe o Proxy Workbench na barra de ferramentas.

## Instalar no Firefox

1. Descompacte `proxy-workbench-extension-firefox-*.zip` em uma pasta (ou use `dist/extension/firefox`).
2. Abra `about:debugging#/runtime/this-firefox`.
3. Clique em **Carregar extensão temporária** e escolha o arquivo `manifest.json` nessa pasta.

Enquanto a extensão não for publicada nas lojas, o Firefox esquece os complementos temporários depois de cada reinicialização. Ao abrir o Firefox de novo, carregue `manifest.json` mais uma vez.

## Como usar

1. Clique no ícone da extensão e escolha uma origem:
   - **Grátis verificados**: proxies HTTP e SOCKS5 verificados a cada três horas pelo GitHub Actions deste projeto, com alternativas de espelho.
   - **Meu proxy**: host, porta e, se quiser, nome de usuário e senha. Para um proxy com login, clique em **Permitir login no proxy**.
   - **Gateway local**: Proxy Workbench em execução neste computador (`127.0.0.1:8899` por padrão).
2. Para proxies grátis, escolha **País** (inicialmente, **O mais rápido**) e clique em **Conectar**.
3. Antes de usar um proxy grátis pela primeira vez, a extensão mostra um aviso. Leia e clique em **Entendi, conectar**.
4. A extensão verifica os candidatos em ordem, até 12 endereços, com limite de 6 s para cada um, e mostra o andamento: **Verificando proxy 3 de 12**.
5. Quando o selo mostrar **ON**, abra o site. Ao terminar, clique em **Desconectar**.

## Quais sites passam pelo proxy

Abra **Configurações** na janela da extensão:

- **Todos os sites** ou **Só sites da lista** (com botões rápidos para YouTube, Instagram, X, ChatGPT, Discord e Spotify, além de um campo para seus domínios).
- **Ignorar proxy**: domínios, como os de bancos, que devem acessar a internet diretamente. `localhost` e as faixas de IP privadas sempre acessam diretamente.

## O que você precisa saber

- **Só este navegador.** A extensão não muda a rede do computador inteiro e não é uma VPN do sistema. Os outros programas acessam a internet diretamente.
- **Servidores de outras pessoas.** Os proxies grátis pertencem a outras pessoas. O dono vê quais sites você acessa. Não digite senhas nem acesse seu banco por eles.
- **Somente HTTPS.** Só endereços `https://` e `wss://` passam por um proxy grátis. Páginas simples `http://` são bloqueadas, em vez de enviadas sem proteção.
- **WebRTC.** Enquanto estiver conectado, a extensão define `webRTCIPHandlingPolicy` como `disable_non_proxied_udp`, se o navegador permitir. Se uma política do navegador bloquear essa configuração, o WebRTC ainda pode mostrar seu endereço real.
- **Países na lista.** O arquivo de texto `proxies.txt` não informa o país em cada linha. Quando os metadados mostram só a quantidade por país, a extensão deixa isso claro.
- **Nada é coletado.** Nenhuma informação é coletada ou enviada. As configurações ficam neste navegador.

## Se não funcionou

- **Nenhum proxy funcionando foi encontrado.** A extensão tentou até 12 endereços e desativou o proxy. Tente outro país, clique em **Atualizar lista** ou tente de novo mais tarde.
- **Não foi possível carregar a lista de proxies do GitHub ou dos espelhos.** Esta rede bloqueia o GitHub e os espelhos. Use **Meu proxy** ou **Gateway local**.
- **Um proxy parou de funcionar durante o uso.** Para proxies grátis, a extensão tenta o próximo candidato e atualiza o selo (`...` durante a busca, **ON** quando conectado, `X` em caso de falha). Seu proxy e o gateway local nunca recorrem a um servidor de outra pessoa.
- **Seu banco ou um site local não abre.** Adicione o domínio a **Ignorar proxy** e clique em **Salvar**.
- **Seu proxy com senha não conecta.** Confira o nome de usuário e a senha e clique em **Permitir login no proxy**.
- **Você precisa de uma VPN para o computador inteiro.** Use o app Proxy Workbench para computador: [Abra sites bloqueados com um botão](connect.md).

Algo não funciona? Pergunte a uma IA ou [escreva para o projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
