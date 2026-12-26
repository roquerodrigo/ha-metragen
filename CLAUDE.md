# CLAUDE.md

Orientações para agentes do Claude Code (claude.ai/code) que trabalham neste repositório.

## Sempre leia o `CODE_STYLE.md` primeiro

Antes de criar, renomear ou reestruturar qualquer arquivo/classe/função, **leia o [`CODE_STYLE.md`](./CODE_STYLE.md)**. Ele é a única fonte da verdade para as convenções: idioma, organização de arquivos, nomenclatura, tipagem, properties vs `__init__`, imports, docstrings, comentários, padrão do coordinator, layout de diagnóstico, traduções, fluxo de lint.

Para os assuntos voltados ao usuário (configuração, entidades, histórico e painel de Energia), veja o [`README.md`](./README.md). O ambiente de desenvolvimento, os comandos e a lista de CI ficam no [`CONTRIBUTING.md`](./CONTRIBUTING.md).

Este arquivo evita, de propósito, repetir essas regras — ele só acrescenta:

1. O fluxo de verificação que os agentes devem rodar após cada mudança.
2. O raciocínio de arquitetura que não fica óbvio só pelo `CODE_STYLE.md`.

## Idioma

O `hacs.json` declara `"country": ["BR"]`, então o pt-BR é o idioma deste repositório: documentação, docstrings, comentários, mensagens de commit, títulos e descrições de PR, changelog e toda comunicação pública. O código continua em inglês — identificadores, nomes de branch, mensagens de log e o tipo/escopo do Conventional Commit —, e os termos nativos do portal (`Medidor`, `Leitura`, `AreaMorador`, `FiltroAno`) nunca são traduzidos. Os detalhes estão na seção "Idioma" do `CODE_STYLE.md`.

## Origem

