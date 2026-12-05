# Tarefa 0: auditoria do mapeamento (05/12/2026)

Esta auditoria responde à Tarefa 0 do `PROMPT-SHOW-TECHNO.md` com o que está nos arquivos
deste projeto. Os números de seção são da `REFERENCIA.md`. Feita **offline**, sem hardware.

**Revisão de 05/12, à tarde:** o show passou a ser TR-1000 + Sub 37 + **GM-800**, meio
techno e meio synthwave. Os dois synths entram no EXT IN em Mono. Os níveis L0–L4, o
checksum e a decisão A não mudam. O que entrou foi a seção 5 (o GM-800) e a seção 6 (o que
o synthwave pede e a serial não faz).

## 1. Origem: não existe mapeamento SysEx

A premissa do prompt tem um erro: **este projeto não tem, nem nunca teve, um mapa SysEx
da TR-1000.** O que ele tem é um **protocolo serial próprio da Roland**, decifrado por
engenharia reversa do TR-1000 App 1.10.

Como foi decifrado:

- **O transporte (2.1b, medido em 08/10/2026):** o App não fala MIDI com a máquina. O `lsof`
  do processo mostrou `/dev/tty.usbmodem31101`, uma serial **USB CDC ACM** que a TR-1000
  expõe ao lado do USB MIDI. O MIDI Monitor não viu nada porque não havia nada a ver.
- **A captura:** o `espiao/espiao_serial.c` entra numa **cópia** re-assinada do App
  (`DYLD_INSERT_LIBRARIES`) e grava cada byte lido e escrito na serial. As capturas
  `.serlog` estão em `capturas/`.
- **O formato (2.1c):**
  - a hipótese "é SysEx Roland por dentro da serial" **caiu**: só 0,2–0,3% dos bytes caem
    em quadros `F0..F7`, e por acaso;
  - é um protocolo binário little-endian a **230400 baud**, com pacotes `0x14` (12 B) e
    `0x15` (16 B + carga);
  - essa regra enquadra 100% das capturas, nas duas direções, sem sobrar um byte.
- **Escrita e leitura:**
  - escrita: `01 <bloco> <x> <y> <índice> <u32>`, que a máquina confirma com `03`;
  - leitura: `82 …` → `02 …` + n × u32.

O Model ID e o firmware:

- **Model ID:** não se aplica, porque não é SysEx (REFERENCIA 3).
- **Firmware:** o aperto de mão devolve a versão em ASCII, **`"1.22"`**. Tudo foi medido
  com o 1.22, entre 08 e 15/10/2026. Se a máquina foi atualizada depois disso, nada aqui
  está garantido.
- **Conferência no domingo:** o log do ON diz a versão (`TR-1000 (versão 1.22)`). É o
  passo T1.2 do `DOMINGO.md`.

**O conflito com a MIDI Implementation Chart não existe.** A chart marca SysEx como ✗, e
está certa: a TR-1000 não edita pattern por SysEx MIDI. O `roland.py` (SysEx Roland) é
herança da TR-8S e **não escreve nada** na TR-1000. **Consequência: não há `.syx` para
gerar.** Um `.syx` mandado à TR-1000 pela porta MIDI não faria nada (2.3, 3).

## 2. Nível de capacidade, medido contra o que o hardware confirmou

