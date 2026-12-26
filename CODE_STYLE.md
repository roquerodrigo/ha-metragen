# Guia de estilo de código

Convenções de estilo do projeto `ha-metragen`. Antes de commitar, rode
`uv run ruff format --check .`, `uv run ruff check .` e
`uv run mypy` — todos devem terminar sem erros.
Em seguida vem o `uv run pytest` (com o gate de 90 % de cobertura).

**Sempre leia este arquivo antes de adicionar ou reestruturar código.**

## Idioma

O `hacs.json` declara `"country": ["BR"]`: a Metragen só existe no Brasil, então
o português do Brasil é o idioma do repositório.

- **Toda prosa lida por gente fica em pt-BR**: `README.md`, `CONTRIBUTING.md`,
  este guia, o `CLAUDE.md` e os demais `.md`; docstrings e comentários; o
  assunto e o corpo dos commits; títulos e descrições de PR; notas de release e
  `CHANGELOG.md`, inclusive os títulos de seção; issues, comentários e reviews;
  os templates de issue e de PR em `.github/`; a descrição do repositório no GitHub e a
  `description` do `pyproject.toml`.
- **O código continua em inglês**: nomes de arquivo, de classe, de função e de
  variável, nomes de branch, chaves de dicionário, strings identificadoras e
  mensagens de log. O que uma ferramenta interpreta também é código: o tipo e o
  escopo do Conventional Commit (`feat(sensor): adiciona o consumo anual`), o
  rodapé `BREAKING CHANGE:`, os ids de workflow e de job, as labels.
- **Termos nativos do domínio não se traduzem**, nem no código nem na prosa —
  são a linguagem ubíqua compartilhada com os moradores e com o portal:
  `Medidor`, `Leitura`, `Anterior`, `AreaMorador`, `FiltroAno`. O que envolve o
  termo segue em inglês; identificadores perdem o acento, a prosa e as strings
  traduzidas o mantêm.
- O idioma da conversa com o usuário nunca decide o que vai para o disco.
- Strings voltadas ao usuário ficam apenas em
  `custom_components/metragen/translations/{en,pt-BR}.json` — nunca fixas no
  Python. O `en.json` continua obrigatório ao lado do `pt-BR.json`.

## Organização dos arquivos

- **A raiz da integração só tem os módulos que o Home Assistant procura pelo
  nome** (`__init__.py`, `config_flow.py`, `diagnostics.py`), além do `const.py`.
  Todo o resto fica em um pacote com o nome do seu conceito:

  | Pacote | Contém |
  |---|---|
  | `api/` | o cliente do Portal do Morador: `client.py`, `parsers/` (resposta para modelo) e `exceptions/` |
  | `coordinators/` | um coordinator por arquivo |
  | `entities/` | a entidade base |
  | `flows/` | o options flow e o formulário das credenciais |
  | `history/` | a memória das leituras de cada ano já consultado |
  | `models/` | os tipos de dados, agrupados por assunto (`meter/`, `config/`, `diagnostics/`) |
  | `sensor/` | uma entidade por arquivo, e o `__init__.py` com `PARALLEL_UPDATES` e `async_setup_entry` |
  | `statistics/` | a importação do histórico mensal para as estatísticas |

- **Uma classe de nível superior por arquivo, sem exceções**: entidades, modelos,
  TypedDicts, enums e exceções. Uma plataforma é um pacote mesmo com uma única
  entidade.
- Agrupe por conceito e depois por tipo. Divida um pacote que comece a misturar
  dois assuntos, e não repita o nome dele nos arquivos de dentro
  (`models/meter/kind.py`, não `meter_kind.py`).
- Um pacote reexporta no `__init__.py` o que é usado fora dele, e quem está fora
  importa do pacote, não do arquivo.
- Uma função auxiliar fica no arquivo da classe que a utiliza, ou em um arquivo
  com o nome do que ela faz. Aliases `type` ficam junto do modelo que descrevem;
  os de JSON, em `models/json_types.py`.
