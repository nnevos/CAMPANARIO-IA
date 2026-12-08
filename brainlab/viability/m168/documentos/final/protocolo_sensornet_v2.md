# Protocolo SensorNet v2 — especificação

Especificação sintética criada para a bateria de validação M16.8 do Campanário. Não corresponde a um protocolo real.

## 1. Escopo

O SensorNet v2 define como sensores de baixo consumo enviam leituras a um concentrador por rádio. Um concentrador
atende até 64 sensores. Cada sensor tem um identificador de 16 bits; o identificador 0x0000 é reservado ao
concentrador e 0xFFFF é usado para mensagens de difusão.

## 2. Formato do quadro

| Campo | Tamanho | Descrição |
|---|---|---|
| Início | 1 byte | Sempre 0x7E |
| Origem | 2 bytes | Identificador do remetente |
| Tipo | 1 byte | 0x01 leitura, 0x02 confirmação, 0x03 alarme, 0x04 configuração |
| Sequência | 1 byte | Contador de 0 a 255, que volta a 0 depois de 255 |
| Dados | 0 a 32 bytes | Conteúdo, conforme o tipo |
| Verificação | 2 bytes | CRC-16 de Origem até Dados |

Quadros com mais de 32 bytes de dados são inválidos e descartados sem confirmação.

## 3. Envio de leituras

Um sensor envia uma leitura (tipo 0x01) a cada intervalo configurado, entre 10 segundos e 1 hora. O concentrador
responde com uma confirmação (tipo 0x02) contendo o mesmo número de sequência.

### 3.1 Retransmissão

Se a confirmação não chegar em 2 segundos, o sensor retransmite o mesmo quadro, com o mesmo número de sequência, até
3 vezes. Depois da terceira retransmissão sem confirmação, o sensor descarta a leitura e aguarda o próximo intervalo.

### 3.2 Exceção dos alarmes

Alarmes (tipo 0x03) não seguem a regra 3.1: um alarme é retransmitido até receber confirmação, sem limite de
tentativas, com intervalo de 5 segundos entre elas. Enquanto houver alarme pendente, o sensor não envia leituras.

## 4. Duplicatas

O concentrador considera duplicado um quadro com a mesma origem e o mesmo número de sequência de um quadro recebido
nos últimos 60 segundos. Quadros duplicados são confirmados de novo, mas não são registrados outra vez.

## 5. Configuração

Mensagens de configuração (tipo 0x04) só são aceitas pelo sensor se vierem da origem 0x0000. Uma configuração pode
alterar o intervalo de leitura e o limite de alarme. A configuração vale a partir da leitura seguinte.

## 6. Economia de energia

Entre dois envios, o sensor desliga o rádio. Por isso, um sensor só recebe mensagens de configuração nos 2 segundos
seguintes a um envio seu. Uma configuração enviada fora dessa janela se perde e deve ser repetida pelo concentrador.