| nível | o quê | estado | evidência |
|---|---|---|---|
| **L0** | notas e CCs oficiais | **parcial, testado**. As notas transmitidas por disparo foram **medidas** (7.3). O PC de pattern foi **testado** (F4.4: só com Rx Program Change ON; PC n → pattern n, sem Bank Select). O PC de kit foi **medido** em 15/10: muda o kit tocando (7.10). Os CCs ficaram só no manual: não foram usados nem testados aqui | REFERENCIA 2.3, 7.3, 7.8, 7.10 |
| **L1** | escrever steps (track, step, velocity, variação) | **TESTADO NO HARDWARE e OUVIDO** | C3.1/C3.2 (a 1ª escrita, ouvida), ROTEIRO-F1 inteiro (velocity 66/127, layer B, var B com a A tocando), F3.2 (PROB, SUB, START, ALT), F3.4 (chain, FILL 2, Scale, LAST da variação), F4.8 (tempo). O **▶ Play** da aba Ritmos (o caminho deste show) rodou na máquina em 15/10 e funcionou |
| L1, sem ouvido | CYCLE, FILL 3/4, **FIRST/LAST por track**, DIRECTION `[96]` | **o portão aceita, ninguém ouviu** | CLAUDE.md; REFERENCIA 7.8 ("ainda não escritos por nós"), 7.10. São o teste **T6** |
| L1, fora | ACCENT | **não gravável por decisão** (a máscara é conhecida; o accent é feito no painel). No show, o accent vira velocity 127 | campos.py, REFERENCIA 7.6 |
| **L2** | parâmetros de kit/instrument | **parcial, testado e ouvido**. Sends, PAN, GAIN, REVERB, DELAY, LFO e MASTER FX (F2). Routing e side chain: SOURCE, MSTR DEP, RELEASE, POLARITY (F3.3). **NÃO mapeados:** a escolha de INST/GEN, o filtro, o amp e os parâmetros de GEN de cada track. O SC DEPTH do EXT IN foi visto no App (bloco 9, índice 516), mas não está ligado a nada nosso | REFERENCIA 7.5, 7.6; parametros.py |
| **L3** | songs (seções, modos, tempo) | **nada mapeado, nem em teoria**: nenhum endereço de song foi capturado. A entrada é **manual** (RM p.31–32) | — |
| **L4** | ler de volta | **TESTADO**. A leitura `82/02` foi conferida contra o painel (2.1c, 7.8). Cada escrita espera o `03` da máquina (`ConexaoTR1000.escrever`) e o Controller relê o pattern a cada 0,5 s. Limite: só se lê o que o próprio App leu (`CAPTURAS_DE_REFERENCIA`) | REFERENCIA 2.1c, 7.4 |

**Uma ressalva que muda o plano:** nada nosso grava na **memória**. Tudo cai no buffer de
edição, e **religar descarta** (medido na C4.1). O WRITE do painel continua sendo do Luan,
e o WRITE seguido de religar nunca foi testado com uma escrita nossa (critério 6 adiado,
REFERENCIA 3.1). É o teste **T1.5** do domingo.

## 3. Checksum

- **O protocolo serial não tem checksum.** Um pacote é: tipo, canal, origem, destino,
  2 × u32, tamanho e carga. A regra enquadra todas as capturas sem um byte de sobra, e o
  `conexao_serial` copia os cabeçalhos byte a byte dos que o App mandou (REFERENCIA 2.1c).
- **O `roland.py`** (herança da TR-8S, não usado na TR-1000) calcula
  `(128 − soma % 128) % 128`, sobre endereço + dados. É o padrão Roland em 7 bits, sem o
  erro de carry de 8 bits. O `TesteRoland` o confere contra a única mensagem real da TR-8S.

## 4. Decisão: pipeline A, pela serial (não `.syx`)

Como **L1 está comprovado**, a bateria vai pela serial:

- **Hoje:** os 12 patterns (T1–T6, S1–S5 e a irmã S1b) entram no formato da aba Ritmos
  (`set/gerado/ritmos_show.json`, gerado do `set/show.yaml`).
- **Domingo:** o Luan aperta o **▶ Play** do TR-1000 Controller, um pattern por vez, e
  grava com o **WRITE do painel**.

**Por que não um `send_tr1000` novo:** o Play já faz tudo o que o prompt pede de um sender,
e já rodou na máquina. Um segundo programa escrevendo na serial seria um caminho de
escrita nunca testado, e o projeto tem **um dono só da serial** (REFERENCIA 7.8).

| o prompt pede | o que existe |
|---|---|
| pausa entre mensagens | 12 escritas por tick do motor; cada uma espera o `03` (`motor.ESCRITAS_POR_TICK`) |
| confirma por RQ1 | o `03` de cada escrita + a releitura do pattern a cada 0,5 s, que a tela mostra |
| para no primeiro erro | `_escrever_diario`: para na primeira recusada, sem repetir |
| backup antes | a **foto da sessão** antes de escrever; o **Restaurar** devolve |
| validação de endereço | toda escrita passa pelo portão (`conexao_serial.conferir_pacote`); o `show.py escritas` passa as 2420 no portão hoje, offline: nenhuma recusada |