- **O `__init__.py` do pacote da integração** conecta `async_setup_entry`,
  `async_unload_entry` e `async_remove_config_entry_device`, e nada mais.

## Modelos

- Um modelo é um **valor limpo**: `@dataclass(frozen=True, slots=True)` com
  campos e, no máximo, properties que só os leem.
- Nenhuma conversão dentro dele (`from_api`, `to_dict`), nenhum I/O e nada do Home
  Assistant. O parser em `api/parsers/` transforma a resposta no modelo e confere os
  tipos.
- **Um número que o portal não informa é `None`, nunca 0.** Um 0 na leitura do
  medidor somaria o contador inteiro às estatísticas quando a leitura voltasse. Um
  total que depende de um valor ausente também é `None`.
- **Uma linha ilegível não derruba as outras**, e um grid em que nada se aproveita
  levanta um erro, em vez de passar por vazio.
- `TypedDict` só para o que é JSON de verdade: os dados e as opções da entry e os
  diagnósticos.

## Entidades: uma classe por entidade

- **Uma classe por entidade.** Toda entidade tem a sua própria classe dedicada —
  nunca compartilhe uma classe genérica parametrizada por uma subclasse de
  `EntityDescription` com campos chamáveis como `value_fn` ou `action_fn`.
  Codifique o comportamento da entidade diretamente na classe, via `@property` e
  constantes `_attr_*` de nível de classe.
- O motivo: cada entidade é um contrato distinto; misturá-las em uma classe
  genérica esconde o contrato atrás de indireção e desestimula o refinamento por
  entidade (ícones, atributos de estado, lógica própria).
- **Tudo o que descreve a entidade fica na classe dela**, inclusive o ícone
  (`_attr_icon`, ou uma propriedade `icon` quando ele acompanha o estado). Só o
  nome e os textos de estado ficam em `translations/`, um por idioma.

## Nomenclatura

- Classes públicas têm o prefixo `Metragen`.
- Entidades concretas de plataforma terminam com o tipo da entidade:
  `MetragenReadingSensor`, `MetragenMonthlyCostSensor`.
- Classes de exceção terminam com `Error`: `MetragenApiClientError`,
  `…CommunicationError`, `…AuthenticationError`, `…SessionExpiredError`.
- Atributos e funções privados têm o prefixo `_`.

## Tipagem

**Tipagem estrita. Sem genéricos, sem `Any`.** O mypy (`uv run mypy`) impõe isso.

Proibidos: `typing.Any`, `object` como tipo de valor, `dict` / `list` / `tuple` /
`set` sem parâmetros, `dict[str, Any]`, `Mapping[str, Any]`.

Obrigatórios:

- Dataclasses imutáveis para os modelos e `TypedDict` para o que é JSON de
  verdade (veja "Modelos").
- Aliases `type` nomeados para estruturas recursivas / compartilhadas —
  `JsonPrimitive`, `JsonValue`, `JsonObject` em `models/json_types.py`.
- `frozenset[str]` / `tuple[str, ...]` para coleções fixas de strings.
- `cast("TypedDictName", value)` nas fronteiras com o framework do HA que nos
  entregam um tipo permissivo (por exemplo, `entry.data` é
  `MappingProxyType[str, Any]`).

Ao estreitar a assinatura de um callback fornecido pelo HA (por exemplo,
`async_step_user`), o mypy reporta `[override]` (violação de Liskov). Adicione
`# type: ignore[override]` com um comentário de uma linha explicando o
estreitamento deliberado — veja o `config_flow.py` para o exemplo canônico.

## Propriedades e `__init__`

- **Um valor fixo é uma constante `_attr_*` da classe; um valor que pode mudar é
  uma `@property`.** `translation_key`, `icon`, `device_class`, `state_class` e
  `entity_category` são constantes; `unique_id`, `device_info`, `available`, o
  estado e os atributos são properties.
- **Nunca atribua `_attr_*` no `__init__` nem em um método.** O estado que a
  própria entidade guarda é um campo privado lido por uma property.
