# DOMINGO 06/12: montar o show TR-1000 + Sub 37 (08h30–20h)

Este roteiro é para seguir **um passo de cada vez, sem pensar**:

- **"Espere:"** diz o que tem de acontecer.
- **"Se não:"** diz o que fazer quando não acontece.
- **[NÃO TESTADO]** marca o que nunca rodou numa máquina. A lista completa está no fim.

Os papéis:

| o quê | onde |
|---|---|
| o porquê das decisões | `set/AUDITORIA.md` |
| a fonte de tudo | `set/show.yaml` |
| imprimir | `set/saida/grades.html` e `set/saida/folha.html` (Safari → Arquivo → Imprimir) |
| no celular | os mesmos `.md`, no GitHub |

Em todo Terminal, antes de qualquer comando:

```bash
cd ~/Documents/Claude/Projects/tr1000-grid
export PYTHONPATH=~/Library/Python/3.9/lib/python/site-packages
```

---

## 0. Antes de ligar (5 min)

1. **Pegar o código.** Se o PR já foi aceito:
   ```bash
   git checkout main && git pull
   ```
   **Espere:** o hook diz `[post-merge] atualizando o TR-1000 Controller instalado (tudo)`.

   **Se o PR não foi aceito**, use a branch e instale à mão:
   ```bash
   git fetch && git checkout fase-3a-show-techno && python3 instalar_agente.py
   ```
2. **Conferir offline:**
   ```bash
   python3 show.py validar && python3 testes.py 2>&1 | tail -3
   ```
   **Espere:** `ok: 13 patterns, 13 songs, 22 presets do Sub 37` e `OK`.

   **Se não:** pare aqui e me chame. Nada foi mandado à máquina.
3. **Imprimir** `set/saida/folha.html` e `set/saida/grades.html`. As grades são o plano B.

## 1. Cabos e backups (08h30–09h00)

1. **Áudio:** Sub 37 OUT → TR-1000 EXTERNAL IN **L/MONO 1**; MIX OUT L/R → as duas KRK.
2. **MIDI:** TR-1000 **MIDI OUT 1** → Sub 37 MIDI IN.
3. **USB:** Mac ↔ TR-1000 (USB-C) e Mac ↔ Sub 37.
4. **Ajustes da TR-1000** (MENU > SYSTEM):
   - Auto Off = **OFF**
   - Rx Program Change = **ON** (o PTN digitado e o kit do Play precisam dele, F4.4)
   - TX Note = **ON por enquanto**: o playhead do Controller usa as notas. Ele vira OFF no
     passo 9.
5. **Backup da TR-1000 no pendrive:** MENU > FILE > BACKUP > USB EXTERNAL, nome `PRESHOW`.

   **Espere:** "Executing", depois volta. Não desligue durante.

   Edição sem WRITE (com asterisco) não entra no backup (RM p.51).
6. **Backup do Sub 37:** confira o nome da porta com `python3 lp_tr1000.py ports`. Depois:
   ```bash
   python3 show.py sub37-dump            # --porta "TRECHO" se o nome não tiver "Sub 37"
   ```
   Com o comando escutando, mande o dump **de todos os presets** pelo menu GLOBAL do Sub 37
   (SysEx / dump: veja o manual dele, que não está aqui).

   **Espere:** `gravado set/backup/sub37-....syx: N mensagens`.

   **Se não chegar nada em 90 s:** confira se o dump saiu pela USB, ou use o Sub 37 Editor
   da Moog, ou o SysEx Librarian. **Não siga sem backup.** **[NÃO TESTADO: nunca rodou com
   o Sub 37.]**

## 2. Testes críticos (09h00–09h45), nesta ordem

### T0. O projeto 16 (5 min)

1. MENU > PROJECT > PROJECT CHANGE → **16** → ENTER.
2. **Os kits:** abra o seletor de kit no painel e olhe os kits **001, 012 e 015**.
   - **Se forem** "Dub Techno Kit", "HardTechnoKit" e "Deep Techno Kit": siga para o 3.
   - **Se vierem vazios ou INIT**, importe do projeto 1 (RM p.45) **[NÃO TESTADO]**:
     1. no projeto 1: MENU > FILE > EXPORT, marque o projeto 1, destino INTERNAL, nome
        `P1KITS`;
     2. de volta no projeto 16: MENU > FILE > IMPORT > INTERNAL > PROJECT `P1KITS` > KIT;
     3. marque 001, 012 e 015, com destino 001, 012 e 015 > OK.
3. MENU > PROJECT, no projeto 16:
   - Tempo Sync = **INT**
   - Tempo Source = **Pattern**
   - Kit Select = **Pattern**
   - Fill In Trigger = **Latch**

