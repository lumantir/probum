# Um recibo para cada resposta

### Por que uma decisão tomada com IA precisa de uma prova que até quem desconfia de você consiga conferir

*Lumantir · texto de proposta · rascunho de 7 de dezembro de 2026*

---

## 1. A reunião, dois anos depois

Uma prefeitura cancela um contrato de fornecimento. A decisão se apoia num parecer, e parte desse parecer foi escrita
por um modelo de linguagem. Um analista colou o contrato numa janela de chat e perguntou se o fornecedor tinha
descumprido a cláusula de reajuste. Leu a resposta, concordou e mandou para o diretor, que assinou.

Dois anos depois, o fornecedor entra na Justiça. O advogado da prefeitura precisa responder a perguntas simples. Que
modelo fez aquela análise? Qual versão? O que exatamente foi perguntado? Ele leu o contrato assinado ou a minuta com a
cláusula antiga? Quem decidiu que a resposta era boa o bastante para virar ato, e seguindo qual regra interna?

Ninguém sabe. O histórico do chat ficou numa conta pessoal que já não existe. O analista saiu. O modelo foi trocado
duas vezes. O diretor lembra de "um relatório de IA". A prefeitura ainda pode defender que a decisão estava certa, mas
já não consegue mostrar como ela foi tomada.

Isso não é um caso raro. É o que acontece hoje, por padrão, em hospitais, bancos, tribunais, redações e órgãos
públicos. As respostas de IA estão entrando nas decisões mais depressa do que alguém consegue registrá-las. Quando a
decisão é contestada, e decisões importantes sempre são, a instituição descobre que justamente o dado mais relevante
não deixou nenhum rastro que ela consiga sustentar.

## 2. A tese

> **Decisão tomada com IA e sem recibo é decisão que ninguém consegue defender.**

Defender uma decisão não exige provar que a IA acertou. Exige mostrar o que foi perguntado, o que voltou, em que
documentos aquilo se baseou, quando foi e quem assumiu a responsabilidade de usar. São fatos sobre o processo, não
opiniões sobre a resposta. Dá para registrá-los no momento em que a resposta é usada, a custo baixo, de um jeito que
qualquer pessoa confira depois sem precisar confiar em quem registrou.

O Probum é uma ferramenta aberta que faz exatamente isso. Para cada resposta de IA usada numa decisão, ele escreve um
recibo: um registro pequeno e assinado que se compromete com a pergunta, os documentos, a resposta, o modelo, o
horário, quem aprovou e a política. Tudo acontece na máquina da própria instituição. Não exige conta nem servidor
nosso, e funciona sem internet.

## 3. O que é um recibo

Um recibo é um documento JSON curto. Ele traz:

- **o modelo**: quem o serviu, o nome pedido e a versão exata que o fornecedor informou na resposta;
- **o hash da pergunta**, o de **cada documento** entregue ao modelo e o da **resposta**;
- **o horário** em que foi emitido;
- **quem aprovou** o uso da resposta;
- **qual política** vale para esse uso, se quiser com o hash do texto da política;
- **o hash do recibo anterior**;
- **uma assinatura digital** sobre tudo isso, feita com uma chave que nunca sai da instituição.

O conteúdo em si nunca entra no recibo. Um hash é uma impressão digital: uma sequência de 64 caracteres calculada a
partir de um arquivo. O mesmo arquivo sempre dá a mesma impressão, e mudar um único byte gera outra completamente
diferente. Não dá para reconstruir o arquivo a partir dela. Por isso o recibo pode ir para um auditor, um juiz ou um
jornalista sem revelar uma palavra do prontuário, do contrato ou da resposta.

Os originais ficam onde já estão, sob as regras de guarda da própria instituição. O Probum pode guardar cópias exatas
do que calculou numa pasta local, porque o recibo só tem valor se, mais tarde, alguém puder apresentar os originais e
mostrar que batem.

## 4. Três propriedades

**Integridade.** Quem tem o recibo e os arquivos originais recalcula as impressões. Se o contrato apresentado no
processo for diferente do que o modelo leu, nem que seja por uma letra, a conferência falha. Se alguém editar o recibo
para trocar quem aprovou ou a versão do modelo, a assinatura deixa de bater.

