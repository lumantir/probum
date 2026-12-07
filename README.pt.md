<p align="center"><img src="https://raw.githubusercontent.com/lumantir/.github/main/assets/olho.gif" width="88" alt="Lumantir"></p>

<h1 align="center">Probum</h1>
<p align="center"><b>Um recibo verificável para cada resposta de IA usada numa decisão.</b><br>Assinado na sua máquina, encadeado e conferível por qualquer pessoa. Da Lumantir.</p>

<p align="center"><a href="README.md">English</a> · <a href="MANIFESTO.pt.md">Manifesto</a> · <a href="docs/tese.md">Tese</a> · <a href="docs/formato.md">Formato</a></p>

---

> Decisão tomada com IA e sem recibo é decisão que ninguém consegue defender.

Quando uma resposta de IA entra numa decisão (um contrato cancelado, um pedido negado, um paciente encaminhado),
alguém vai perguntar depois o que foi perguntado ao modelo, o que ele leu, o que respondeu, qual era a versão e quem
aprovou. O Probum registra isso no momento do uso, num **recibo** pequeno e assinado. O conteúdo nunca entra no recibo; cópias
exatas do que foi calculado ficam numa pasta local, na sua máquina, a menos que você desligue.

## O que o recibo guarda

- o modelo, o nome pedido e a versão exata informada pelo fornecedor;
- o hash da pergunta, de cada documento e da resposta, **nunca o conteúdo**;
- o horário, quem aprovou e qual política vale;
- o hash do recibo anterior, formando uma corrente em que nada sai do meio nem entra depois sem quebrar;
- uma assinatura Ed25519 feita com uma chave criada e guardada na sua máquina.

Se quiser, um comando ancora a corrente nos calendários públicos do OpenTimestamps, e só 32 bytes saem da máquina. Sem
internet, tudo funciona do mesmo jeito. O formato é aberto e documentado: [docs/formato.md](docs/formato.md).

## Instalar

```
pip install probum
```

Python 3.9 ou mais novo. Uma dependência (`cryptography`). Nada roda nos nossos servidores e não existe conta.

## Usar

**Em volta do cliente da API, numa linha:**

```python
import probum
from anthropic import Anthropic          # ou: from openai import OpenAI

client = probum.wrap(Anthropic(), approved_by="ana@prefeitura.exemplo", policy="uso-ia-compras-v2")
```

Toda chamada a `messages.create` (Anthropic), `chat.completions.create` ou `responses.create` (OpenAI), síncrona ou
assíncrona, inclusive via `with_options(...)`, passa a deixar um recibo. Streaming, `.parse`, `.stream` e as funções de
resposta bruta continuam funcionando, mas avisam que não geram recibo. Os bytes exatos do pedido e da resposta ficam em
`.probum/evidence/` para a conferência posterior (`keep_evidence=False` desliga). Os documentos são lidos antes do
envio; se o selo falhar depois que a resposta chegou, sai um `probum.SealError` com a resposta em `err.response`.

No wrapper, `approved_by` indica quem responde por aquele uso dentro da política. Ele é definido antes de cada
resposta existir, então não é a revisão de cada resposta; para isso, sele pela linha de comando ou pelo MCP no momento
em que alguém aprova.

**Na linha de comando:**

```
probum init
probum seal --model claude-… --prompt pergunta.txt --doc contrato.pdf --output resposta.txt \
            --approved-by ana@prefeitura.exemplo --policy uso-ia-compras-v2 --out recibo.json
probum verify recibo.json --prompt pergunta.txt --doc contrato.pdf --output resposta.txt \
            --expect-key ed25519:5647…
probum verify-chain --expect-key ed25519:5647…
probum anchor        # opcional, precisa de internet
probum head          # sem internet: uma linha para publicar onde quiser
```

**Num assistente de IA (MCP):** `probum mcp` oferece as ferramentas `seal_answer` ("selar esta resposta"),
`verify_receipt`, `chain_status` e `anchor_chain`.

## Ver falhar

```
probum demo
```

Ele sela uma resposta sobre um contrato, confere (`VERIFIED`), muda **um byte** do contrato ("12 months" vira
"14 months") e confere de novo (`FAILED`, apontando o documento).

## Conferir sem confiar em quem emitiu

Qualquer pessoa confere um recibo com o recibo, os arquivos originais e o **identificador da chave** de quem emitiu. A
instituição publica esse identificador uma vez, num lugar público (site, relatório anual, anexo de contrato). O
`verify` só diz `VERIFIED` quando a chave foi fixada com `--expect-key`. Sem isso, ele confere a coerência e responde
`CONSISTENT (issuer not pinned)`, porque qualquer um consegue assinar com uma chave nova. Ele também avisa quais
originais não foram entregues e por isso não foram conferidos.

## O que ele não prova

O Probum prova **integridade e tempo, não verdade**. Ele mostra qual resposta foi usada, com base em quê e quando. Não
mostra que a resposta estava certa nem que o modelo de fato a produziu, porque os fornecedores ainda não assinam as
respostas. Antes da âncora, o horário é o do relógio de quem emitiu, e um corte no fim da corrente não aparece.
Respostas curtas podem ser adivinhadas pelo hash, a menos que se use `--salted`. O `approved_by` é assinado pela
instituição, não pela pessoa que aprovou. A lista completa está na
[tese](docs/tese.md#7-o-que-o-recibo-não-prova).

## A família

O Probum é um dos cinco projetos abertos da Lumantir sobre quem controla a IA de uma instituição: **VelumOS** (o que
sai), **Dominium** (o diagnóstico), **Capistrum** (o que o agente faz), **Probum** (o que se prova) e **Archivum** (o
que fica).

## Apoie

O Probum tem licença MIT e roda inteiro na sua máquina. Se ele for útil para você, apoie o trabalho em
[lumantir.com/apoiar](https://lumantir.com/apoiar/).

---

<p align="center">
<a href="https://lumantir.com">lumantir.com</a> · <a href="mailto:contact@lumantir.com">contact@lumantir.com</a> · Licença MIT
</p>
