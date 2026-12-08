# DOMINGO 06/12: montar o show TR-1000 + Sub 37 + GM-800 (08h30–20h)

> **Revisão de 07/12/2026: o show passou a ~1 h.** São 6 songs no **banco 1 do projeto 16** (estava vazio):
>
> | song | slot | pattern | BPM | kit | entra por |
> |---|---|---|---|---|---|
> | 1 | 1-01 | S1 Chillwave | 88 | 056 | início |
> | 2 | 1-02 | T1 Dub techno | 120 | **001** | ponte de pad (troca de kit) |
> | 3 | 1-03 | T3 Techno hipnótico | 128 | 001 | direta |
> | 4 | 1-04 | S3 Darksynth half-time | 128 | 001 | half-time |
> | 5 | 1-05 | T5 Pico com trance | 134 | **012** | ponte de pad (troca de kit) |
> | 6 | 1-06 | S5 Outrun de fechamento | 116 | **056** | ponte de pad (troca de kit) |
> | 7 | — | segurança: 1-02 var E | 120 | 001 | — |
>
> - O teste TESTE fica no 1-16. O resto deste roteiro ainda fala dos slots 1-xx do show de 3 h: **valem o `set/saida/folha.md` e a tabela acima.**
> - O Sub 37 usa 16-01..16-07 (song n → 16-n), e o GM-800, 7 cenas (G01, G03, G05, G06, G10, G08, G13).
> - **Desde 08/12/2026 nada disso é de painel:** o `python3 lote.py show` (Controller em ON) grava cada pattern com o kit do pattern, o KIT Ref, o shuffle, o mix, o nome, os CTRL (RVB/DLY SEND; CTRL3 = cutoff + decay) e o WRITE. Os passos de PTN SETTING, Shuffle e WRITE da seção 3A ficam só como plano B. A biblioteca (83 ritmos) está de 2-01 a 7-03 (`lote.py biblioteca`). REFERENCIA 7.12.
> - **A TR está no firmware 1.50** (o show foi medido na 1.22). O Luan decidiu não refazer a verificação de leitura: o T1 no 1-16 passou na 1.50 com a correção dos 25 índices (fase 3c): 18 escritas aceitas.

Este roteiro é para seguir **um passo de cada vez, sem pensar**:

- **"Espere:"** diz o que tem de acontecer.
- **"Se não:"** diz o que fazer quando não acontece.
- **[NÃO TESTADO]** marca o que nunca rodou numa máquina. A lista completa está no fim.

Os papéis:

| o quê | onde |
|---|---|
| o porquê das decisões | `set/AUDITORIA.md` |
| a fonte de tudo | `set/show.yaml` |
| imprimir | `set/saida/folha.html`, `grades.html` e `gm800.html` (Safari → Arquivo → Imprimir) |
| no celular | os mesmos `.md`, no GitHub |

Em todo Terminal, antes de qualquer comando:

```bash
cd ~/Documents/Claude/Projects/tr1000-grid
export PYTHONPATH=~/Library/Python/3.9/lib/python/site-packages
```

**O set em uma linha:**

| songs | mundo | BPM | kit |
|---|---|---|---|
| 1–2 | synthwave | 88, 100 | **056** |
| 3–5 | techno | 120, 124, 128 | **001** |
| 6 | synthwave half-time | 128 | 001 |
| 7–8 | synthwave | 108, 116 | **056** |
| 9–11 | techno | 132, 134, 132 | **012** |
| 12 | synthwave | 90 | **056** |

São 4 trocas de kit (entrada das songs 3, 7, 9 e 12), todas numa **ponte de pad**.

---

## 0. Antes de ligar (5 min)

1. **Pegar o código.** Se o PR #24 já foi aceito:
   ```bash
   git checkout main && git pull
   ```
   **Espere:** o hook diz `[post-merge] atualizando o TR-1000 Controller instalado (tudo)`.

   **Se o PR não foi aceito**, use a branch e instale à mão:
   ```bash
   git fetch && git checkout fase-3a-show-techno && git pull && python3 instalar_agente.py
   ```