**Fallback B (as grades):** `set/saida/grades.html` / `.md`, uma página por pattern, com a
lista de steps no jeito do TR-REC. Ficam prontas para o caso de a serial falhar no T1.

| gerador do prompt | aqui |
|---|---|
| `gen_grids` | `python3 show.py grades` |
| `gen_tr1000_syx` | `python3 show.py escritas`: o log de cada pacote, conferido no portão. Sem `.syx`, pelo item 1 |
| `send_tr1000` | aba **Ritmos → SHOW → ▶ Play** no Controller |
| `sub37_step_entry` | `python3 show.py sub37 --preset 16-01` |
| `gen_gm800_scenes` | `python3 show.py gm800`: a ficha das cenas (seção 5) |
| `gen_show_sheet` | `python3 show.py folha` |
| (backup do Sub 37) | `python3 show.py sub37-dump` / `sub37-restaurar` |

Todos aceitam `--dry-run`.

## 5. GM-800: as cenas não se montam por software aqui

**O projeto não tem nada do GM-800:** nem SysEx, nem captura, nem editor. Um `grep` por
"GM-800"/"GM800" no código só acha o `show.yaml` e o `show.py`. Por isso:

- **As cenas são montadas à mão**, pela ficha `set/saida/gm800.html` / `.md` (`python3 show.py
  gm800`). São 10 cenas, uma página cada:
  - parte 1 = pad, parte 2 = lead;
  - CTL1 liga/desliga a parte 2, CTL2 = HOLD do pad ou o delay, EV-5 = volume;
  - reverb, delay e os acordes da song.
- **O BOSS Tone Studio** do GM-800, se estiver instalado no Mac, pode encurtar a montagem.
  **Não verificado:** nada no projeto diz que ele existe ou o que ele faz.
- **Os números dos tones** são os que o prompt sugere, da Sound List oficial. O PDF não está
  em `manuals/`, então **nenhum número foi conferido**. A ficha tem uma coluna "conferido"
  para marcar na tela do GM-800.
- **O Program Change:** a TR manda PC no Pattern Ch. 10 (pattern) e no Kit Ch. 1 (kit,
  REFERENCIA 7.10), e o MIDI OUT 2 leva isso ao GM-800. O GM-800 fica com o **Rx Program
  Change OFF**, ou com o canal dele no 16. O nome exato do menu não foi conferido.

## 6. O que o synthwave pede e a serial não faz (conferido no manual, RM)

| pedido | o que há | como fica |
|---|---|---|
| swing | Shuffle por pattern (PTN SETTING, p.26), por track (p.19) e no master (TEMPO, p.18) | **não é gravável** (`biblioteca.py`): `shuffle:` no `show.yaml` vira um passo de painel antes do WRITE |
| caixa gated + clap no layer B | não há reverb "gated"; existe o INST **"Snare & Syn.Clap"** (caixa no layer A, clap no B) | troca de INST do SD no kit 057 (prioridade 1); RVB send alto (o Play escreve) + REVERB TIME curto e AMP DECAY curto no painel |
| lo-fi (BIT RDCT) | o BIT RDCT só existe num GEN de **sample** (p.65) | só pega se o INST escolhido for de sample; senão, um MFX de lo-fi (não verificado) |
| LinnDrum | não está na GEN/INST List | 707 (kit 057 "707 Kit 1") e os INSTs 808/909 |
| EXT IN em 2× mono | Ext In Mode = Mono, Mono1 Level, Mono2 Level (p.49, SOUND) | o mute do Sub 37 com o GM-800 tocando é o Mono1 Level = 0. O menu exato (SYSTEM ou PROJECT) fica para conferir |
| MIDI para o GM-800 | MIDI Out 2 = MIDI / DIN SYNC / THRU (p.47) | MIDI Out 2 = MIDI; o clock vai junto |

**A troca de kit e o GM-800:** a troca de kit corta todas as fontes (p.16). Agora o pad do
GM-800 também passa pela TR. Por isso as 4 trocas do set caem numa **ponte de pad** (o
stop entre BPMs), e o `show.py` recusa uma troca de kit em outra transição. Se o corte pegar
o EXT IN (teste T5), a ponte tem um buraco na troca.
