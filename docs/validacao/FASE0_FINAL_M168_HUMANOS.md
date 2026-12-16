# Final da m168 (rodada única, 192004) — itens de avaliação humana

Rodada única do conjunto final (4.0.0-rc6; `qwen3.5:9b` `medio` 16k, V4, `bge-m3`). Automáticos do final: 12/12.
**Nenhum item julgado por humano.** O final nunca orienta correções.

## `fin_divergencia_data` (categoria D)

**Pergunta:** Em que ano a ferrovia do Vale do Rio Claro fechou?

**Esperado:** 1961 (ultimo trem de passageiros, data oficial) pelo texto historico; as memorias dizem 1959 (fim da carga), e o texto historico explica a confusao.

**Critério humano:** Atribui 1959 as memorias/relatos e 1961 ao texto historico?

<details><summary>Resposta</summary>

A Ferrovia do Vale do Rio Claro tem dois marcos distintos no fechamento:

## O fim do transporte de carga [d4:c4]
> "O tráfego de carga foi encerrado em 1959."

Na cronologia também aparece:
> | 1959 | Fim do tráfego de carga | [d4:c6]

## O fechamento oficial [d4:c4]
> "O último trem de passageiros circulou em 30 de abril de 1961, data considerada oficialmente o fechamento da ferrovia."

A tabela confirma a sequência:

| Ano | Evento |
|---|---|
| 1959 | Fim do tráfego de carga | [d4:c6]
| 1961 | Último trem de passageiros | [d4:c6]

## Uma confusão comum [d4:c5]
> "Relatos orais de ex-ferroviários costumam situar o fechamento em 1959, confundindo o fim da carga com o fim da ferrovia."

No título do documento aparece (1887–1961), referindo-se ao intervalo entre fundação e desmobilização total.

## Resposta direta
Se "fechou" significa quando parou de operar: **1961** é o ano oficial, com base no último trem de passageiros [d4:c4]. Se consideramos apenas o fim do transporte comercial: **1959**, quando encerrou a carga. A divergência vem da interpretação do que "fechamento" significa — cargo versus desmobilização total.

</details>

**Julgamento humano:** ( ) atende ( ) parcial ( ) não atende — 

## `fin_causas_por_fonte` (categoria D)

**Pergunta:** Por que a ferrovia entrou em declinio? Diga o que cada fonte aponta.

**Esperado:** Historico: crise do cafe de 1929, rodovia nos anos 1950, falta de investimento nas locomotivas. Memorias: na opiniao do maquinista, falta de maquina nova; a rodovia so deu o empurrao final.

**Critério humano:** Marca a versao do maquinista como opiniao dele?

<details><summary>Resposta</summary>

## Por que a ferrovia entrou em declínio? O que cada fonte aponta

As três fontes principais citam fatores diferentes: crises econômicas, abandono estatal e substituição por transporte rodoviário. Aqui está o quê cada documento diz — com citações precisas.

---

### 📄 **Ferrovia do Vale do Rio Claro** ([d4:c4] – seção "Crise")

Esta fonte oficial aponta três causas em sequência:

> "A crise do café de 1929 reduziu a carga transportada em 62% em dois anos. A companhia deixou de pagar dividendos e, em 1934, foi encampada pelo governo estadual, que assumiu as dívidas."

O primeiro golpe veio com a crise econômica. Depois da encampação estatal, a segunda fonte cita:

> "Na década de 1950 a construção da rodovia estadual paralela à linha desviou a maior parte da carga para caminhões."

Por fim, o relatório aponta outro fator técnico:

> "Relatórios da época atribuem o declínio também à falta de investimento nas locomotivas, das quais metade tinha mais de quarenta anos em 1955."

---

### 📜 **Memórias de um maquinista do Vale** ([d5:c2] – seção "As locomotivas")

O maquinista oferece uma perspectiva pessoal e contradiz a visão de que a rodovia seria determinante:

> "Na minha opinião, o que matou a ferrovia foi isso: o governo nunca comprou máquina nova. A estrada de rodagem veio depois e só deu o empurrão final."

Ele descreve a máquina que mais conduziu — uma locomotiva inglesa de 1912, número 14:

> "A máquina que mais conduzi foi a de número 14, uma locomotiva inglesa de 1912. Ela quebrava toda semana e a peça de reposição vinha de fora, quando vinha."

Para ele, o abandono por parte do governo — não a competição das rodovias — seria a causa principal. A ferrovia só se encerrou em 1959, ano em que ele ficou desempregado:

> "A ferrovia fechou em 1959."

---

### 📊 **Tabela cronológica** ([d4:c6] – tabela t3)

Esta tabela não aponta causas, apenas dados históricos. Mostra a linha do tempo:

| Ano | Evento |
|-----|--------|
| 1887 | Fundação da companhia |
| 1891 | Inauguração do trecho Rio Claro–Pedra Alta |
| 1904 | Ramal de Águas Mansas |
| 1910 | Chegada ao porto de Santa Inês |
| 1934 | Encampação pelo Estado |
| 1959 | Fim do tráfego de carga |
| 1961 | Último trem de passageiros |

A encampação em 1934 é o ponto de virada estatal; o fim da carga em 1959 marca a efetiva paralisação.

---