- Quando o corpo do `__init__` só chamaria `super().__init__(...)`, omita o
  `__init__` por completo e deixe o Python herdar o da classe pai.

## Imports

- Sem `from __future__ import annotations`. O Python 3.14 só avalia as anotações
  quando elas são lidas, então um nome importado sob `TYPE_CHECKING` dispensa
  aspas. As aspas permanecem em `cast("Name", value)` e nos colchetes de uma
  classe base.
- Imports relativos (`from .module import …`, `from ..models import …`) são o
  padrão, e o `TID252` é ignorado no projeto inteiro.
- Mova os imports usados apenas para tipagem para um bloco `TYPE_CHECKING`
  (Ruff `TC001`/`TC003`).
- Comentários `noqa` são reservados a restrições inevitáveis do framework (por
  exemplo, `# noqa: ARG001` para parâmetros de callback do HA que precisam
  existir mas ficam sem uso). Documente o motivo na própria linha quando não for
  óbvio. Nunca silencie uma regra para "agradar o ruff" — corrija o código.

## Docstrings

- Toda classe, função e método públicos (inclusive `@property`) e todo
  `__init__` têm docstring. O Ruff exige isso por `D102`/`D107`.
- Docstrings são escritas em pt-BR. A regra `D401` do Ruff só conhece verbos em
  inglês e pode disparar por engano em uma primeira palavra portuguesa parecida
  com um verbo inglês ("Converte", "Helper"); reescreva a frase em vez de
  desligar a regra.
- Uma única frase costuma bastar. Descreva o *contrato* ou o *porquê*, não a
  implementação óbvia.
- Docstring de módulo no topo de todo arquivo `.py`.
- Evite repetir o tipo — a assinatura já faz isso.

## Comentários

- O padrão é **não comentar**. Adicione um comentário só quando o *porquê* não
  for óbvio pelo código: uma restrição oculta, um contorno, um invariante sutil
  ou uma sobreposição deliberada do sistema de tipos.
- Nunca descreva *o que* o código faz — identificadores bem nomeados cuidam
  disso.
- **Nada de divisores de seção** como `# --- API payloads ---` para agrupar
  declarações relacionadas. Se um arquivo tem tantas seções que você sente
  falta de separadores visuais, divida-o em vários arquivos.

## Logging

- Cada módulo usa o `LOGGER` do pacote, definido em `const.py`
  (`LOGGER: Logger = getLogger(__package__)`); nunca chame
  `logging.getLogger(...)` de forma avulsa.
- As mensagens de log são escritas em inglês (veja "Idioma").
- Use **formatação `%` preguiçosa**, nunca f-strings — elas forçam a
  interpolação mesmo quando o nível está filtrado:

  ```python
  LOGGER.warning("Refresh failed: %s", exception)   # ✓
  LOGGER.warning(f"Refresh failed: {exception}")    # ✗
  ```

- Níveis:
  - `debug` — o que se repete a cada consulta: resumos, linhas ignoradas e falhas
    dentro do período de tolerância. Depois dele, o próprio coordinator registra a
    falha uma vez, e a volta também.
  - `info` — eventos únicos do ciclo de vida.
  - `warning` — uma condição recuperável que o usuário precisa conhecer e que não se
    repete a cada consulta.
  - `error` / `exception` — irrecuperável no ciclo atual; use `exception` com
    exceções capturadas dentro de blocos `except` para ter o traceback
    completo.
- Nunca registre segredos, nem URLs, formulários ou respostas inteiras. Quando a
  exceção original pode citá-los, levante a nossa com `from None`: com
  `from exception` o traceback ainda os imprime.
- O que os diagnósticos escondem também não vai para o log, a começar pelo código
  do medidor: os usuários anexam os dois a issues públicas.

## Mensagens de erro

- Formato: `"Failed to <verb> <object>: <cause>"`, em que `<cause>` é a exceção
  ou um motivo curto. Mantenha-as curtas e fáceis de achar com grep.