Este repositório foi gerado a partir do [`ha-integration-blueprint`](https://github.com/roquerodrigo/ha-integration-blueprint). A cópia foi única e unidirecional: convenções, CI e ferramental evoluem aqui de forma independente, e mudanças do blueprint só chegam se alguém as portar à mão.

## Fluxo de verificação

**Após cada mudança de código, rode sempre o lint e depois os testes, nessa ordem, antes de dar a tarefa por concluída. Rode o `scripts/lint` (um wrapper fino que só encadeia os quatro comandos) ou rode-os diretamente:**

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

- O lint roda `ruff format`, `ruff check` e `mypy` — todos configurados no `pyproject.toml`. Corrija qualquer falha e rode de novo antes de seguir.
- O `pytest` impõe um **gate de 90 % de cobertura** (`--cov-fail-under` no `pyproject.toml`).

Os dois gates espelham o CI (`.github/workflows/ci.yml`). Só pule isso quando a mudança literalmente não puder afetar o lint nem os testes (ex.: edições apenas no README).

## Versão do Home Assistant

O repositório usa sempre a versão **estável mais recente** do Home Assistant. Confira o PyPI e suba a versão antes de qualquer outra mudança. Ela aparece em quatro lugares que precisam ser iguais, e o `tests/test_versions.py` falha quando não são:

1. `homeassistant==<X.Y.Z>` no grupo `dev` do `pyproject.toml`.
2. `pytest-homeassistant[bluetooth]==<X.Y.Z>` no mesmo grupo. O Home Assistant publica o harness com o próprio número de versão. O extra `bluetooth` fixa o `habluetooth`, que o harness altera: sem ele, um lock novo resolve uma versão incompatível e todos os testes falham.
3. `"homeassistant": "<X.Y.Z>"` no `hacs.json`, o mínimo que o usuário precisa ter.
4. `ghcr.io/home-assistant/home-assistant:<X.Y.Z>` no `compose.yaml`, o container de testes manuais.

O `pytest` e o `pytest-asyncio` não são fixados diretamente, porque o harness já os fixa; o `pytest-cov` é, porque o harness não o traz. O Dependabot propõe o core e o harness num único PR, que fica vermelho até os outros dois acompanharem.

## Contrato com as instalações existentes

O `tests/test_compatibility.py` fixa o que não pode mudar sem uma migração: os dados, as opções e o unique_id da entry, os unique ids e as translation keys das entidades, o identificador e o nome dos dispositivos, os estados e atributos, e os ids, a unidade, o nome e a origem das estatísticas externas. Se um desses testes falhar, o errado é a mudança, não o teste.

## Convenções que não ficam óbvias pelo código

A integração segue o padrão `DataUpdateCoordinator` do HA; a organização dos arquivos está no `CODE_STYLE.md`. Algumas escolhas não ficam evidentes lendo um único arquivo:

### Portal

- O portal é um site ASP.NET MVC autenticado por cookie, sem API pública. O `api/client.py` é dono de todo o protocolo: o formulário de login do morador (`Portal/AcessoAoPortal`, código ou e-mail mais senha — não o formulário `UserName`/`Password` em `/metragen/`, que é o login da administração), a seleção de ano no servidor (`FiltroAno`, que vale para a sessão, e por isso as consultas nunca são simultâneas) e a leitura dos grids Kendo. Nada acima de `api/` sabe de HTML, de cookies ou dos nomes dos campos.
- O cliente autentica sob demanda. Uma leitura de grid que volta com corpo vazio significa que a sessão expirou (`MetragenApiClientSessionExpiredError`): o `async_get_readings` faz login e tenta de novo uma vez. **Só o formulário de login recusado é um erro de autenticação** e abre o reauth. Um segundo corpo vazio, depois de um login aceito, tanto pode ser uma falha do portal quanto uma senha errada que ele não recusou, e nada na resposta separa os dois casos. Por isso o config flow só aceita credenciais que mostram as leituras (`no_access`), e uma entry que já existe segue a tolerância e depois explica o problema (`no_access_after_login`), sem abrir o reauth, que pararia as consultas.
- `Leitura` e `Anterior` trazem o contador em litros, como texto; `Consumodiv` e `Valordiv` já vêm em m³ e BRL. Um deles ausente é `None`, e nunca 0.
- Cada config entry recebe a própria sessão `aiohttp` de `async_create_clientsession`, para que os cookies do portal nunca caiam na sessão compartilhada; o Home Assistant a desvincula quando a entry é descarregada. A sessão que o config flow cria para testar as credenciais usa `auto_cleanup=False` e é liberada com `detach()`.

### Medidores

- O payload do coordinator é `Mapping[str, MetragenMeter]`, indexado por `MetragenMeter.key` (`<kind>_<código em slug>`). O medidor de água quente aparece nos dois tipos (`water_aq…` para a conta de água, `gas_aq…` para a cobrança do aquecimento) — é o que o portal informa, não um bug.
- O `history/readings_history.py` guarda os anos já consultados. O ano corrente é pedido a cada atualização; o anterior, na primeira atualização depois de um início e no máximo uma vez por dia, enquanto o portal responde com leituras; os mais antigos, uma vez por execução, só na primeira importação ou depois de uma ausência longa. Uma falha no ano anterior não impede a atualização, e depois dela nenhum outro ano é pedido até a próxima.
- Cada medidor mostra o ano mais recente em que tem leitura: no começo do ano, os que ainda não têm uma seguem com a do ano anterior. Um medidor que já apareceu no ano e sumiu não volta ao ano anterior, porque a leitura andaria para trás; ele fica indisponível.
- Um grid vazio não apaga as leituras já conhecidas daquele tipo. Se o portal não lista nada, ou deixa de listar tudo o que já tinha informado do ano, é uma falha, absorvida pela tolerância. Só uma conta que nunca teve medidores aceita a resposta vazia.
- De duas linhas do mesmo medidor e mês vale a última, nos sensores e nas estatísticas. Somá-las mudaria o estado das séries de custo já gravadas.
- Há um dispositivo por medidor; o nome do dispositivo vem das traduções `device.<translation_key>.name`, com o código do medidor como placeholder, escolhidas por `MetragenMeter.device_translation_key` a partir dos prefixos de código `AF`/`AQ`.
- Os medidores são descobertos dinamicamente em `sensor/__init__.py`. Medidores que o portal deixa de listar mantêm as entidades, que ficam indisponíveis; o `async_remove_config_entry_device` permite ao usuário excluí-los. Um medidor excluído que volta a ser listado recebe os sensores de volta, e por isso a plataforma confere, quando um medidor reaparece, se ele ainda tem dispositivo.

### Estatísticas

- O histórico mensal vai para as estatísticas de longo prazo, não para entidades: o `statistics/importer.py`, executado pelo coordinator após cada atualização bem-sucedida, grava `metragen:<código em slug>_<kind>` (m³, `unit_class` volume, leitura do medidor como estado) e `..._cost` (BRL) com `async_add_external_statistics`. Elas têm o nome do dispositivo do medidor (mais o nome da entidade `monthly_cost` na série de custo), para que o seletor do painel de energia leia igual à lista de dispositivos, e os metadados são reenviados a cada atualização para que os nomes acompanhem o idioma. Os ids não levam prefixo de conta de propósito: os códigos de medidor incluem o número do apartamento, e ids mais curtos foram um pedido explícito do usuário.
- A primeira importação de um medidor volta ano a ano até o portal não retornar medidores (limite `MAX_HISTORY_YEARS`). As seguintes conferem o ano corrente e o anterior, e voltam até o ano da última linha guardada quando o Home Assistant ficou mais tempo desligado.
- **Cada importação confere todos esses meses com as linhas guardadas**, e o `statistics/revision.py` devolve só as que mudam. Um mês só é recalculado quando o portal o mudou, pelo estado guardado ou em relação à consulta anterior (o estado da série de consumo é a leitura, que não denuncia um consumo corrigido); nos demais vale o que está na soma, para não desfazer um ajuste feito à mão pelo usuário. A soma é acumulada, então um mês corrigido ou publicado com atraso regrava também os seguintes. Um mês sem valor fica de fora, e mantém o que já estava guardado.
- As linhas são casadas pelo mês, e não pelo instante: o início guardado é a meia-noite local do fuso em que a linha foi gravada.
- Uma falha no ano anterior não segura os meses do ano corrente, porque ele é conferido de novo depois. A falha de um ano mais antigo adia a importação do medidor: com uma linha mais nova guardada, ele nunca mais seria procurado. Nenhuma das duas faz a atualização das entidades falhar.
- Por causa delas o `manifest.json` declara `recorder` em `dependencies`, e todo teste que configura uma entry precisa da fixture `recorder_mock` (`tests/conftest.py` também sobrescreve `mock_recorder_before_hass`).

### Erros

- O reauth dispara quando o coordinator levanta `ConfigEntryAuthFailed`. A integração não registra issues de reparos: uma issue só entra junto com o problema real que ela descreve, com o `repairs.py` e as strings em `issues.<issue_id>` nos arquivos de tradução.