**Se o projeto 16 der problema:** fique no **projeto 1, banco 8** (8-01..8-12). Os kits de
fábrica já estão lá. Rode:

```bash
sed -i '' 's/slot: "1-/slot: "8-/' set/show.yaml && python3 show.py tudo
```

e reimprima a folha. Os patterns de fábrica do banco 8 são sobrescritos, e o backup do
passo 1.5 os guarda.

### T1. O caso mínimo pela serial (10 min): o teste que decide o pipeline

1. **Feche o TR-1000 App da Roland.** Abra o Controller (`http://127.0.0.1:8734/` ou o
   `.app`) e aperte **ON**.

   **Espere:** a TR-1000, os Launchpads e as controladoras ligados.

   **Se o log disser "App está aberto":** feche o App da Roland.
2. **No log do ON:** a versão tem de ser **`1.22`**. Se for outra, o firmware mudou desde
   as medições: siga com cuidado redobrado e anote.
3. No Controller, clique no **PTN** e digite **`1-16`**.

   **Espere:** o painel mostra 1-16, e o Controller também.

   **Se o painel não mudar:** o Rx Program Change está OFF (1.4).
4. Aba **Ritmos** → grupo **SHOW** → **"1-16 · TESTE 4 steps (só BD)"**. O menu de kit
   mostra o 001. Aperte **▶ Play**.

   **Espere:**
   - a caixa do Play chega a "pronto" em poucos segundos;
   - na aba Pattern, var A: BD em **1, 5, 9, 13**;
   - no painel (var A, track BD): os LEDs 1, 5, 9 e 13;
   - **START**: bumbo reto a 120. Depois STOP.
5. **O WRITE, e religar [NÃO TESTADO com escrita nossa]:**
   1. no painel, SHIFT + COPY → WRITE → OVERWRITE → OK;
   2. Controller **OFF**; desligue a TR-1000 e ligue de novo;
   3. confira o projeto 16, pattern 1-16: o BD em 1, 5, 9 e 13 tem de estar lá.
   - **Se estiver:** pipeline A valendo. Controller **ON** de novo.
   - **Se sumiu:** o WRITE não guardou o que a serial escreveu. Repita o 4 e o WRITE uma
     vez, prestando atenção na tela do WRITE (o que salvar, o destino).

**Se o T1 falhar** (nada aparece, o Play falha, o WRITE não guarda): **pipeline B**. As
grades impressas e o TR-REC, na ordem da seção 3B.

### T7. O step entry do Sub 37 (5 min): agora, porque não depende da TR

1. Sub 37: GLOBAL > SEQ OPTIONS > **REF NOTE = MID C**; o canal MIDI = **1**.
2. Escolha um preset qualquer **do banco 16** para treinar (ele não vai ser salvo).
   ARP/SEQ em SEQ, PATTERN = **REC**.
3. Rode:
   ```bash
   python3 show.py sub37 --preset 16-04
   ```
   São 7 passos: `C3 . Eb3 C3 . G2 Bb2`. Nos dois rests, o programa para e pede o
   **ON/REST**.

   **Espere:** ao sair do REC e tocar, a linha de 7 notas toca em loop.

   **Se as notas não entrarem:** o canal do Sub 37 não é 1, ou a porta é outra
   (`--porta`/`--indice`). **Se o REST não entrar como rest:** anote, e no bloco das 14h
   escolha sequências com menos rests. **[NÃO TESTADO]**

### T2. O sync do Sub 37 (5 min)

TR-1000 tocando o 1-16 (ou um pattern de fábrica) e o Sub 37 com a sequência do T7, ARP
SYNC ON.

1. **START na TR:** o Sub 37 começa junto, **no 1**?
2. MENU > PROJECT > Track Sync = **All Tracks**: ouça o bumbo contra a nota do Sub 37.
3. Troque para **Layered Gens** e ouça de novo. Fique com o que soa mais junto.

**Se o Sub 37 não seguir o START:** os ajustes de clock no GLOBAL do Sub 37 (MIDI clock /
Arp-Seq sync).

### T3. O Program Change para o Sub 37 (5 min, opcional)

Tx Program Change = ON; troque de pattern na TR.

- **Se o Sub 37 trocar de preset sem perder o sync:** anote o número que ele chamou.
- **O padrão do show é trocar o preset À MÃO** (a folha diz qual). O PC só chega ao Sub 37
  no mesmo canal (o Pattern Ch. da TR é o 10), e os bancos 15/16 não batem com o número do
  pattern.