- As exceções próprias seguem a mesma hierarquia:
  `MetragenApiClientError` (base) → `…CommunicationError` (timeout, conexão, DNS,
  status HTTP de erro), `…AuthenticationError` (só o formulário de login recusando
  as credenciais) e `…SessionExpiredError` (o portal respondeu como a quem não
  entrou). Encapsule os erros brutos na fronteira do cliente da API, inclusive os da
  leitura das respostas; tudo acima só captura a hierarquia própria.
- As mensagens citam o endpoint, nunca a URL completa, e dizem o motivo mesmo quando
  a exceção original não tem texto, como num timeout.

## Coordinator e dados de runtime

- Todo o estado da API passa por `entry.runtime_data: MetragenData`
  (`models/runtime_data.py`), que guarda só o que as entidades e os diagnósticos
  leem. Nunca guarde estado da integração em `hass.data`.
- O `MetragenPortalCoordinator` é tipado com o seu payload
  (`DataUpdateCoordinator["MetragenPayload"]`) e recebe a entry e o cliente no
  construtor. Ele usa `always_update=False`, porque os medidores se comparam por
  valor.
- Mapeamento de erros dentro de `_async_update_data`:
  - Erros do cliente devolvem os últimos dados conhecidos durante
    `FAILURE_GRACE_PERIOD` (24 h) e só viram `UpdateFailed` depois disso.
  - Erros de autenticação → `ConfigEntryAuthFailed` — o HA cancela as próximas
    atualizações e inicia o fluxo `SOURCE_REAUTH`.
  - Os dois levam uma `translation_key`, porque aparecem na página da integração.

## Config / opções / diagnóstico

- O `config_flow.py` contém os passos `user`, `reauth`, `reauth_confirm` e
  `reconfigure`, todos compartilhando um único `_async_validate` e o formulário de
  `flows/credentials_schema.py`.
- O `flows/options_flow.py` contém o `MetragenOptionsFlow`, um
  `OptionsFlowWithReload`. Não registre um update listener: junto com o
  `async_update_reload_and_abort` ele recarrega a entry duas vezes. Novas chaves de
  opção entram no TypedDict `MetragenOptionsData`, em
  `models/config/options_data.py`; o formulário grava números com casas decimais.
- Não há plataforma de reparos. Ela só entra junto com um problema real que a
  integração detecte: `repairs.py` com o `async_create_fix_flow` e as strings da
  issue em `issues.<issue_id>` nos arquivos de tradução.
- O `diagnostics.py` retorna `MetragenDiagnosticsPayload`, sem o título da entry, que
  é o login, e funciona também numa entry que falhou ao carregar. As chaves sensíveis
  entram na constante `TO_REDACT: frozenset[str]`.

## Traduções

- Dois locales: `en.json` e `pt-BR.json`. O `tests/test_translations.py`
  parametriza sobre todos os locales e falha se os conjuntos de chaves
  aninhadas divergirem.
- As strings de opções ficam em `options.step.init`; as de fluxo, em
  `config.step.<step_id>`; os nomes de entidades, em
  `entity.<platform>.<key>.name`; os de dispositivos, em `device.<key>.name`; os
  erros exibidos ao usuário, em `exceptions.<key>.message`. Todo campo de formulário
  tem uma `data_description`.
- Os nomes em `device` e o de `monthly_cost` também dão nome às séries de
  estatísticas. O `tests/test_compatibility.py` os fixa.

## Requisitos de publicação no HACS

