# Changelog

## [0.2.0](https://github.com/roquerodrigo/ha-metragen/compare/v0.1.5...v0.2.0) (2026-12-26)

Esta versão exige o Home Assistant 2026.12.3, recupera meses ausentes nas estatísticas e melhora o tratamento de falhas do portal.

### Mudanças incompatíveis

- A versão mínima do Home Assistant passa a ser a 2026.12.3; atualize o Home Assistant antes de instalar esta versão. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))

### Melhorias

- Correções feitas pelo portal no ano atual ou no anterior passam a atualizar as estatísticas, preservando ajustes manuais nos meses não alterados. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- O consumo anual passa a aparecer como desconhecido quando falta o consumo de algum mês do ano. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- Os formulários de configuração e de opções passam a explicar cada campo. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- As mensagens de erro de consulta passam a ser traduzidas, e falhas temporárias do portal deixam de repetir avisos no log. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- O sensor de leitura passa a expor o atributo `icon`. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- A integração passa a declarar suas categorias, de medição de água e de energia, e a conexão com a nuvem. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))

### Correções

- Meses publicados com atraso ou enquanto o Home Assistant estava desligado, inclusive dezembro, agora entram nas estatísticas. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- Um valor não informado pelo portal aparece como desconhecido, e não como zero, e fica fora das estatísticas até ser publicado. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- Uma linha ilegível nos dados do portal é ignorada sem impedir a leitura das demais. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- Um medidor repetido no mesmo mês não é mais somado em duplicidade no consumo anual. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- No começo do ano, um medidor ainda sem leitura não fica mais indisponível só porque outro já tem a sua. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- Respostas vazias do portal não apagam mais as leituras conhecidas, e os sensores mantêm os últimos valores por até 24 horas. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- Uma falha do portal após um login aceito não pede mais a senha novamente; a integração continua tentando. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- A configuração agora recusa um login aceito pelo portal que não mostra as leituras, e explica o problema. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- Alterar a senha ou as opções recarrega a integração uma única vez. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- É possível excluir um medidor antigo com a integração parada, e um medidor excluído que volta ao portal recupera os sensores. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- O código do medidor não aparece mais no log. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))
- O diagnóstico agora pode ser baixado mesmo quando a integração não carregou. ([#44](https://github.com/roquerodrigo/ha-metragen/pull/44))

## [0.1.5](https://github.com/roquerodrigo/ha-metragen/compare/v0.1.4...v0.1.5) (2026-11-27)

### Melhorias

- O README foi reescrito para quem usa a integração, com configuração, entidades de cada medidor, uso do histórico mensal no painel de Energia, solução de problemas e limitações conhecidas. ([#34](https://github.com/roquerodrigo/ha-metragen/pull/34))

### Correções

- O diretório de imagens da integração agora contém apenas as imagens aceitas pelo Home Assistant, o que evita a recusa da validação do catálogo padrão do HACS. ([#37](https://github.com/roquerodrigo/ha-metragen/pull/37))

## [0.1.4](https://github.com/roquerodrigo/ha-metragen/compare/v0.1.3...v0.1.4) (2026-11-24)

### Correções

- O diagnóstico deixa de expor o login da conta e o código dos medidores; os medidores passam a ser identificados pela posição. ([#32](https://github.com/roquerodrigo/ha-metragen/pull/32))
- A validação de credenciais no fluxo de configuração passa a fechar a sessão HTTP que abre, em vez de deixá-la aberta até o Home Assistant parar. ([#32](https://github.com/roquerodrigo/ha-metragen/pull/32))

## [0.1.3](https://github.com/roquerodrigo/ha-metragen/compare/v0.1.2...v0.1.3) (2026-10-31)

Apenas manutenção interna, sem mudanças para quem usa o projeto.

## [0.1.2](https://github.com/roquerodrigo/ha-metragen/compare/v0.1.1...v0.1.2) (2026-09-20)


### Documentação

* adota o português do Brasil como idioma do repositório ([2d63a42](https://github.com/roquerodrigo/ha-metragen/commit/2d63a42307606ebe085a754d79ef49cb8c5887e7))
* aponta o crédito do template para o ha-integration-blueprint ([aae5414](https://github.com/roquerodrigo/ha-metragen/commit/aae541464037374da8fa13f726c83156bcc10371))


### Integração contínua

* **release:** anexa o zip do HACS à release ([9f64498](https://github.com/roquerodrigo/ha-metragen/commit/9f64498b8357831be4f997b860164025f336f832))
* **release:** anexa o zip do HACS à release ([a2c0757](https://github.com/roquerodrigo/ha-metragen/commit/a2c07576441ccb087bf93bff0de1bf4215d9811d))


### Testes

* atualiza os fixtures e os exemplos do README ([aaa72b2](https://github.com/roquerodrigo/ha-metragen/commit/aaa72b2526e4542dfc7dcdad60d8b92dd08c0c98))

## [0.1.1](https://github.com/roquerodrigo/ha-metragen/compare/v0.1.0...v0.1.1) (2026-09-13)


### Features

* add Metragen water and gas metering integration ([d1fdc35](https://github.com/roquerodrigo/ha-metragen/commit/d1fdc35097ac85a9a45479b7a30cd699501f2de5))

## Changelog