2. **Conferir offline:**
   ```bash
   python3 show.py validar && python3 testes.py 2>&1 | tail -3
   ```
   **Espere:** `ok: 13 patterns, 13 songs, 24 presets do Sub 37, 10 cenas do GM-800` e
   `OK`.

   **Se não:** pare aqui e me chame. Nada foi mandado à máquina.
3. **Imprimir** a folha, as grades e a ficha do GM-800. As grades são o plano B.

## 1. Cabos, ajustes e backups (08h30–09h00)

1. **Áudio** (a TR-1000 é o mixer):
   - Sub 37 AUDIO OUT → TR-1000 EXTERNAL IN **jack L (MONO 1)**;
   - GM-800 OUTPUT **R/MONO** → TR-1000 EXTERNAL IN **jack R (MONO 2)**;
   - TR-1000 MIX OUT L/R → as duas KRK.
2. **MIDI:**
   - TR-1000 **MIDI OUT 1** → Sub 37 MIDI IN;
   - TR-1000 **MIDI OUT 2** → GM-800 MIDI IN.
3. **USB:** Mac ↔ TR-1000, Mac ↔ Sub 37, Mac ↔ GM-800.
4. **Ajustes da TR-1000:**
   - MENU > SYSTEM > GENERAL: **Auto Off = OFF**;
   - MENU > SYSTEM > MIDI: **Rx Program Change = ON** (o PTN digitado e o kit do Play precisam
     dele, F4.4); **MIDI Out 2 = MIDI**;
   - **TX Note = ON por enquanto**: o playhead do Controller usa as notas. Ele vira OFF no
     passo 9;
   - MENU > SOUND (RM p.49): **Ext In Mode = Mono**, Mono1 Level = **100**, Mono2 Level =
     **80** (ponto de partida). **[NÃO VERIFICADO: se o SOUND fica no SYSTEM ou no PROJECT.]**
5. **GM-800:** Sync Clock = **MIDI(AUTO)**; **Rx Program Change OFF** (ou o canal MIDI dele
   no **16**: longe do 1 e do 10, que a TR usa). **[NÃO VERIFICADO: os nomes dos menus.]**
6. **Backup da TR-1000 no pendrive:** MENU > FILE > BACKUP > USB EXTERNAL, nome `PRESHOW`.

   **Espere:** "Executing", depois volta. Não desligue durante.

   Edição sem WRITE (com asterisco) não entra no backup (RM p.51).
7. **Backup do Sub 37:** confira o nome da porta com `python3 lp_tr1000.py ports`. Depois:
   ```bash
   python3 show.py sub37-dump            # --porta "TRECHO" se o nome não tiver "Sub 37"
   ```
   Com o comando escutando, mande o dump **de todos os presets** pelo menu GLOBAL do Sub 37
   (SysEx / dump: veja o manual dele, que não está aqui).

   **Espere:** `gravado set/backup/sub37-....syx: N mensagens`.

   **Se não chegar nada em 90 s:** confira se o dump saiu pela USB, ou use o Sub 37 Editor
   da Moog, ou o SysEx Librarian. **Não siga sem backup.** **[NÃO TESTADO: nunca rodou com
   o Sub 37.]**
8. **Backup do GM-800 no pendrive**, pelo menu dele. Anote um **bloco de cenas livre**:
   é onde vão as 10 cenas do show (bloco das 15h15).

## 2. Testes críticos (09h00–09h45), nesta ordem

### T0. O projeto 16 (5 min)