- **Não gaste mais de 5 min aqui.** Volte o Tx Program Change para OFF se não for usar.

### T4/T5 ficam para depois da bateria (seção 4), porque precisam de patterns com kits diferentes.

## 3A. Bateria pelo pipeline A (09h45–13h15)

Para **cada** linha da tabela, na ordem:

1. Controller: PTN → digite o **slot**. **Espere:** o painel e o Controller no slot.
2. Ritmos → **SHOW** → o pattern → confira o **kit** no menu → **▶ Play**.
   - **Espere:** "pronto", e os avisos na caixa: o DIRECTION posto em FWD é normal; "o kit
     não trocou" **não** é normal (veja abaixo).
   - **Se falhar no meio:** **Restaurar** devolve o que estava; aperte o Play de novo.
3. **O kit no pattern** [NÃO TESTADO se o PC basta]:
   1. no painel, SHIFT + PTN SELECT (PTN SETTING) → **Kit** = o número da tabela;
   2. **KIT Ref SW = ON**.

   Assim o pattern chama o kit dele no song mode.
4. **Ouvir:** START; passe pelas variações **A B C D E F** e dispare o **Fill 1** (FILL IN
   TRIG). Compare com a grade impressa. Anote o que soar errado; não corrija agora.
5. **WRITE:** SHIFT + COPY → OVERWRITE → OK. **Espere:** o asterisco some.

| ordem | slot | pattern | kit | conferir de ouvido |
|---|---|---|---|---|
| 1 | 1-01 | P1 Dub abertura | 001 | o RS gira em 12 (**T6**, o LAST por track) |
| 2 | 1-03 | P2 Minimal hipnótico | 015 | RS 12, LT 7, HT 10 girando; o HT com CYCLE 1/2 (**T6**) |
| 3 | 1-05 | P4 Techno hipnótico | 015 | os hats com o X na contra |
| 4 | 1-07 | P5 Techno pesado | 012 | o rumble do LT |
| 5 | 1-08 | P6 Pico trance | 012 | o crash do C a cada 8 compassos (CYCLE 1/8, **T6**) |
| 6 | 1-09 | P7 Acid escuro | 012 | os hats com PROB |
| 7 | 1-12 | P9 Dub descida | 001 | |
| 8 | 1-04 | P3 Alternativo quebrado | 015 | o flam do HC no 13 |
| 9 | 1-10 | P8 Industrial | 012 | RS 7, LT 10 |
| 10 | 1-02 | P1b (irmã) | 001 | sem shaker |
| 11 | 1-06 | P4b (irmã) | 015 | |
| 12 | 1-11 | P6b (irmã) | 012 | sem crash |

O tempo de cada Play está em `set/saida/escritas/RESUMO.txt`: ~5 s de escrita por pattern.
Com a escuta, conte **~6–8 min por pattern, ~1h30 ao todo**.

**T6, o que ninguém ouviu ainda** (o LAST por track e o CYCLE):

- **No P2, segure só o RS** (MUTE nos outros). **Espere:** o rim repete a cada **12**
  steps, e não a cada 16. No Controller, o FIRST/LAST do RS (clique no nome) mostra 1–12.
- **Se o RS tocar em 16:** a polimetria não pegou. Use o FIRST/LAST do track no painel
  (RM p.20–21) nos patterns P1, P2, P3, P4, P5, P8 e P9: os valores estão na grade
  impressa ("LAST por track").
- **O CYCLE:** o HT do P2 C toca no step 10 **só a cada 2 voltas**.
- **Se tocar sempre:** o CYCLE não pegou. Aceite (soa mais cheio), ou ponha no painel
  (RM p.24).

**"O kit não trocou" no Play:** o Rx Program Change está OFF, ou o Kit Ch. não é 1. O mix
(os sends) não foi escrito. Troque o kit no painel e aperte o Play de novo.

**As trocas de INST** (`set/saida/folha.md`, "Os kits") ficam para o fim do bloco:

- **Obrigatória:** K1, **CC → "8X Maracas"** (o shaker do P1). No painel, no kit 001,
  track CC.
- **As de prioridade 2:** só se sobrar tempo.
- **Depois de cada troca:** WRITE (OVERWRITE salva o pattern e o kit da tela).

**O side chain e o EXT IN de cada kit** (001, 015, 012), no painel ou na aba Efeitos:

- SIDE CHAIN SOURCE = **BD**;
- **SC DEPTH do EXT IN** alto ([SHIFT]+[KIT], página SIDE CHAIN; o EXT IN em KIT > EXT IN);
- Ext In Mode = **Mono**;
- no 001, o **DLY SEND do EXT IN** alto: o acorde dub do song 1 vive no delay;
- depois, WRITE.