O [Home Assistant Autopilot](https://github.com/marketplace/actions/home-assistant-autopilot) valida o
formato do repositório a cada push: o `hassfest`, as checagens de catálogo do
[Home Assistant Marketplace](https://contributors.home-assistant.io/marketplace/), o `hacs.json` e
as versões que ele declara. O [HACS action](https://hacs.xyz/docs/publish/action)
oficial e o [hassfest](https://developers.home-assistant.io/blog/2020/04/16/hassfest/)
também rodam como jobs próprios no `ci.yml`, sem chaves `ignore`, porque o
catálogo padrão do HACS pede os runs deles na submissão. Todas as checagens
precisam ficar verdes:

- **Uma integração por repositório**, localizada em
  `custom_components/<domain>/`.
- O `manifest.json` deve declarar `domain`, `name`, `version`, `documentation`,
  `issue_tracker`, `codeowners`. A chave `version` é **obrigatória em
  integrações custom** (omita-a apenas em integrações do core) e precisa ser
  interpretável como `AwesomeVersion` — CalVer ou SemVer.
- O `manifest.json` também declara `integration_type`. JSON não aceita
  comentários, então a escolha fica registrada aqui: esta integração usa `hub`
  porque uma config entry representa uma conta do portal que expõe um
  dispositivo por medidor.
- O `hacs.json`, na raiz do repositório, fixa o core mínimo do HA pela chave
  `homeassistant`, igual à do `pyproject.toml` (veja o `CLAUDE.md`).
- O `hacs.json` declara `"country": ["BR"]` (ISO 3166-1 alpha-2). Quem define
  um país nas opções do HACS deixa de ver repositórios marcados para outros
  países; a Metragen só atende condomínios brasileiros, então a chave evita
  ruído nas lojas dos demais países. É ela também que define o pt-BR como
  idioma do repositório (veja "Idioma").
- Os assets da marca ficam em `custom_components/<domain>/brand/` — `icon.png`
  (256×256) e `icon@2x.png` (512×512); nenhum `logo.png` é distribuído porque
  o Home Assistant recai no ícone para ele, e a única arte horizontal que a
  Metragen publica (258×51) é pequena demais para ampliar. O Home Assistant
  2026.3+ serve o diretório direto da integração, antes do CDN do
  [home-assistant/brands](https://github.com/home-assistant/brands), então não
  é preciso submeter nada ao brands. O diretório só aceita as imagens que o
  Home Assistant usa: o hassfest rejeita qualquer outro arquivo nele. A origem
  é o símbolo que a Metragen publica em
  `https://metragen.com.br/wp-content/uploads/2022/08/metragen-favicon.png`
  (PNG 800×800 com transparência), redimensionado com filtro Lanczos.
- Um `README.md` na raiz do repositório é obrigatório; o HACS o exibe como a
  descrição da integração. O cabeçalho dele segue o layout abaixo.

O [release-autopilot](https://github.com/roquerodrigo/release-autopilot) marca
as releases a cada merge do pull request de release na `main`; o HACS exibe aos
usuários as cinco releases mais recentes do GitHub, então mantenha o changelog
fácil de buscar.

## Cabeçalho do README

O `README.md` abre com o título (o `name` do `hacs.json`) e, logo abaixo, os
badges e o botão do My Home Assistant entre os marcadores de exclusão do
Home Assistant Marketplace. O GitHub esconde os comentários HTML, e o
Marketplace omite o que fica entre eles. Não há separador `---` depois do
cabeçalho.

```markdown
# <Título>

<!-- ha-marketplace:exclude-start -->
[![CI](https://github.com/roquerodrigo/<repo>/actions/workflows/ci.yml/badge.svg)](https://github.com/roquerodrigo/<repo>/actions/workflows/ci.yml)
[![GitHub release](https://img.shields.io/github/v/release/roquerodrigo/<repo>)](https://github.com/roquerodrigo/<repo>/releases/latest)
[![Sponsor](https://img.shields.io/badge/Sponsor-%E2%9D%A4-db61a2?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/roquerodrigo)

[![Abra a sua instância do Home Assistant e o repositório no Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=roquerodrigo&repository=<repo>&category=integration)
<!-- ha-marketplace:exclude-end -->
```

- `owner=` é sempre `roquerodrigo`; `repository=` é o nome do repositório.
- O botão usa a imagem do Marketplace com o redirect `hacs_repository`, que
  abre o HACS antes do Home Assistant 2026.11 e o Marketplace a partir dele.
- Instalação, Contribuindo e Licença também ficam entre marcadores de
  exclusão: a página do Marketplace já tem o botão de instalar. A seção
  "Apoie o projeto" continua visível.
- O Marketplace não gera ids para os títulos, então o texto visível nunca
  depende de um link para âncora da própria página.

## Quality scale

- O `quality_scale.yaml` é **opcional** e este repositório não traz um. Ele só
  é exigido quando o `manifest.json` declara um nível de `quality_scale` — e,
  nesse caso, toda afirmação nele precisa ser honesta (`done` só quando a regra
  está de fato implementada; use `todo`/`exempt` caso contrário).
- O objetivo é aplicar as [regras Bronze/Silver/Gold](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
  pertinentes à integração; Platinum é uma aspiração, não um gate de review.

## Hooks de pre-commit

O `pre-commit` é uma dependência de desenvolvimento (`pyproject.toml`), e o
`.pre-commit-config.yaml` roda ruff format, ruff check e mypy como **hooks
locais via `uv run`**, de modo que todo commit usa exatamente as versões das
ferramentas fixadas em `pyproject.toml`/`uv.lock` — as mesmas que o CI resolve.
Nunca troque esses hooks por espelhos (`ruff-pre-commit`, `mirrors-mypy`): um
hook espelhado carrega o próprio pin de versão, que se afasta do pin do projeto
sem avisar. Instale uma vez por clone:

```bash
pre-commit install
```

O hook roda em todo commit os mesmos gates de lint do CI. Só o pule em um
`git commit --no-verify` de emergência, e rode de novo o `scripts/lint` (ou os
comandos diretos equivalentes) logo em seguida.

## Conventional commits

Todos os commits seguem o [Conventional Commits](https://www.conventionalcommits.org/),
que o `release-autopilot` interpreta para subir a versão e escrever as notas da
release e o `CHANGELOG.md`:

| Tipo | Significado | Bump |
|---|---|---|
| `feat` | Nova funcionalidade | minor |
| `fix` | Correção de bug | patch |
| `perf` | Melhoria de desempenho | patch |
| `deps` | Atualização de dependência | patch |
| `docs` | Apenas documentação | nenhum |
| `refactor` | Refatoração sem mudança de comportamento | nenhum |
| `test` | Mudança só em testes | nenhum |
| `ci` | Mudança de CI / ferramental | nenhum |
| `chore` | Qualquer outra coisa (raro) | nenhum |

- Assunto: em pt-BR, no imperativo, em minúsculas, sem ponto final. O tipo e o
  escopo ficam sempre em inglês.
- Use escopos quando ajudar:
  `fix(sensor): mapeia valores fora do enum para None`.
- Um rodapé `BREAKING CHANGE:` (ou `!` após o tipo) sobe a versão major.

## Lint e verificação

- A configuração do Ruff fica no `pyproject.toml` (`[tool.ruff]`), com
  `select = ["ALL"]`.
- A configuração do mypy fica no `pyproject.toml` (`[tool.mypy]`). Rode os dois
  com `uv run ruff check .` e `uv run mypy`.
- Após cada mudança, rode `uv run ruff format --check .`, `uv run ruff check .`,
  `uv run mypy` e `uv run pytest`. Os dois gates
  espelham o CI. O `scripts/lint` é um wrapper fino que só encadeia esses
  quatro comandos — rodá-lo ou rodar os comandos diretamente é equivalente; o
  wrapper existe para que o CI, a documentação e o hábito local tenham uma
  única fonte da verdade.
- Os testes ficam em `tests/`, espelhando o layout de produção, e o
  `tests/test_compatibility.py` fixa o contrato com as instalações existentes. O
  gate de 90 % de cobertura (`pyproject.toml`, `[tool.pytest.ini_options]`) impede
  que código sem teste entre despercebido. Quando um teste exercita um estado
  impossível sob os novos tipos, atualize-o ou remova-o — nunca enfraqueça o tipo
  para satisfazer o teste.