**Ordem.** Cada recibo carrega a impressão do anterior, e assim eles formam uma corrente. Tirar um recibo do meio,
inserir um depois ou trocar dois de lugar quebra a corrente naquele ponto, e a verificação diz onde.

**Tempo, quando ancorado.** O horário escrito no recibo vem do relógio de quem emitiu, então, sozinho, ele é uma
declaração. Para virar prova, o Probum pode mandar a impressão do recibo mais novo, 32 bytes e nada além disso, para
os calendários públicos do OpenTimestamps. Eles a incluem numa transação de Bitcoin em algumas horas. A partir daí,
qualquer pessoa prova que a corrente inteira até aquele recibo já existia antes daquele bloco, com software aberto e
sem confiar em nós nem na instituição. Esse passo é opcional e só roda quando alguém pede. Sem internet, o Probum
imprime uma linha com a impressão da corrente, que pode ser publicada em qualquer lugar fora do controle da
instituição: um repositório público, um aviso ao auditor, uma carta registrada.

## 5. Conferir sem confiar

A razão de existir um recibo é que quem confere não precisa acreditar em quem emitiu. O Probum separa duas perguntas
que costumam ser confundidas.

A primeira é se o recibo é coerente por dentro: a assinatura, as impressões e os elos se sustentam? Qualquer um
responde isso só com o recibo.

A segunda é quem assinou. Um falsificador cria uma chave nova e uma corrente perfeita em segundos. Por isso cada
instituição publica uma única vez um identificador curto da sua chave, num lugar público e difícil de mudar às
escondidas: o site, o relatório anual, um anexo de contrato. Quem confere passa esse identificador em
`probum verify --expect-key`, e um recibo assinado por qualquer outra chave é recusado. Sem o identificador, o Probum
confere o recibo do mesmo jeito, mas avisa com todas as letras que não sabe dizer quem o emitiu.

A verificação é um comando, uma chamada de biblioteca ou uma ferramenta dentro de um assistente de IA. Roda na máquina
de quem confere, precisa só do recibo, dos originais e do identificador da chave, e dá um resultado claro, passou ou
falhou, para cada parte.

## 6. Onde ele entra

O Probum foi feito para sumir dentro do trabalho que já existe.

- **Uma linha em volta do cliente da API.** `client = probum.wrap(Anthropic(), approved_by=..., policy=...)` mantém o
  comportamento de sempre e deixa um recibo para cada resposta. Vale também para clientes da OpenAI, síncronos ou
  assíncronos.
- **Um comando depois do fato.** `probum seal --prompt ... --doc ... --output ...` sela arquivos que o analista já tem.
- **Uma ferramenta dentro do assistente.** Como servidor MCP, o Probum oferece "selar esta resposta" a qualquer
  assistente compatível, para que a pessoa sele a resposta no momento em que decide confiar nela.

É leve o bastante para qualquer notebook. A única dependência é uma biblioteca de criptografia padrão. Chaves,
correntes e cópias ficam numa pasta que a instituição controla.

## 7. O que o recibo não prova

Um recibo só vale se for honesto sobre os próprios limites. Estes são os do Probum.

**Ele não prova que a resposta estava certa.** O recibo prova qual resposta foi usada, com base em quê e quando. Uma
resposta errada com um recibo perfeito continua errada. O que muda é que o erro pode ser rastreado, discutido e
corrigido com base em fatos, e não em lembranças.

**Ele não prova que o modelo disse aquilo.** Hoje os fornecedores não assinam as respostas. O recibo registra o que a
instituição declara ter recebido, fixado num momento. Se um funcionário digitasse ele mesmo a "resposta da IA" e a
selasse, o recibo selaria fielmente uma mentira. O wrapper diminui esse espaço ao selar o pedido e a resposta exatos
no instante da chamada. Fechá-lo de vez depende de os fornecedores assinarem as respostas, e o formato do Probum já
deixa lugar para essa assinatura quando ela existir.