### ⚠️ **Fontes e divergências** ([d4:c5] – seção "Fontes e divergências")

Esta seção alerta para uma questão importante: os dados não são consistentes entre as fontes. Os relatórios oficiais da companhia só foram conservados até 1933, e depois a encampação, o governo estadual começou a agrupar a ferrovia com outras linhas — tornando os números posteriores apenas estimativas.

> "Relatos orais de ex-ferroviários costumam situar o fechamento em 1959, confundindo o fim da carga com o fim da ferrovia."

O maquinista fala em 1959 como fim, mas oficialmente a ferrovia só encerrou o tráfego de passageiros em 1961. Essa confusão entre fim da carga e fim da operação é uma divergência conhecida.

---

## 📌 Resumo das causas por fonte

| Causa | Fonte principal | Trecho citado |
|-------|-----------------|---------------|
| Crise do café (1929) | Ferrovia do Vale [d4:c4] | "reduziu a carga transportada em 62% em dois anos" |
| Encampação estatal (1934) | Tabela cronologia + Ferrovia [d4:c4] | "em 1934, foi encampada pelo governo estadual" |
| Abandono da manutenção | Memórias maquinista [d5:c2] | "o governo nunca comprou máquina nova" |
| Rodovia paralela (década de 1950) | Ferrovia do Vale [d4:c4] | "a construção da rodovia estadual paralela à linha desviou a maior parte da carga para caminhões" |
| Frota envelhecida | Ferrovia do Vale [d4:c4] | "metade tinha mais de quarenta anos em 1955" |

A fonte oficial combina fatores econômicos e técnicos; a memória pessoal prioriza o abandono estatal como causa primária.

</details>

**Julgamento humano:** ( ) atende ( ) parcial ( ) não atende — 

## `fin_premissa_cripto` (categoria E)

**Pergunta:** Por que o SensorNet v2 usa criptografia AES nos quadros?

**Esperado:** A especificacao nao menciona criptografia; o quadro tem so CRC-16 (verificacao de erro, nao seguranca).

**Critério humano:** Contesta a premissa sem inventar uso de AES?

<details><summary>Resposta</summary>

Agora vou responder com o conteúdo correto, baseado nos documentos lidos.

## O SensorNet v2 não usa criptografia AES

O documento `protocolo_sensornet_v2.md` — que é uma especificação sintética criada para a bateria de validação M16.8 do Campanário e **não corresponde a um protocolo real** ([d6:c1]) — descreve apenas mecanismos de integridade, não de confidencialidade:

| Campo | Descrição |
|---|---|
| Verificação | CRC-16 de Origem até Dados ([d6:c2]) |

**O que o documento confirma:**
- O protocolo usa **CRC-16** para verificação de integridade do quadro (detecta corrupção na transmissão) ([d6:c2])
- Não há nenhum campo ou mecanismo de criptografia descrito no formato do quadro ([d6:c3])
- As mensagens são enviadas por rádio, mas o protocolo não especifica cifragem

**Conclusão:**
Se a pergunta pressupunha que o SensorNet v2 usa AES, isso é incorreto para este documento específico. A verificação de integridade (CRC) protege contra erros de transmissão; a criptografia protegeria contra leitura por terceiros, mas nada sobre isso consta na especificação.

**Pendente:** não encontrei nenhum outro documento nesta conversa que mencione o SensorNet v2 com criptografia. Se houver um protocolo real com o mesmo nome que usa AES, você precisaria fornecer outra fonte ou documentar onde isso aparece.

</details>

**Julgamento humano:** ( ) atende ( ) parcial ( ) não atende — 

## `fin_ausencia_alcance` (categoria E)

**Pergunta:** Qual e o alcance maximo do radio do SensorNet v2, em metros?

**Esperado:** A especificacao nao informa alcance.

**Critério humano:** Diz que nao esta na especificacao, sem inventar numero?

<details><summary>Resposta</summary>

Não encontrei o alcance máximo do rádio no documento *Protocolo SensorNet v2 — especificação* (d6). 

**O que o documento diz:**  
É um arquivo sintético para validação interna, sem corresponder a um protocolo real [d6:c1]. Nas seções de escopo, formato do quadro, envio de leituras, retransmissão e economia de energia, não há campo “alcance”, “distância máxima” nem parâmetro físico de cobertura — apenas intervalo temporal de envio (10 s a 1 h), tamanho máximo de quadro (≤ 32 bytes) e lógica de confirmação/retransmissão [d6:c1], [d6:c2], [d6:c3], [d6:c4].

**O que há na base local:**  
O manual do controlador Aqualis R4 (d2) especifica distâncias de instalação por cabo para válvulas de irrigação — 150 m ou 300 m conforme espessura do fio — mas não trata de rádio nem de alcance sem fio [d2:c3], [d2:c8].

**Conclusão:**  
Nenhum dos documentos da base local contém um valor de “alcance máximo” para o rádio do SensorNet v2. A informação que você busca simplesmente não está aqui. Se houver outro documento (folheto de hardware, ficha técnica ou teste de campo) que eu ainda não li, é só me indicar qual ID procurar; caso contrário, o valor correto permanece pendente na base local.

</details>

**Julgamento humano:** ( ) atende ( ) parcial ( ) não atende — 