## 3B. Plano B: bateria manual no TR-REC (se o T1 falhou)

Pelas grades impressas, com uma página por pattern:

- os **fortes** = o step key;
- os **fracos** = SHIFT + step (TR-REC Mode = Normal, Normal Velocity 80, Weak 50);
- **X** = o step também na linha de ACCENT.

**A ordem, com os cortes já aplicados:**

1. P1, P2, P4, P5, P6, P7 e P9: as bases, ~23 min cada, ~2h40.
2. As irmãs **ficam só com o preset novo** (corte 1). Song 2 = pattern 1-01, song 6 = 1-05,
   song 11 = 1-08: ajuste na hora de montar as songs.
3. **P8 vira irmã de P5** (corte 2): o song 10 usa o 1-07.
4. Faltando tempo: a **E vira cópia da A sem o kick** (corte 3).

## 4. Os testes que precisam de bateria pronta (antes do almoço, 10 min)

### T5. A troca de kit corta o Sub 37?

Toque o 1-01 (kit 001) com o Sub 37 segurando uma nota no EXT IN e troque para o 1-03
(kit 015). Ouça:

- o corte é **só da bateria**, ou **o EXT IN corta junto**?
- Anote. As 3 trocas de kit do set (entrada dos songs 3, 7 e 12) contam com o Sub 37
  segurando a nota por cima do corte.
- **Se o EXT IN corta:** na transição, deixe o delay soar e entre com o Sub 37 depois do 1.

### T4. Trocar de song tocando

Monte duas songs de teste (as 15 e 16, que o show não usa):

- song 15 = 1-16 var A, WAIT;
- song 16 = 1-16 var B, WAIT.

Em song mode, com a 15 tocando, aperte o step key **16**.

- **Se entrar no tempo:** show em **song mode**.
- **Se parar:** show em **modo pattern** (o plano B da folha). Apague as songs 15 e 16
  (CLEAR + SONG).

## 5. Almoço (13h15–14h00)

## 6. Sub 37 (14h00–16h00)

`set/saida/sub37.md` tem os passos e o patch de cada preset. **Prioridade 1 = banco 16**:
os 13 presets, um por song (song n → preset **16-n**). A prioridade 2 (banco 15) só se
sobrar tempo.

Para cada preset:

1. **O patch:** comece de um preset parecido ou do init, gire os knobs pelo "ponto de
   partida" do `sub37.md` e acerte de ouvido com a TR tocando o pattern da song.
2. **A sequência:** ARP/SEQ em SEQ, o RATE do preset, PATTERN = REC, e
   ```bash
   python3 show.py sub37 --preset 16-01
   ```
   Siga os pedidos de ON/REST e LATCH/TIE.
3. **Conferir:** saia do REC e ouça com a TR.
4. **SAVE no 16-n.** O programa pede o Enter quando você salvou.

Para fazer os 13 em fila: `python3 show.py sub37 --todos --prioridade 1`.

**[NÃO TESTADOS no Sub 37]:**

- se o tie entre notas diferentes faz **glide** com o LEGATO (os acid e o lead);
- se o **rate 1/32** dá o "ratchet" do 16-10;
- se o **OSC2 a +3 semitons** soa como o acorde 5ª + 7ª menor.

**Se o glide não sair:** GLIDE ON fora do LEGATO (glide em tudo).

**No fim do bloco:** `python3 show.py sub37-dump`, um backup novo com os presets do show.

## 7. Songs (16h00–17h00)

Pela folha impressa (uma página por song), no painel (RM p.31–32):

1. **[SONG]** → step key **n** → **SHIFT + SONG** (a tela de edição).
2. Para cada seção da tabela:
   - **C3** escolhe a seção;
   - **C4** = pattern (o slot);
   - **C5** = a variação. O Fill 1 é VARI CHAIN + FILL IN TRIG, depois [A];
   - **C6** = o modo: LOOP 16x / 32x / 1x, ou WAIT.
3. **[ø] SETTING:**
   - NAME = o nome da song;
   - **Tempo Source = PATTERN** (cada seção usa o BPM do pattern).
4. **Salvar a song** pelo WRITE (RM p.50).

A song 13 é uma seção só: 1-01 var **E**, WAIT. **No WAIT, o [START] avança para a próxima
seção** (RM p.31).

Depois:

- MENU > PROJECT > **Start Song = 1**.
- **Backup:** MENU > FILE > BACKUP > USB EXTERNAL, nome `SHOW1`.

## 8. Passada (17h00–19h00)