**O relógio é de quem emitiu até haver âncora.** Antes de ancorar, a instituição poderia, em tese, refazer a corrente
inteira com outros horários. Depois de ancorar, não consegue reescrever nada anterior ao ponto ancorado sem que a
diferença apareça. Quem precisa de prova forte de tempo deve ancorar com frequência fixa, por exemplo uma vez por dia.

**Cortar o fim da corrente não aparece sozinho.** Se os recibos mais novos forem apagados, o que sobra continua sendo
uma corrente válida, só que menor. São as âncoras, e as cópias da impressão da corrente guardadas por terceiros, que
tornam esse corte visível.

**"Aprovado por" é uma declaração, não uma segunda assinatura.** Nesta versão, o nome de quem aprovou faz parte do que
a instituição assina, e não é uma assinatura pessoal de quem aprovou. No wrapper de uma linha, esse nome é definido antes de cada resposta existir, então
indica quem responde por aquele uso dentro da política, e não registra a revisão de cada resposta. Chaves individuais
para quem aprova estão previstas.

**Respostas curtas podem ser adivinhadas.** Se a resposta é "sim", qualquer um calcula a impressão de "sim" e compara.
Para conteúdo curto ou previsível, o Probum oferece impressões com sal: um valor aleatório misturado em cada hash,
guardado junto com os originais e mostrado só a quem precisa conferir.

**Uma chave roubada assina qualquer coisa.** O arquivo da chave deve ter senha, cópia de segurança e ser trocado se
vazar. Ao publicar um novo identificador, os recibos da chave antiga passam a ser lidos à luz da data em que ela foi
aposentada.

**Não é parecer jurídico nem certificação.** O recibo é prova. Se ele atende a uma lei, a uma norma de auditoria ou a
um tribunal específico, isso depende de regras que o Probum não decide.

## 8. O que a instituição precisa fazer

A ferramenta só sustenta práticas que a instituição adota. Quatro pesam mais:

1. **Selar no momento do uso.** O recibo nasce quando alguém decide se apoiar numa resposta, e não é reconstruído
   depois.
2. **Publicar o identificador da chave** num lugar que a instituição não consiga editar em silêncio, e registrar cada
   troca de chave.
3. **Guardar os originais** enquanto a decisão puder ser contestada, pelas regras de guarda da própria instituição.
4. **Ancorar com regularidade**, ou publicar a impressão da corrente num lugar fora do controle da instituição.

## 9. Por que isso precisa ser aberto

Um recibo que só o programa de quem emitiu consegue ler não é prova, é mais uma promessa. O formato é uma estrutura
JSON curta e documentada, com uma regra fixa para virar bytes, e qualquer desenvolvedor escreve um verificador
independente numa tarde. O código tem licença MIT. A âncora usa um sistema público e aberto de carimbo de tempo, que
não cobra nada de quem usa. Nada no processo roda num servidor da Lumantir, e nada do trabalho da instituição chega
até nós.

É o mesmo princípio que seguimos em todo o nosso trabalho com IA em instituições: a instituição precisa conseguir
provar a qualquer pessoa o que a sua IA fez, sem depender da boa vontade de nenhum fornecedor, nem da nossa.

## 10. De volta à reunião

Repita o processo com recibos. O advogado abre a corrente e encontra o recibo 4.812. Ali estão o modelo e a versão
exata que o fornecedor informou, a impressão do contrato que o modelo leu, a impressão da resposta, o analista que
aprovou e a política em vigor. O advogado apresenta o contrato assinado, e a impressão bate. O advogado do fornecedor
apresenta a minuta com a cláusula antiga, e ela não bate. A corrente foi ancorada na mesma noite, então a data deixou
de ser questão de opinião.

A decisão ainda pode ser discutida no mérito, e é assim que deve ser. O que não se discute mais é o que aconteceu.

---

*O Probum é código aberto, com licença MIT. Código, formato e sugestões: github.com/lumantir/probum.*

*Apoie este trabalho: [lumantir.com/apoiar](https://lumantir.com/apoiar/)*
