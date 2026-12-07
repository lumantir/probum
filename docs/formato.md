# Formato do recibo `probum/0.1`

Este texto basta para escrever um verificador independente em qualquer linguagem. [English](format.md), com o
vetor de teste completo.

## 1. O recibo

Um objeto JSON com estes campos, todos obrigatórios. Alguns aceitam `null`.

| Campo | Tipo | Significado |
|---|---|---|
| `format` | texto | Sempre `"probum/0.1"` nesta versão. |
| `seq` | inteiro | Posição na corrente, começando em `0`. |
| `prev` | texto ou null | Id do recibo anterior (SHA-256 em hex minúsculo); `null` no recibo 0. |
| `issued_at` | texto | Horário UTC, `AAAA-MM-DDTHH:MM:SSZ`, do relógio de quem emitiu. |
| `model` | objeto | `provider`, `name` (o pedido) e `version` (a informada pelo fornecedor). |
| `prompt` | compromisso | Compromisso com os bytes exatos da pergunta. |
| `documents` | lista de compromissos | Um por documento entregue ao modelo, com `label` (nome do arquivo) opcional. |
| `output` | compromisso | Compromisso com os bytes exatos da resposta. |
| `approved_by` | texto ou null | Quem aprovou o uso da resposta. É uma declaração assinada por quem emitiu. |
| `policy` | objeto ou null | `id` e, se quiser, o compromisso com o texto da política. |
| `signer` | objeto | `alg` = `"ed25519"`, `key` = chave pública de 32 bytes em base64url sem `=`, `key_id`. |
| `sig` | texto | Assinatura Ed25519 em base64url sem `=`. |

Um **compromisso** é um objeto com `sha256`, o SHA-256 do conteúdo em hex minúsculo. Com `"salted": true`, é o
SHA-256 de `sal || conteúdo`, em que o sal tem 32 bytes aleatórios e **não** fica no recibo. Ele fica com os originais,
num arquivo de "aberturas", e só vai para quem precisa conferir.

`key_id` é `"ed25519:"` seguido dos 32 primeiros caracteres hex do SHA-256 da chave pública. É isso que a instituição
publica para que quem confere possa fixá-la.

## 2. Bytes canônicos

Assinatura e id são calculados sobre os **bytes canônicos**: chaves em ordem, sem espaços, separadores `,` e `:`,
texto em UTF-8 e sem números com casa decimal. Para todos os valores que o formato admite, isso coincide com a RFC 8785
(JCS).

## 3. Assinatura, id e corrente

- A assinatura cobre os bytes canônicos do recibo **sem** o campo `sig`.
- O id do recibo é o SHA-256 dos bytes canônicos do recibo **completo**. Um recibo exportado (`probum export N`)
  tem exatamente esses bytes, então `sha256sum recibo.json` mostra o id.
- `chain.jsonl` tem um recibo por linha, terminando em `\n` (nunca `\r\n`), do mais antigo ao mais novo. A corrente
  vale quando cada linha *n* tem assinatura válida, `seq == n`, `prev` igual ao id da linha anterior e a mesma chave
  das demais.
- A corrente sozinha não mostra se recibos foram **cortados do fim**. Para isso existem as âncoras e as cópias do id
  mais recente guardadas por terceiros.

## 4. Âncoras

Uma âncora é uma prova OpenTimestamps (`.ots`) do arquivo do recibo mais recente, guardada em `anchors/`, fora da
corrente. Só os 32 bytes do id saem da máquina. Para conferir com o cliente oficial: `ots upgrade arquivo.json.ots`
e depois `ots verify arquivo.json.ots`.

## 5. Conferir, passo a passo

1. Recalcule o conteúdo assinado e confira `sig` com `signer.key`.
2. Confira se `signer.key_id` corresponde à chave e é igual ao identificador publicado pela instituição.
3. Para cada original que você tem, calcule o SHA-256 (com o sal, se houver) e compare.
4. Se quiser, confira se o id aparece na corrente e se uma âncora o cobre.

O vetor de teste com todos os valores esperados está em [`format.md`](format.md#7-test-vector) e em
[`tests/vectors/v0.1.json`](../tests/vectors/v0.1.json).