- **Controller OFF.** No palco não há computador: ensaie sem ele.
- **Gravar:** QuickTime → Nova Gravação de Áudio, entrada **TR-1000** (o USB áudio da
  máquina).
- **O foco são as transições:** song 2→3, 6→7 e 11→12 trocam de kit; 7→8 e 10→11
  desligam o DRIVE.
- Anote na folha o que mudar nos alvos dos WAIT.

## 9. Correções e fechamento (19h00–20h00)

1. As correções da passada. Uma edição de bateria pelo Controller é PTN + Play de novo,
   ou o grid nos Launchpads, sempre seguida de WRITE.
2. **Os ajustes do show** (a tabela "Ajustes" da folha). Agora sim:
   - **TX Note = OFF**
   - **Tx Edit Data = OFF**
   - USB MIDI Through e Soft Through = OFF
   - MIDI Out 1 = MIDI
   - **Tx Program Change** = só o que o T3 decidiu
3. **Backup final:** MENU > FILE > BACKUP, para o **pendrive E** para o INTERNAL, nome
   `SHOWFINAL`. Mais um `python3 show.py sub37-dump`.
4. **Nunca atualizar o firmware da TR-1000.** O update faz factory reset. Se o App da
   Roland oferecer, recuse.

---

## Se der errado

| sintoma | o que fazer |
|---|---|
| `show.py validar` falha | não mexa no hardware; me chame com a mensagem |
| o ON não liga a TR | App da Roland aberto? Cabo USB? Então OFF, espere 3 s, ON. Nunca dois programas na serial |
| o Play para em "escrita recusada" | é o portão: algo do show saiu da regra. Restaurar, anote a mensagem e siga para o próximo pattern |
| o Play para em "o pattern mudou no meio" | alguém trocou de pattern no painel. Restaurar, PTN de novo, Play |
| a bateria toca embaralhada num track | o DIRECTION: o Play põe FWD, mas confira no TRACK SETTING (SHIFT + track, [C1]) |
| o WRITE não guardou | repita com atenção na tela do WRITE; em último caso, o TR-REC (3B) só daquele pattern |
| o Sub 37 não recebe as notas | `python3 lp_tr1000.py ports` → `--indice N` |
| o Sub 37 perdeu tudo | `python3 show.py sub37-restaurar set/backup/<arquivo>.syx --sim` (sobrescreve os presets que o arquivo tiver) **[NÃO TESTADO]** |
| a TR perdeu tudo | MENU > FILE > RESTORE do pendrive (`PRESHOW` ou o mais novo) |

## O que NÃO foi verificado no hardware (e depende de domingo)

1. **O projeto 16:** se a serial lê e escreve nele igual ao projeto 1; se ele já tem os
   kits de fábrica; o IMPORT de kit entre projetos. (T0/T1)
2. **O WRITE do painel guardando uma escrita nossa e sobrevivendo a religar** (o critério
   6, adiado desde 08/10). (T1.5)
3. **O LAST por track (polimetria) e o CYCLE escritos por nós.** O portão aceita e a tela
   já escreveu, mas ninguém ouviu. (T6)
4. **O DIRECTION `[96]` escrito por nós** (o Play põe FWD): só o painel foi visto
   escrevendo.
5. **Se o PC de kit do Play também muda o "Kit" do PTN SETTING** do pattern. Por isso o
   passo 3A.3 o põe à mão.
6. **O número de kit = Program Change no projeto 16.** No projeto 1 foi medido que o PC
   muda o kit tocando; o número de cada kit sugerido nunca foi ouvido (ROTEIRO-F5).
7. **O som:** dos 12 patterns, dos 3 kits (escolhidos pelo **nome**, sem ouvir) e dos
   sends do mix. Nada disso foi ouvido.
8. **O Sub 37 inteiro:**
   - o step entry por MIDI;
   - o REST/TIE pelos botões durante o REC;
   - o glide entre notas ligadas;
   - o "ratchet" a 1/32;
   - o OSC2 a +3 semitons como acorde;
   - o dump e o restaurar por SysEx;
   - o nome da porta USB.
9. **O sync:** se o Sub 37 começa no 1 com o START da TR; qual Track Sync soa mais junto.
   (T2)
10. **O Program Change para o Sub 37** (T3), e se a troca de kit corta o EXT IN (T5).
11. **Trocar de song tocando** (T4).
12. **Os alvos de tempo dos WAIT:** são planejamento, não medida. O total planejado é
    2h54.
13. **As pontas da faixa de BPM** (40–300): só 124,5 e 128 foram testados. O show usa
    120–134.