1. MENU > PROJECT > PROJECT CHANGE → **16** → ENTER.
2. **Os kits:** abra o seletor de kit no painel e olhe os kits **001, 012 e 056**.
   - **Se forem** "Dub Techno Kit", "HardTechnoKit" e "707 Kit 1": siga para o 3.
   - **Se vierem vazios ou INIT**, importe do projeto 1 (RM p.45) **[NÃO TESTADO]**:
     1. no projeto 1: MENU > FILE > EXPORT, marque o projeto 1, destino INTERNAL, nome
        `P1KITS`;
     2. de volta no projeto 16: MENU > FILE > IMPORT > INTERNAL > PROJECT `P1KITS` > KIT;
     3. marque 001, 012 e 056, com destino 001, 012 e 056 > OK.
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
passo 1.6 os guarda.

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
   python3 show.py sub37 --preset 15-06
   ```
   São 16 passos: `F2 . F2 F3 | . F2 Ab2 . | F2 . F2 F3 | . C3 Bb2 Ab2`. Nos 5 rests, o
   programa para e pede o **ON/REST**.

   **Espere:** ao sair do REC e tocar, a linha toca em loop.

   **Se as notas não entrarem:** o canal do Sub 37 não é 1, ou a porta é outra
   (`--porta`/`--indice`). **Se o REST não entrar como rest:** anote, e no bloco das 13h30
   comece pelos presets sem rest nem tie (16-02, 16-06, 16-08). **[NÃO TESTADO]**

### T2. O sync do Sub 37 e do GM-800 (5 min)

TR-1000 tocando o 1-16 (ou um pattern de fábrica), o Sub 37 com a sequência do T7 e ARP
SYNC ON.

1. **START na TR:** o Sub 37 começa junto, **no 1**?
2. MENU > PROJECT > Track Sync = **All Tracks**: ouça o bumbo contra a nota do Sub 37.
3. Troque para **Layered Gens** e ouça de novo. Fique com o que soa mais junto.
4. **GM-800:** um tone com delay sincado. O delay segue o BPM da TR? Mude o BPM e ouça.

**Se o Sub 37 não seguir o START:** os ajustes de clock no GLOBAL do Sub 37 (MIDI clock /
Arp-Seq sync). **Se o GM-800 não seguir:** o MIDI Out 2 = MIDI (1.4) e o Sync Clock dele.

### T3. O Program Change: o Sub 37 troca? o GM-800 ignora? (5 min)

Tx Program Change = ON; troque de pattern na TR.

- **O GM-800 NÃO pode mudar de cena.** Se mudar: o Rx PC dele não está OFF (1.5). Isso
  vale mesmo que o Tx PC fique OFF no show: corrija agora.
- **Se o Sub 37 trocar de preset sem perder o sync:** anote o número que ele chamou.
- **O padrão do show é trocar o preset do Sub 37 À MÃO** (a folha diz qual). O PC só chega
  ao Sub 37 no mesmo canal (o Pattern Ch. da TR é o 10), e os bancos 15/16 não batem com o
  número do pattern.
- **Não gaste mais de 5 min aqui.** Volte o Tx Program Change para OFF se não for usar.

### T8. O EXT IN em Mono: dois synths separados (5 min)

Um pattern de fábrica tocando; o Sub 37 segurando uma nota; o GM-800 com um pad.

1. Mono1 Level = 0: **só o GM-800** sai? Volte a 100. Mono2 Level = 0: **só o Sub 37**?
2. Knob **EXT IN**: abaixa **os dois juntos** (é o esperado).
3. Side chain do EXT IN (KIT > EXT IN, SOURCE = BD): o pad do GM-800 "bomba" com o kick.
   No techno, fundo; no synthwave, leve.

**Se o L e o R se misturarem nos dois:** o Ext In Mode não está em Mono (1.4).
**[NÃO TESTADO: nada disso rodou.]**

### T4, T5 e T6 ficam para a bateria (seções 3A e 4), porque precisam dos patterns gravados.

## 3A. Bateria pelo pipeline A (09h45–12h45)

Para **cada** linha da tabela, na ordem:

1. Controller: PTN → digite o **slot**. **Espere:** o painel e o Controller no slot.
2. Ritmos → **SHOW** → o pattern → confira o **kit** no menu → **▶ Play**.
   - **Espere:** "pronto", e os avisos na caixa: o DIRECTION posto em FWD é normal; "o kit
     não trocou" **não** é normal (veja abaixo).
   - **Se falhar no meio:** **Restaurar** devolve o que estava; aperte o Play de novo.
3. **No painel, PTN SETTING** (SHIFT + PTN SELECT) [NÃO TESTADO se o PC basta]:
   1. **Kit** = o número da tabela;
   2. **KIT Ref SW = ON** (assim o pattern chama o kit dele no song mode);
   3. **Shuffle** = o da tabela. **A serial não escreve o shuffle**: sem este passo, o
      chillwave sai reto.
4. **Ouvir:** START; passe pelas variações (A B C D E, mais a F no techno) e dispare o
   **Fill 1** (FILL IN TRIG). Compare com a grade impressa. Anote o que soar errado; não
   corrija agora.
5. **WRITE:** SHIFT + COPY → OVERWRITE → OK. **Espere:** o asterisco some.

| ordem | slot | pattern | kit | shuffle | conferir de ouvido |
|---|---|---|---|---|---|
| 1 | 1-01 | S1 Chillwave de abertura | 056 | **+30** | half-time: kick no 1, rim no 9; o swing |
| 2 | 1-02 | S2 Synthwave noturno | 056 | 0 | a caixa no 5 e no 13 (gated depois da troca de INST) |
| 3 | 1-03 | T1 Dub techno | 001 | 0 | o RS gira em 12 (**T6**, o LAST por track) |
| 4 | 1-04 | T2 Minimal hipnótico | 001 | 0 | RS 12, LT 7, HT 10; o HT com CYCLE 1/2 (**T6**) |
| 5 | 1-05 | T3 Techno hipnótico | 001 | 0 | os hats com o X na contra; o ride |
| 6 | 1-06 | S3 Darksynth half-time | 001 | 0 | a caixa enorme no 9 |
| 7 | 1-07 | S4 Chillsynth | 056 | **+20** | o swing nos hats |
| 8 | 1-08 | S5 Outrun | 056 | 0 | four-on-the-floor; os toms do Fill 1 |
| 9 | 1-09 | T4 Techno pesado | 012 | 0 | o rumble do LT |
| 10 | 1-10 | T5 Pico com trance | 012 | 0 | o crash do C a cada 8 compassos (CYCLE 1/8, **T6**) |
| 11 | 1-11 | T6 Acid escuro | 012 | 0 | os hats com PROB |
| 12 | 1-12 | S1b (irmã do S1, 90 BPM) | 056 | **+30** | igual ao S1 |

O tempo de cada Play está em `set/saida/escritas/RESUMO.txt`: ~3–5 s de escrita por
pattern. Com a escuta, conte **~6–8 min por pattern, ~1h30 ao todo**.

**T6, o que ninguém ouviu ainda** (o LAST por track e o CYCLE):

- **No T2, segure só o RS** (MUTE nos outros). **Espere:** o rim repete a cada **12**
  steps, e não a cada 16. No Controller, o FIRST/LAST do RS (clique no nome) mostra 1–12.
- **Se o RS tocar em 16:** a polimetria não pegou. Use o FIRST/LAST do track no painel
  (RM p.20–21) nos patterns T1, T2, T3 e T4: os valores estão na grade impressa ("LAST
  por track").
- **O CYCLE:** o HT do T2 C toca no step 10 **só a cada 2 voltas**.
- **Se tocar sempre:** o CYCLE não pegou. Aceite (soa mais cheio), ou ponha no painel
  (RM p.24).

**"O kit não trocou" no Play:** o Rx Program Change está OFF, ou o Kit Ch. não é 1. O mix
(os sends) não foi escrito. Troque o kit no painel e aperte o Play de novo.

**As trocas de INST** (`set/saida/folha.md`, "Os kits") ficam para o fim do bloco. No
painel, no kit e no track indicados:

- **Obrigatórias (prioridade 1):**
  - kit **056**: **SD → "Snare & Syn.Clap"** (caixa no layer A, clap no B: a caixa gated)
    e **CC → "727 Maracas-Ca"** (o shaker);
  - kit **001**: **CC → "8X Maracas"** e **RC → "TR-909-1000 RC"** (o ride do T3).
- **A caixa gated, no kit 056:** o RVB send do SD o Play já escreveu (alto). Falta o
  **REVERB TIME curto** (~1 s, no painel ou na aba Efeitos) e o **AMP DECAY do SD curto**.
  Ajuste de ouvido.
- **O lo-fi do chillwave:** o **BIT RDCT** só existe num GEN de sample (RM p.65). Se o RS
  ou o CC do 056 forem de sample, ponha 12 bit. Se não, siga sem; um MFX de lo-fi é a
  alternativa, se sobrar tempo. **[NÃO VERIFICADO]**
- **As de prioridade 2:** só se sobrar tempo.
- **Depois de cada troca:** WRITE (OVERWRITE salva o pattern e o kit da tela).

**O side chain e o EXT IN de cada kit** (056, 001, 012), no painel ou na aba Efeitos:

- SIDE CHAIN SOURCE = **BD**;
- **SC DEPTH do EXT IN:** alto no **001** e no **012**, leve no **056**;
- no 001, o **DLY SEND do EXT IN** alto: o acorde dub do song 3 vive no delay;
- depois, WRITE.

## 3B. Plano B: bateria manual no TR-REC (se o T1 falhou)

Pelas grades impressas, com uma página por pattern:

- os **fortes** = o step key;
- os **fracos** = SHIFT + step (TR-REC Mode = Normal, Normal Velocity 80, Weak 50);
- **X** = o step também na linha de ACCENT;
- o **Shuffle** do cabeçalho vai no PTN SETTING, como no A.

Conte ~20 min por techno e ~12 min por synthwave. **A ordem, com os cortes já aplicados:**

1. S1, S2, T1, T2, T3, S3, S4, S5, T4 e T5: as bases, ~2h40.
2. **A irmã S1 fica só com o preset novo** (corte 1): a song 12 usa o 1-01. Com Tempo
   Source = PATTERN ela toca a 88, e não a 90: aceite.
3. **T6 (acid) vira irmã de T4** (corte 2): a song 11 usa o 1-09 com o preset 16-11.
4. Faltando tempo: a **E vira cópia da A sem o kick** (corte 4).

## 4. Os testes que precisam de bateria pronta (antes do almoço, 10 min)

### T5. A troca de kit corta o EXT IN (o Sub 37 E o GM-800)?

Toque o 1-02 (kit 056) com o **pad do GM-800** e uma nota do Sub 37 soando. STOP, troque
para o 1-03 (kit 001), START. Ouça:

- o corte é **só da bateria**, ou **o EXT IN corta junto**?
- **Se o EXT IN não corta:** as 4 pontes de pad funcionam como a folha diz.
- **Se o EXT IN corta:** na ponte, troque de song com o pad em silêncio (EV-5 no zero),
  e recomece o pad logo depois do corte. Anote na folha.

### T4. Trocar de song tocando (o half-time 5 → 6 e as diretas dependem disto)

Monte duas songs de teste (as 15 e 16, que o show não usa):

- song 15 = 1-16 var A, WAIT;
- song 16 = 1-16 var B, WAIT.

Em song mode, com a 15 tocando, aperte o step key **16**.

- **Se entrar no tempo:** show em **song mode**.
- **Se parar:** show em **modo pattern** (o plano B da folha): o half-time e as diretas
  viram troca de pattern tocando. Apague as songs 15 e 16 (CLEAR + SONG).

## 5. Almoço (12h45–13h30)

## 6. Sub 37 (13h30–15h15)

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

**Os mais rápidos** (sem rest nem tie, entram de uma vez): 16-02, 16-06 e 16-08. **Os
mais lentos:** os chill de rate 1/4 (16-01, 16-12), que pedem muitos LATCH/TIE.

**[NÃO TESTADOS no Sub 37]:**

- se o tie entre notas diferentes faz **glide** com o LEGATO (os chill, os acid e o lead);
- se o **OSC2 a +3 semitons** soa como o acorde 5ª + 7ª menor (o dub do song 3);
- o **MULTIDRIVE** alto do 16-06 contra o side chain.

**Se o glide não sair:** GLIDE ON fora do LEGATO (glide em tudo).

**No fim do bloco:** `python3 show.py sub37-dump`, um backup novo com os presets do show.

## 7. GM-800: as cenas e o balanço (15h15–16h00)

`set/saida/gm800.html`: uma página por cena, mais o "como montar".

1. Para cada uma das 10 cenas, no bloco livre do passo 1.8:
   - **parte 1 = o pad, parte 2 = o lead**, pelo número do tone. **Confira o nome na tela**
     e marque o "conferido" da ficha. Os números nunca foram conferidos aqui;
   - **CTL1** liga/desliga a parte 2; **CTL2** = o da ficha (HOLD ou delay); **EV-5** =
     volume;
   - reverb e delay da ficha, o delay com sync;
   - nome e WRITE da cena.
2. **Trocar de cena corta o pad?** Segure um pad e aperte ▲. Se cortar, anote: na ponte de
   pad, troque de cena **antes** do último WAIT (a folha explica).
3. **O balanço** (TR tocando o 1-07, o Sub 37 no 16-07, o GM-800 na G07):
   - o OUTPUT LEVEL do GM-800 com o pad uns 6 dB abaixo do Sub 37;
   - o fino no **Mono2 Level** (e no Mono1). Anote os dois valores na folha.

**Corte 3, se atrasar:** só 4 cenas: **G01** (Ré menor), **G02** (Lá menor), **G06** e
**G08** (Fá menor). As outras songs usam a do mesmo tom.

## 8. Songs (16h00–16h45)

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

Os dois templates: o **techno** tem 7 seções (A, B, C, E, Fill 1, D, F); o **synthwave**
tem 7 (A, B, Fill 1, C, E, D, B). A song 12 tem a ordem própria dela. A song 13 é uma seção
só: 1-03 var **E**, WAIT. **No WAIT, o [START] avança para a próxima seção** (RM p.31).

Depois:

- MENU > PROJECT > **Start Song = 1**.
- **Backup:** MENU > FILE > BACKUP > USB EXTERNAL, nome `SHOW1`.

## 9. Passada (16h45–18h45)

- **Controller OFF.** No palco não há computador: ensaie sem ele.
- **Gravar:** QuickTime → Nova Gravação de Áudio, entrada **TR-1000** (o USB áudio da
  máquina).
- **O foco são as transições** (a tabela "As transições e o mute" da folha):
  - **pontes de pad:** 1→2, 2→3 (troca de kit), 6→7 (troca), 7→8, 8→9 (troca), 11→12
    (troca);
  - **half-time:** 5→6;
  - **diretas:** 3→4, 4→5, 9→10, 10→11. A 9→10 desliga o DRIVE do BD.
- **O mute do Sub 37:** GM-800 calado → knob EXT IN; GM-800 tocando → **Mono1 Level = 0**.
  Ensaie o caminho no menu até sair sem olhar.
- Anote na folha o que mudar nos alvos dos WAIT.

## 10. Correções e fechamento (18h45–19h45)

1. As correções da passada. Uma edição de bateria pelo Controller é PTN + Play de novo,
   ou o grid nos Launchpads, sempre seguida de WRITE. **Atenção:** depois de um Play,
   confira o Shuffle do PTN SETTING.
2. **Os ajustes do show** (a tabela "Ajustes" da folha). Agora sim:
   - **TX Note = OFF**
   - **Tx Edit Data = OFF** (CC não mexe no Sub 37 nem no GM-800)
   - USB MIDI Through e Soft Through = OFF
   - MIDI Out 1 = MIDI, **MIDI Out 2 = MIDI**
   - **Tx Program Change** = só o que o T3 decidiu
3. **Backup final:** MENU > FILE > BACKUP, para o **pendrive E** para o INTERNAL, nome
   `SHOWFINAL`. Mais um `python3 show.py sub37-dump`, e o backup do GM-800 no pendrive.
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
| o chillwave sai reto | o Shuffle do PTN SETTING (3A.3); a serial não o escreve |
| o WRITE não guardou | repita com atenção na tela do WRITE; em último caso, o TR-REC (3B) só daquele pattern |
| o GM-800 muda de cena sozinho | o Rx Program Change dele (1.5) |
| o GM-800 some na troca de kit | é o T5: pad em silêncio na troca e recomeçar depois |
| o Sub 37 vaza no público durante o cue | o mute é na TR: knob EXT IN (GM-800 calado) ou Mono1 Level = 0 |
| o Sub 37 não recebe as notas | `python3 lp_tr1000.py ports` → `--indice N` |
| o Sub 37 perdeu tudo | `python3 show.py sub37-restaurar set/backup/<arquivo>.syx --sim` (sobrescreve os presets que o arquivo tiver) **[NÃO TESTADO]** |
| a TR perdeu tudo | MENU > FILE > RESTORE do pendrive (`PRESHOW` ou o mais novo) |

## O que NÃO foi verificado no hardware (e depende de domingo)

1. **O projeto 16:** se a serial lê e escreve nele igual ao projeto 1; se ele já tem os
   kits de fábrica (001, 012, 056); o IMPORT de kit entre projetos. (T0/T1)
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
7. **O som:**
   - dos 12 patterns;
   - dos 3 kits, escolhidos pelo **nome**, sem ouvir;
   - das trocas de INST;
   - dos sends do mix;
   - da caixa gated feita de INST + reverb curto.
   Nada disso foi ouvido.
8. **O Shuffle no PTN SETTING:** que ele soa como swing a +20/+30 e fica salvo no WRITE.
9. **O BIT RDCT:** só existe num GEN de sample (RM p.65). Não se sabe se os INSTs do 056 são
   de sample.
10. **O Sub 37 inteiro:**
    - o step entry por MIDI;
    - o REST/TIE pelos botões durante o REC;
    - o glide entre notas ligadas;
    - o OSC2 a +3 semitons como acorde;
    - o dump e o restaurar por SysEx;
    - o nome da porta USB.
11. **O sync:**
    - se o Sub 37 começa no 1 com o START da TR;
    - qual Track Sync soa mais junto;
    - se o GM-800 segue o clock do MIDI OUT 2.
    (T2)
12. **O Program Change:** o Sub 37 trocando de preset, e o **GM-800 ignorando** o PC da TR.
    (T3)
13. **O EXT IN em Mono:** os dois synths separados; o menu exato do Mono1/Mono2 Level; o
    side chain no pad. (T8)
14. **A troca de kit cortando o EXT IN** (Sub 37 e GM-800): as 4 pontes de pad dependem
    disto. (T5)
15. **Trocar de song tocando:** o half-time 5→6 e as diretas dependem disto. (T4)
16. **O GM-800 inteiro:**
    - os **números dos tones** (a Sound List não está no projeto);
    - os nomes dos menus;
    - se trocar de cena corta o pad;
    - o EV-5 como volume;
    - se o BOSS Tone Studio existe no Mac e ajuda.
17. **Os alvos de tempo dos WAIT:** são planejamento, não medida. O total planejado é
    2h53, mais as 6 pontes de pad (~30–60 s cada).
18. **As pontas da faixa de BPM** (40–300): só 124,5 e 128 foram testados. O show usa
    88–134.
