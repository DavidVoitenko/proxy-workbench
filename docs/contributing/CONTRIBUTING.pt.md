# Como contribuir com o Proxy Workbench

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · **Português** · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Obrigado por ajudar. São bem-vindos relatos de erros, novas fontes públicas de proxies, traduções, documentação e código.

Só precisa de ajuda para configurar? O [bot do Telegram](https://t.me/ProxyWorkbenchBot) guia você passo a passo. Novidades e novas versões estão no [canal do Telegram](https://t.me/ProxyWorkbench).

## Formas rápidas de ajudar

**Em cinco minutos, sem código.** O que você publica no GitHub fica público e mostra seu nome de usuário no GitHub. Se isso puder prejudicar você, não publique.

- **[Conte se funciona na sua rede](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Quatro opções. As respostas formam a tabela [Onde funciona](../readme/README.pt.md#where-it-works).
- **[Vote em uma ideia](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** usando a seta ao lado dela, ou adicione a sua.
- **[Envie uma lista](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)** de proxies ou servidores grátis que se mantém atualizada sozinha.
- **[Aponte uma frase que soa estranha](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)** no seu idioma.

**Com mais tempo**

- **Relate um erro:** use o [formulário](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml) e informe seu sistema operacional, a versão e o que você esperava que acontecesse. As informações de diagnóstico em **Como funciona** ajudam bastante.
- **Melhore uma tradução.** Siga o [guia de tradução de uma página](../development/translating.md). Execute `python packaging/locale_coverage.py --summary` para ver quais dos 12 arquivos de idioma da interface precisam de ajuda.
- **Escolha uma tarefa** com o rótulo [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) ou [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), ou um item do [roteiro](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

Toda pessoa que tiver uma alteração aceita aparece pelo nome no texto da próxima versão e na página inicial. Se você não quiser isso, avise no pull request. Leia também [como nos tratamos](../../.github/CODE_OF_CONDUCT.md).

## Seu primeiro pull request

1. Escolha uma issue com o rótulo [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) e deixe um comentário para evitar que outra pessoa comece a mesma tarefa. Cada issue informa quais arquivos estão envolvidos e como conferir o resultado.
2. Faça um fork do repositório e siga as instruções de [Configuração do ambiente de desenvolvimento](#configuração-do-ambiente-de-desenvolvimento).
3. Faça a alteração e execute os testes indicados na issue, por exemplo, `python -m unittest tests.project.test_feature_map`. Antes de abrir o pull request, execute todos os testes com `python packaging/run_tests.py`, se puder.
4. Abra um pull request explicando o que o usuário vê antes e depois, e mencione o número da issue (`Fixes #123`).

Você pode fazer perguntas na própria issue ou nas [Discussões](https://github.com/DavidVoitenko/proxy-workbench/discussions). Pode escrever em russo ou inglês.

## Manter o link para patrocínio

[GitHub Sponsors](../../.github/FUNDING.yml) é a única plataforma de financiamento configurada nesta cópia do projeto. O nome de usuário corresponde ao dono do repositório original. Antes de publicar, confirme se o dono tem um perfil público ativo no Sponsors e se o repositório aceita patrocínios. Um link que redireciona para um perfil comum de usuário não confirma que é possível fazer doações. Siga as [instruções do GitHub para o botão de patrocínio](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Se você mantém um fork, confira quem vai receber os patrocínios antes de ativá-los. O Workbench não processa pagamentos, não exibe ofertas de afiliados nem muda as verificações disponíveis para quem contribui.

## Para quem mantém o projeto: a página no GitHub

Os arquivos ficam em `packaging/community`. `python packaging/community/setup_github.py` compara os rótulos, as mensagens iniciais das Discussões e as primeiras tarefas com a página, sem alterar nada. Indique uma parte e adicione `--apply` para gravá-la.
Toda segunda-feira, o fluxo **Where it works** conta os relatos sobre redes e atualiza a tabela e as imagens no README. Relatos com o rótulo `invalid` ficam de fora. O texto de uma nova versão lista automaticamente as pessoas responsáveis pelos commits.

## Manter o guia atualizado

Uma mudança no que as pessoas podem fazer no aplicativo precisa da documentação correspondente no mesmo pull request. Atualize juntos o [manual em inglês](../program/manual.en.md) e o [manual em russo](../program/manual.ru.md) se mudar o que o usuário faz. Mantenha os mesmos identificadores de seção nos dois idiomas para que a troca de idioma mantenha o leitor no mesmo ponto. Para uma função nova, adicione um link ao guia específico no [índice da documentação](../README.md). Marque as funções que exigem uma cópia de desenvolvimento do código. Mantenha as instruções de instalação nos dois READMEs de acordo com as versões realmente lançadas.

## Manter os módulos bem delimitados

Na cópia local do projeto, execute `python -I -B -S packaging/module_sizes.py` para listar os dez arquivos de código mais longos escritos à mão. Para conferir o limite sugerido de 2.000 linhas, execute o mesmo comando com `--limit 2000`. A contagem usa as linhas físicas dos arquivos monitorados pelo Git, sem testes, catálogos, dados e os seis [arquivos montados para o navegador](../../frontend/README.md). Adicione os arquivos novos à área de staging do Git antes de contar. O limite opcional mostra todos os arquivos acima desse tamanho e retorna o código 1 se algum passar dele. Isso não impede um lançamento nem o merge.

Separe um módulo grande de acordo com as responsabilidades. Mantenha os imports públicos funcionando e execute os mesmos testes de comportamento antes e depois da mudança. Envie mudanças de comportamento separadamente para que quem revisa possa comparar as duas versões.

## Colocar cada arquivo na pasta certa

[Onde fica cada coisa](../architecture.md) mostra o que vai em cada pasta. Se a sua branch ou pull request for mais antiga que essa organização de pastas, nada se perde: faça o merge de `main` na sua branch e execute `python packaging/layout/move.py`. O script move os arquivos novos para as pastas certas e corrige imports, caminhos e links. Se o merge for difícil para você, deixe o pull request como está; nós fazemos a transferência com `packaging/layout/patch.py`.

## Configuração do ambiente de desenvolvimento

Use Python 3.11 ou mais recente e Git. O [guia da API](../automation/api.md) explica como enviar tarefas, acompanhar o andamento, consultar resultados e repetir tentativas.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

No Windows, ative o ambiente no PowerShell com `.venv\Scripts\Activate.ps1`. Execute `python -m proxy_workbench` para abrir a interface para computador.

## Código do navegador

Edite os arquivos de origem de `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` e
`vpn-preview.js` em [frontend](../../frontend/README.md). Execute
`python -I -B -S frontend/build.py --write` e faça commit dos arquivos de origem atualizados junto com os arquivos gerados.
Os arquivos enviados ao navegador também são usados pelos testes de navegador, que continuam os mesmos. Edite os outros scripts e os dez pacotes de idiomas adicionais diretamente em `proxy_workbench/ui`.

## Verificação

Execute, na raiz do repositório, os mesmos testes locais que rodam na integração contínua. Os testes usam dados fictícios, arquivos de exemplo locais e bancos de dados temporários.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Durante a descoberta e a execução dos testes, o executor limita as chamadas de socket e DNS do Python ao endereço local (loopback). Uma tentativa externa faz a execução falhar, mesmo que o aplicativo capture a exceção. Processos Python filhos que herdam o ambiente do executor e carregam `sitecustomize` usam a mesma proteção. Outros executáveis, como o Node, precisam dos próprios dados de teste locais. Para verificar toda a árvore de processos sem rede, use o isolamento de rede do sistema operacional.

Os testes comuns do gateway fornecem uma interface simulada e verificam o endereço solicitado enquanto o servidor atende no loopback. Para testar uma interface privada real em uma rede local confiável, execute separadamente `python -m unittest tests.support.live_lan.LiveLanRecipeTests`. O teste abre por pouco tempo um servidor autenticado na interface escolhida e informa que foi ignorado se não houver uma interface privada disponível.

Se alterar a API de controle, atualize as rotas correspondentes e o [documento OpenAPI incluído no pacote](../../proxy_workbench/openapi.json). Verifique a API com `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. O teste prolongado opcional da API roda no macOS e no Linux com `python -m tests.support.soak_api --seconds 900`.

## Licença da sua contribuição

As novas contribuições ficam sujeitas à licença da pasta que você alterar: GPL-3.0-only em `native/android-vpn`, MIT em `integrations/n8n`, `integrations/home-assistant`, `examples/` e nas receitas de integração em `integrations/`, e AGPL-3.0-only em todas as outras pastas.

Ao enviar uma contribuição, você permite que o autor do projeto (Davyd Voitenko) a publique também sob outros termos. Você mantém os direitos autorais e o direito de usar seu próprio código onde quiser. Não precisa assinar nada.

- Envie apenas o que você mesmo escreveu ou tem permissão para repassar. Se for código de outra pessoa, informe o autor, o endereço e a licença.
- Não copie código de `native/android-vpn` para outras pastas: a licença GPL iria junto. No sentido contrário, não há problema.
- Uma biblioteca nova pode interromper a compilação com o erro "no known license". [O que fazer nesse caso](../program/licences.md#for-contributors).

## Pull requests

- Limite cada pull request a uma única alteração e adicione ou atualize os testes.
- Explique o que o usuário verá antes e depois.
- Adicione uma linha em **Unreleased**, em [CHANGELOG.md](../../CHANGELOG.md).
- A integração contínua precisa passar no Linux, macOS e Windows.

## Segurança

Relate vulnerabilidades em particular pelos [avisos de segurança do GitHub](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), não em uma issue pública.

## Uso responsável

As contribuições devem seguir o objetivo do projeto: experimentos de engenharia, testes de disponibilidade e verificações de qualidade. Consulte [Privacy and responsible use](../privacy.md#before-your-first-check) (em inglês).
