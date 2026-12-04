# Manual do Controlador de Irrigação Aqualis R4

Documento sintético criado para a bateria de validação M16.8 do Campanário. Não descreve um produto real.

## 1. Visão geral

O Aqualis R4 controla até seis zonas de irrigação independentes. Cada zona corresponde a uma válvula solenoide de 24 V
ligada aos bornes Z1 a Z6. O controlador guarda até quatro programas (A, B, C e D) e cada programa pode acionar
qualquer combinação de zonas em sequência, nunca em paralelo: duas zonas nunca abrem ao mesmo tempo, para manter a
pressão da rede.

A memória interna conserva os programas por até 72 horas sem energia. Depois desse prazo, o controlador volta à
configuração de fábrica e todos os programas precisam ser refeitos.

## 2. Instalação

### 2.1 Alimentação

Ligue o transformador de 24 V AC aos bornes marcados AC. Não use fonte de corrente contínua: o R4 não liga com
corrente contínua e o display permanece apagado, sem nenhum código de erro.

### 2.2 Sensor de chuva

O sensor de chuva é opcional e se conecta aos bornes S1 e S2. Com o sensor instalado, o controlador entra no modo
chuva quando o sensor fica úmido (ver seção 4.3). Sem o sensor, o modo chuva só pode ser ativado manualmente.

### 2.3 Distância das válvulas

A distância máxima entre o controlador e a válvula mais distante é de 150 metros com cabo de 1,0 mm². Para distâncias
entre 150 e 300 metros, use cabo de 1,5 mm². Acima de 300 metros a instalação não é suportada.

## 3. Programação

### 3.1 Criar um programa

1. Gire o seletor até PROG.
2. Escolha o programa (A, B, C ou D) com as setas.
3. Defina o horário de início. Cada programa aceita até três horários de início por dia.
4. Defina a duração de cada zona, de 1 a 240 minutos.
5. Escolha os dias da semana ou o intervalo em dias (a cada 2, 3 ou 7 dias).

### 3.2 Sobreposição de programas

Se um programa começar enquanto outro ainda está em execução, o novo programa entra numa fila e só começa quando o
anterior terminar. A fila guarda no máximo dois programas; um terceiro programa que chegue com a fila cheia é
descartado naquele dia e o controlador registra o código E07.

### 3.3 Ajuste sazonal

O ajuste sazonal multiplica todas as durações por um percentual entre 10% e 200%. Um programa com zona de 30 minutos e
ajuste sazonal de 150% irriga essa zona por 45 minutos. O ajuste sazonal não altera os horários de início.

## 4. Funcionamento especial

### 4.1 Zona mestra

O borne Z6 pode ser configurado como zona mestra: nesse caso, ele abre junto com qualquer outra zona e controla uma
bomba ou válvula geral. Quando Z6 é zona mestra, o controlador passa a ter cinco zonas de irrigação, não seis.

### 4.2 Teste rápido

O teste rápido abre cada zona por 2 minutos, em ordem, de Z1 a Z6 (ou de Z1 a Z5, se houver zona mestra). O teste
rápido ignora o modo chuva.

### 4.3 Modo chuva

No modo chuva, nenhum programa é executado. A exceção é a zona marcada como "estufa": uma zona de estufa continua
sendo irrigada mesmo no modo chuva, porque fica em ambiente coberto. Apenas uma zona pode ser marcada como estufa. O
modo chuva termina 24 horas depois de o sensor secar ou quando é desligado manualmente.

## 5. Códigos de erro

| Código | Significado | O que fazer |
|---|---|---|
| E01 | Curto-circuito numa válvula | Verifique o solenoide da zona indicada no display |
| E02 | Válvula sem resposta | Verifique a fiação; distância acima do limite também causa E02 |
| E04 | Falha do sensor de chuva | O controlador ignora o sensor até ser reiniciado |
| E07 | Programa descartado por fila cheia | Revise os horários para evitar sobreposição |
| E09 | Memória reiniciada | Os programas foram perdidos e precisam ser refeitos |

Observação: o código E09 aparece quando o controlador ficou mais de 72 horas sem energia (ver seção 1).

## 6. Garantia

A garantia cobre defeitos de fabricação por 24 meses. Ela não cobre danos causados por ligação em corrente contínua,
por raios ou por instalação acima de 300 metros de distância.
