# Como contribuir com o Proxy Workbench

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · **Português** · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Obrigado por ajudar. São bem-vindos relatos de erros, novas fontes públicas de proxies, traduções, documentação e código.

Só precisa de ajuda para configurar? O [bot do Telegram](https://t.me/ProxyWorkbenchBot) guia você passo a passo. Novidades e novas versões estão no [canal do Telegram](https://t.me/ProxyWorkbench).

## Jeitos rápidos de ajudar

- **Relate um erro:** abra uma [issue](https://github.com/DavidVoitenko/proxy-workbench/issues) com o seu sistema operacional, a versão do aplicativo e o que você esperava que acontecesse. As informações de diagnóstico em **Como funciona** ajudam bastante.
- **Sugira uma fonte:** adicione-a à [issue #6](https://github.com/DavidVoitenko/proxy-workbench/issues/6) com o URL e o formato que ela oferece.
- **Melhore uma tradução.** Siga o [guia de tradução de uma página](../development/translating.md). Execute `python packaging/locale_coverage.py --summary` para ver quais dos 12 arquivos de idioma da interface precisam de ajuda.
- **Escolha uma tarefa:** procure issues com os rótulos [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) ou [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), ou escolha algo do [roteiro](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

## Seu primeiro pull request

1. Escolha uma issue com o rótulo [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) e deixe um comentário para evitar que outra pessoa comece a mesma tarefa. Cada issue informa quais arquivos estão envolvidos e como conferir o resultado.
2. Faça um fork do repositório e siga as instruções de [Configuração do ambiente de desenvolvimento](#configuração-do-ambiente-de-desenvolvimento).
3. Faça a alteração e execute os testes indicados na issue, por exemplo, `python -m unittest tests.project.test_feature_map`. Antes de abrir o pull request, execute a suíte completa com `python packaging/run_tests.py`, se puder.
4. Abra um pull request que explique o que a pessoa usuária vê antes e depois, e mencione o número da issue (`Fixes #123`).

Você pode fazer perguntas na própria issue ou nas [Discussões](https://github.com/DavidVoitenko/proxy-workbench/discussions). Pode escrever em russo ou inglês.

## Manter o link para patrocínio

[GitHub Sponsors](../../.github/FUNDING.yml) é a única plataforma de financiamento configurada neste checkout. O nome de usuário corresponde ao proprietário do repositório original. Antes de publicar, confirme se o proprietário tem um perfil público ativo no Sponsors e se o repositório aceita patrocínios. Um link que redireciona para um perfil comum de usuário não confirma que é possível fazer doações. Siga as [instruções do GitHub para o botão de patrocínio](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Se você mantém um fork, confira quem vai receber os patrocínios antes de ativá-los. O Workbench não processa pagamentos, não exibe ofertas de afiliados nem muda as verificações disponíveis para quem contribui.

## Manter o guia atualizado

Uma mudança no que as pessoas podem fazer no aplicativo precisa da documentação correspondente no mesmo pull request. Atualize juntos o [manual em inglês](../program/manual.en.md) e o [manual em russo](../program/manual.ru.md) se a ação da pessoa usuária mudar. Mantenha os mesmos identificadores de seção nos dois idiomas para que a troca de idioma preserve o ponto da leitura. Para uma função nova, adicione um link ao guia específico no [índice da documentação](../README.md). Identifique as funções que precisam de uma cópia do código para desenvolvimento. Mantenha as instruções de instalação nos dois READMEs de acordo com as versões realmente lançadas.

## Manter os módulos focados

No checkout, execute `python -I -B -S packaging/module_sizes.py` para listar os dez arquivos de código escritos à mão mais longos. Para conferir o limite sugerido de 2.000 linhas, execute o mesmo comando com `--limit 2000`. A contagem usa as linhas físicas dos arquivos acompanhados pelo Git, sem testes, catálogos, dados e os seis [arquivos montados para o navegador](../../frontend/README.md). Inclua os arquivos novos na área de preparação antes de contar. O limite opcional mostra todos os arquivos acima desse tamanho e retorna o código 1 se algum passar dele. Isso não impede um lançamento nem a integração de uma alteração.

Separe um módulo grande de acordo com as responsabilidades. Mantenha os imports públicos funcionando e execute os mesmos testes de comportamento antes e depois da mudança. Envie mudanças de comportamento separadamente para que as pessoas que revisam possam comparar as duas versões.

## Configuração do ambiente de desenvolvimento

Use Python 3.11 ou mais recente e Git. O [guia da API](../automation/api.md) explica como criar tarefas, acompanhar o andamento, consultar resultados e repetir tentativas.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

No Windows, ative o ambiente no PowerShell com `.venv\Scripts\Activate.ps1`. Execute `python -m proxy_workbench` para abrir a interface de computador.

## Código do navegador

Edite os arquivos de origem de `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` e
`vpn-preview.js` em [frontend](../../frontend/README.md). Execute
`python -I -B -S frontend/build.py --write` e envie juntos os arquivos de origem e os arquivos gerados.
Os arquivos usados no navegador também são usados pelos testes de navegador, que não mudaram. Edite os outros scripts e os dez pacotes de idiomas adicionais diretamente em `proxy_workbench/ui`.

## Verificação

Execute, na raiz do repositório, os mesmos testes locais que rodam na integração contínua. Os testes usam dados sintéticos, arquivos de exemplo locais e bancos de dados temporários.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Durante a descoberta e a execução dos testes, o executor limita as chamadas de socket e DNS do Python ao loopback. Uma tentativa externa faz o processo falhar, mesmo que o aplicativo capture a exceção. Processos Python filhos que herdam o ambiente do executor e carregam `sitecustomize` usam a mesma proteção. Outros executáveis, como o Node, precisam dos próprios dados de teste locais. Para verificar toda a árvore de processos sem rede, use o isolamento de rede do sistema operacional.

Os testes comuns do gateway fornecem uma interface simulada e verificam o endereço solicitado enquanto o servidor atende no loopback. Para testar uma interface privada real da rede local confiável, execute separadamente `python -m unittest tests.support.live_lan.LiveLanRecipeTests`. O teste abre por pouco tempo um servidor autenticado na interface escolhida e informa que foi ignorado se não houver uma interface privada disponível.

Se alterar a API de controle, atualize as rotas correspondentes e o [documento OpenAPI incluído no pacote](../../proxy_workbench/openapi.json). Verifique a API com `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. O teste prolongado opcional da API roda no macOS e no Linux com `python -m tests.support.soak_api --seconds 900`.

## Licença da sua contribuição

As novas contribuições ficam sujeitas à licença da pasta que você alterar: GPL-3.0-only em `native/android-vpn`, MIT em `integrations/n8n`, `integrations/home-assistant`, `examples/` e nas receitas de integração em `integrations/`, AGPL-3.0-only em todas as outras pastas.

Ao enviar uma contribuição, você permite que o autor do projeto (Davyd Voitenko) a publique também sob outros termos. Você mantém os direitos autorais e o direito de usar seu próprio código onde quiser. Não precisa assinar nada. [A seção inteira em inglês](../../CONTRIBUTING.md#license-of-your-contribution)

## Pull requests

- Limite cada pull request a uma alteração e adicione ou atualize os testes.
- Explique o que a pessoa usuária verá antes e depois.
- Adicione uma linha em **Unreleased**, em [CHANGELOG.md](../../CHANGELOG.md).
- A integração contínua precisa passar no Linux, macOS e Windows.

## Segurança

Relate vulnerabilidades em particular pelos [avisos de segurança do GitHub](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), não em uma issue pública.

## Uso responsável

As contribuições devem seguir o objetivo do projeto: experimentos de engenharia, testes de disponibilidade e verificações de qualidade. Consulte [Privacy and responsible use](../privacy.md#before-your-first-check) (em inglês).
