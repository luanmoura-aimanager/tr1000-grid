# TR-1000 Grid — Referência

Base de conhecimento do projeto: o que se sabe do protocolo da TR-1000, de onde veio cada
coisa, e o que falta. **Ler antes de mexer em qualquer coisa** — a seção 3 separa o que
está provado do que é só dedução, e essa distinção é o que impede retrabalho caro.

Estrutura e método herdados do `../tr8s-grid/REFERENCIA.md`, onde a TR-8S foi decifrada
entre 08 e 18/08/2026. **Nada medido na TR-8S é fato aqui** — entra como hipótese.

Etiquetas usadas em todo o documento (e nos comentários do código):

| etiqueta | significa |
|---|---|
| **(medido DD/MM)** | visto nesta TR-1000, com o método da 3.2 |
| **(manual X p.N)** | está no manual da Roland. Diz o que a máquina *pode*, não o que *faz* aqui |
| **(catálogo)** | ordem de nomes no binário do TR-1000 App 1.10 (2.2). Hipótese forte de ordem, nunca endereço |
| **(TR-8S)** | era assim na TR-8S. Hipótese fraca |
| **(deduzido)** | inferência nossa |

---

## 1. Objetivo do projeto

Dois Launchpad Mini MK3 lado a lado (16×8) editando **o pattern interno da TR-1000** por
SysEx, em tempo real, como o tr8s-grid faz com a TR-8S. Decisão de 07/10/2026: **só SysEx no
pattern interno** — nada de sequenciador externo mandando notas. A máquina toca sozinha, e o
pattern sobrevive com o Mac desligado.

O que a TR-1000 traz e o grid quer aproveitar (manual RM p.12–31):

- **10 tracks** (BD SD LT HT RS HC CH OH CC RC — não há MT) **+ ACCENT + TRG**: 12 linhas
- **Layer A/B** nos quatro primeiros (dois GEN misturados pelo MIX); **ALT** nos outros seis
- **8 variações + 4 fills** (a TR-8S tinha 2 fills), FIRST/LAST STEP por variação **e por
  track** (polimetria), DIRECTION por track (FWD, BWD, P-P, RND...)
- Por step: VELOCITY, START (micro-timing), SUBSTEP (1/2, 1/3, 1/4, Flam, tercinas 1–4,
  quiálteras 1–5), PROB, **CYCLE** (1/1, 2/2, 1/3, 5/8, "1st Only"...), slice
- STEP LOOP, ROLL, snapshots, MORPH, motion

Prioridades combinadas: linhas com layer A/B e ALT; variação e step **por track**;
parâmetros de step; página de performance.

---

## 2. Protocolo

### 2.1 Portas — (medido 07/10/2026)

`lp_tr1000.py ports`, TR-1000 na USB, App fechado:

| direção | nome | uso |
|---|---|---|
| in/out | `TR-1000` | clock, notas, CC (manual) |
| in/out | `TR-1000 CTRL` | onde o App fala — candidata ao SysEx, como a `TR-8S CTRL` |
| in | `TR-1000 MIDI IN` | a DIN de entrada vista pela USB (deduzido) |
| out | `TR-1000 MIDI OUT 1`, `TR-1000 MIDI OUT 2` | as DIN de saída (deduzido) |

`TR-1000` é prefixo de `TR-1000 CTRL`: abrir por trecho de nome pega as duas. O código usa
`portas.porta_exata`.

**Formato SysEx: desconhecido.** O `roland.py` assume a família moderna da Roland
(`F0 41 <dev> <model> <cmd> <addr 4B> <dados> <chk> F7`, RQ1 = 11, DT1 = 12) porque era o da
TR-8S e é o que o App de uma máquina Roland de 2025 quase certamente usa — mas o **model
ID** e o próprio formato só ficam provados na sessão C1. O decodificador não precisa saber o
model ID: ele acha o tamanho pelo checksum.

**Identity Request universal (`F0 7E 7F 06 01 F7`): sem resposta** (medido 07/10/2026),
mandado na CTRL e na comum, escutando as três entradas por 1,5 s cada, App fechado. Isso só
diz que a TR-1000 não responde a *este* pedido — **não** que ela não tem SysEx (regra 7 do
Método). Consequência prática: o autoteste do `sniff` não tem como provar o listener na
CTRL antes da C1; até lá, silêncio na CTRL é ambíguo.

### 2.1b O App NÃO fala MIDI por padrão — fala serial USB (medido 08/10/2026)

A primeira tentativa da C1 não viu **nada** no MIDI Monitor, e não era o filtro: com o App
reiniciando sob escuta (`rtmidi` cru nas três entradas `TR-1000*`, clock filtrado, 3 min, o
PID do App trocando no meio), **zero** mensagens. O `lsof` do processo do App mostrou o
motivo:

```
12u CHR /dev/tty.usbmodem31101
```

A TR-1000 expõe, além do USB MIDI e do áudio, uma **interface serial USB (CDC ACM)**:
`ioreg` mostra `Roland TR-1000` → `AppleUSBCDCCompositeDevice` → `AppleUSBACMControl`/
`AppleUSBACMData` → `IOSerialBSDClient` = `/dev/cu.usbmodem31101`. O App 1.10 usa essa porta
por padrão. O App não abre o USB direto (os únicos IOUserClient dele são de GPU), não usa
rede e não tem endpoint MIDI privado (a enumeração CoreMIDI com `kMIDIPropertyPrivate` só
mostra `TR-1000`, `CTRL`, `MIDI OUT 1/2`, `MIDI IN`, todos públicos).

**"Use CTRL Port" não troca o transporte com o App aberto, e a UI não tem a opção**
(medido 08/10/2026). O `~/TR1000 User/settings.xml` tem `<ctrlPort user="…"/>`, e a string
"Use CTRL Port" está no binário. A sequência observada:

| hora | o que aconteceu | `ctrlPort` no arquivo |
|---|---|---|
| antes de 14:00 | eu troquei 0 → 1 com o App fechado | 1 |
| 14:00:22 | App aberto (pid 16057); abriu a serial; 120 s de escuta `rtmidi`: zero MIDI | **0** às 14:00:40 (mtime 14:00) |
| 14:36:22 | o Luan abriu a ⚙ do App (só tem *Scale Factor*) e o App regravou o arquivo | **1** |
| 15:04 | o mesmo App segue na serial: `lsof` mostra o fd em `0t2394308` (~2,4 MB trafegados desde 14:00) | 1 |

Ou seja: o valor em memória parece ser 1 (foi o que ele gravou às 14:36), e mesmo assim o
App fala pela serial. O que **não** se sabe: se um App aberto **do zero** com `1` já salvo
troca de transporte. A C1-S0 responde de graça (a cópia lê o mesmo arquivo): se o
autoteste disser "abriu a serial = NAO", é isso. A interface não tem a opção — a ⚙ só
oferece *Scale Factor*, e o ☰ é Import/Export Sample, Transfer Backup/Project, Reload/Write
Inst, Init Generator, About. É código herdado do app do SP-404MKII (as strings estão no
mesmo binário).

**O App conversa o tempo todo**, não só no boot: ~2,4 MB em ~65 min, uns 600 B/s. Ou seja,
ele faz polling — provável fonte do `cur_step`/`cur_vari` (2.2).

**Plano B — espiar a serial (implementado em 08/10/2026):**
- **`espiao/espiao_serial.c`:** biblioteca que entra no processo do App por
  `DYLD_INSERT_LIBRARIES` e grava cada byte lido e escrito em `/dev/tty.*`/`/dev/cu.*`,
  com hora em ns. **Só observa**: chama a função real e devolve o que ela devolveu.
  - Intercepta: `open`, `openat`, `close`, `read`, `write`, `readv`, `writev`, `ioctl` e
    `tcsetattr`.
  - É exatamente o que o App importa para a serial: `nm -u` mostra também `poll`, `fcntl`,
    `tcgetattr` e `cfsetspeed`. A porta é achada por IOKit (`IOServiceGetMatchingServices`).
- **A cópia do App:** o App tem hardened runtime (`flags=0x10000(runtime)`), e com ele o
  dyld ignora `DYLD_INSERT_LIBRARIES`.
  - `espiao.py preparar` faz uma **cópia** em `~/Library/Caches/tr1000-grid/` e a re-assina
    ad hoc, sem a flag.
  - O App não confere a própria assinatura: não importa `SecCode`, não tem entitlements nem
    segmento `__RESTRICT`.
  - O original em `/Applications` não é tocado.
- **Formato `.serlog`:** cabeçalho `TR1KSER1` + versão u32. Cada registro é
  `t_ns u64 | tipo u8 | fd u32 | n u32 | n bytes`.
  - Tipos: `S` início (o pid vai no campo fd), `O` open, `C` close, `R` read, `W` write,
    `I` ioctl, `T` tcsetattr.
  - Leitor: `tr1000_serial.py` (`bruto`, `estatisticas`). Todos os comandos do
    `tr1000_sysex.py` aceitam `.serlog`, que passa pelo mesmo caminho do `.mmon`.
- **Hipótese H1** **(deduzido)**: a serial carrega SysEx Roland (RQ1/DT1).
  - Por quê: o `ReadAllParametersReq` do App e a TR-8S.
  - O leitor remonta os quadros `F0..F7` sobre o fluxo, porque `read()` corta onde quiser,
    e conta os bytes que caem **fora** de quadro: muita sobra = H1 errada.
- **Conferido de mesa, sem o App** (08/10/2026): um programa de teste numa pty com caminho
  `.../dev/tty.teste`, rodando com o espião injetado.
  - Um DT1 escrito em dois `write` voltou como um quadro.
  - Dois quadros lidos num `readv` só saíram separados.
  - O `tcsetattr` mostrou 115200.
  - O `tr1000_sysex.py parse` leu o `.serlog` direto.
- **Ainda não rodou com o App**: o `preparar` (a re-assinatura da cópia) fica para o Luan
  rodar. A sessão C1-S0 é o teste de verdade.

Outras coisas na pasta `~/TR1000 User/`: `update.zip` (27 MB, o firmware baixado pelo App) e
`app_version.xml`. O firmware fica **intocado**.

### 2.1c O protocolo da serial — C1-S0, 08/10/2026 (medido, salvo onde marcado)

Captura: `capturas/2026-10-08-s0-autoteste.serlog` (1,77 MB, 14 886 registros). O App foi aberto
pela cópia do espião, esperou "Connected", e foi fechado com Cmd+Q. Máquina parada.
Autoteste: espião carregou, abriu `/dev/tty.usbmodem31101`.

**A porta:** `tcsetattr` a 9600 e logo depois a **230400** baud.

**H1 caiu.** Não é SysEx Roland: só 0,2–0,3% dos bytes caem em quadros `F0..F7`, e por
acaso. É um protocolo binário próprio, little-endian, em **pacotes**:

| tipo (`& 0x7F`) | tamanho | forma |
|---|---|---|
| `0x14` | 12 B fixos | `[tipo][canal][orig][dest][u32][u32]` |
| `0x15` | 16 + n | `[tipo][canal][orig][dest][u32][u32][u32 n]` + n bytes de carga |

Essa regra enquadra a captura **inteira**, nas duas direções, com **zero** byte sobrando:
- App → máquina: 86 KB em 5963 pacotes
- máquina → App: 1,43 MB em 9141 pacotes

`tr1000_serial.py pacotes` mostra a conversa.

O resto da forma dos pacotes:
- **Bit 7 do tipo** (`0x94`/`0x95`) aparece só no **canal `02`**: o aperto de mão inicial e
  um tráfego periódico de 160 B. O canal `08` leva todo o resto.
- **orig/dest** **(deduzido)**:
  - O App manda `40 F0` (o poll) e `41 F2` (os pedidos).
  - A máquina responde `F0 00`.
  - Parecem endereços de origem/destino de dois "serviços" de cada lado.

**O aperto de mão:**
- O App manda `94 02 40 F0 FE C0 00 00 00 84 03 03`.
- A máquina responde 43 B terminando em ASCII `"1.22"`, provavelmente a versão do
  firmware **(deduzido)**.

**O poll:**
- O App manda `14 08 40 F0 9B 00 00 00 00 00 00 05` a cada ~100 ms: 4680 vezes.
- A resposta foi **sempre** `14 08 F0 00 1B 00 00 01 00 00 00 07`.
- Hipótese: "nada mudou"; a C1-S5 (mexer no painel com o App aberto) testa.

**Listas** (pedido `14 08 41 F2 <cmd> … 01` → um `14` de cabeçalho + um `0x15` por item, a carga
começando por `<id da lista> <índice u16>`):

| cmd | id | itens | conteúdo |
|---|---|---|---|
| `87` | `08` | 104 | categorias ("ALL", "BD E", "BD A", "SD E", …) |
| `85` | `06` | 442 | GENs ("808 Bass Drum", "909 Snare Drum", "8X Conga", …) |
| — | `06` (282 B) | 2121 | caminhos de sample (`A:/Roland/TR-1000/SAMPLE…`) |
| `8D` | `0e` | 331 | INST ("TR-808-1000 BD", …) — bate com as 331 da INST List |
| `8B`? | `0c` | 128 | nomes de kit ("Dub Techno Kit", …) |

**O endereço, corrigido em 08/10/2026 (knob-bd-tune):** toda carga de parâmetro é
`<cmd u8> <bloco u16> <x u16> <y u16> <índice u16> …`. O que eu tinha lido como "instância
u32 nos 16 bits de cima" são **dois u16**:
- **y** = track (0..9 = BD..RC) ou layer (0/1);
- **x** = slot de sample (0..499), no bloco 156.

**O pattern entra no endereço, no `x` — medido em 08/10/2026 (C4):**
- **Ao vivo, selecionando o 1-02 no painel:**
  - os blocos 116+ com `x = 0` continuaram dizendo "Dub Techno";
  - o **bloco 3** mudou em `[21]` **1 → 2** (o número do pattern, 1 = 1-01) e em `[36]`
    `0x3200` → `0x2FA8` (**tempo × 100**: 128 → 122).
- **No boot do App com o 1-02 selecionado (`capturas/2026-10-08-boot-1-02.serlog`):** o
  App leu **todos** os blocos de pattern (116–152) com **`x = 1`**; no 1-01 tinha sido
  `x = 0`. Então **x = número do pattern − 1**.
- **Conferido no painel:**
  - "Groovy Beach", 122 BPM;
  - var A BD em 1, 12, 15;
  - SD em 5, 13, 14, 15, 16 — o Luan viu 14 e 15 **fracos**, e os valores são `0x42` (66)
    e `0x4A` (74) contra `0x50` (80) nos normais. **Reforça que o byte do meio é a
    velocity.**
- **2-01 (`boot-2-01`), outro banco:** o App leu os blocos com **`x = 16`**, o 17º pattern
  (8 bancos × 16). Painel: "Weoow...", 165 BPM, BD var A em 1 e 7 — ✅. No bloco 3:
  - `[2]` = `[3]` = `[4]` = **índice global** (0, 1, 16) — é o `x`, e é o que o código usa;
  - `[21]` = pattern **dentro do banco**, 1..16 (1, 2, 1 — não é o global, como eu tinha
    deduzido com dois patterns só);
  - `[36]` = tempo × 100 (12800, 12200, 16500).
- **A diferença da TR-8S:** lá o pattern entrava no endereço como `pattern*16+var` no 2º
  byte. Aqui é um campo próprio (`x`). A leitura ao vivo (`sessao_c4.py pattern`) lê o
  bloco 3, calcula o `x` e lê o resto — **122 leituras em 0,04 s**.
- **Religar a máquina descartou a edição não salva** (o step 2 do BD na var A voltou a
  apagado). Medido na C4.1.
- **A regra das leituras continua:** só se lê um `x` que o App já leu numa captura de
  referência (`CAPTURAS_DE_REFERENCIA`). Para liberar outro pattern, captura-se o boot do
  App com ele selecionado.

**A ESCRITA — medida em 08/10/2026, captura `knob-bd-tune`** (o Luan girou o TUNE do
GENERATOR do BD no App, ~28 s):

```
App → máquina   01 <bloco> <x> <y> <índice> <u32 valor>        escrita
máquina → App   03 <bloco> <x> <y> <índice> <índice>           confirmação (857 das 864)
```

- 864 escritas, **todas** no mesmo endereço: bloco **156**, x **126**, y 0, índice **962**.
- O BD do kit usa o GEN de sample "Hybrid Kick 03", então o TUNE do GENERATOR mexe no **slot
  de sample** 126, e não num parâmetro do track — o mesmo bloco 156 que o boot lê
  (índices 718..987 por slot).
- Valores: começou em **509**, foi até **0** e até **1000**, terminou em 1000. Faixa
  0..1000, centro ~500 **(deduzido)**.
- Antes de escrever, o App releu só esse parâmetro: `82 9C 00 7E 00 00 00 C2 03 01 00` (n = 1).
- **A máquina guardou o valor (medido, round-trip):** o Luan abriu o App original de novo
  depois da captura, e o TUNE do BD apareceu no **máximo** — o App lê os valores da máquina
  ao abrir, então o 1000 estava nela. Isso prova que a máquina **aceitou**, não que o som
  mudou (Método, regra 9): o Luan não sabia como soava antes. O kit é o 001 "Dub Techno
  Kit", BD "DubTechno Kit BD". **Deixado em 1000; o original era 509.**
- `tr1000_serial.py escritas` lista as escritas de uma captura.

O que isso destrava: o mesmo `01` deve escrever **qualquer** índice, inclusive os steps.
Ex.: BD var A step 2 layer A = bloco 118, x 0, y 0, índice 1249 + 4·1 + 0 = 1253.
**Hipótese — nenhum byte nosso foi mandado à máquina** (portão da fase 0, 3.1).

**Os parâmetros — o achado principal:**
- **Pedido** do App (carga de um `0x15`):
  `82 <bloco u16> <instância u32> <índice u16> <n u16>`
- **Resposta** da máquina:
  `02 <bloco u16> … <índice u16> <n u16>` + **n valores u32**
- O tamanho fecha sempre. O bloco 3, por exemplo, volta com n = 292 → 1168 B de valores.
- A instância anda de 65536 em 65536: o número está nos 16 bits de cima.
- **O índice parece global**: um número único por parâmetro, de 112 a ~2880. Ele é
  candidato a casar com o catálogo do App, 2.2 **(deduzido)**. Mas o catálogo foi
  deduplicado pelo linker, então a posição na lista de strings ≠ índice. A ponte certa é
  a tabela de descritores do binário, ainda não lida.

O App leu **139 blocos, 438 leituras (bloco × instância)** no boot (`tr1000_serial.py
blocos`). A estrutura que salta aos olhos — **dedução** sobre números medidos, a confirmar
com gestos (C1-S3/S4, C2):

| blocos | índice / n | instâncias | leitura provável |
|---|---|---|---|
| 3 | 112 / 292 | 1 | sistema/projeto |
| 4–13 | vários, pequenos | 1 (o 13: 10) | kit (o 13 por track?) |
| 16–24, 26–34, …, 106–114 | os mesmos 9 subblocos (565/27, 2856/30, 2651/15, 2628/11, 2690/11, 2715/27, 602/22, 592/10, 624/40), 10 grupos de 10 em 10 | **2** nos grupos 16, 26, 36, 46; **1** nos outros 6 | **os 10 instrumentos**. Os 4 primeiros têm **layer A/B**, exatamente BD SD LT HT (manual) |
| 116 | 988 / 248 | 1 | **cabeçalho do pattern** |
| 117–152 | 12 grupos de 3: 1236/13, 1249/131 (×10), 1380/144 (×10) | | **8 variações + 4 fills**: cabeçalho da variação (13), parâmetros do track na variação (131, ×10 tracks), **steps** (144, ×10 tracks) |
| 156 | 718 / 270 | 500 | os 500 slots de sample (strings em u32) |

**Correção da primeira leitura:** os steps estão no bloco **118 + 3v** (n = 131), não no
119. O 119 + 3v (144) estava vazio e casa com `motion0..95` + `motion_valid0..47` = 144 do
catálogo.

#### A leitura do pattern CONFERIDA NO PAINEL (08/10/2026)

`tr1000_serial.py pattern capturas/2026-10-08-s0-autoteste.serlog` contra o que o Luan viu
na máquina parada:

| o que se leu na captura | o painel |
|---|---|
| bloco 116: nome `"Dub Techno"` (um caractere ASCII por u32), depois `0x3200` = 12800 → **128,00 BPM** | ✅ "Dub Techno", 128 |
| var A, BD: steps 1, 5, 9, 13 | ✅ LEDs vermelhos em 1 5 9 13 |
| var A, OH: 3, 7, 11, 15 | ✅ |
| var A, SD: nota no 1º slot em 4 e 12; nota só em slot posterior em 2 7 9 10 13 15 16; o resto sem nota | ✅ **vermelho** em 4 e 12, **verde** em 2 7 9 10 13 15 16, apagado/cinza no resto |
| var H, BD: os 16 steps só com `FF` | ✅ todos apagados |

**Layout do bloco de steps** (n = 131, instância = track 0..9 = BD..RC) — **medido** onde o
painel conferiu, **deduzido** no resto:

- `[0..63]`: 16 steps × **4 slots** (`[step*4 + slot]`). **Os slots são LAYERS, não
  sub-steps.**
  - **Medido** em 08/10 nos 12 bancos do Dub Techno: os tracks de layer (BD SD LT HT) só
    usam os slots 0 e 1; os simples (RS…RC) só o slot 0.
  - Slot 0 = **layer A** (ou o som normal), slot 1 = **layer B**. Slots 2–3 sem uso visto;
    o ALT dos tracks simples é o candidato **(deduzido)**.
  - `0x00` = vazio; `0xFF` = pausa; outro valor = **nota**.
  - Um step ligado e desligado de novo vira `FF`, não `0`: visto na var H do BD entre a S0
    e o ruido-1.
  - **O step toca se algum slot tem nota (medido).**
  - **Cores no painel (medido no SD da var A):** layer A tocando (com ou sem o B) =
    **vermelho**; só o layer B (`FF nota`) = **verde**.
  - **Step ligado no painel (medido, `step-bd2`):** var A, BD, step 2: slots `0 0 0 0` →
    `A503C A503C 0 0`, os dois layers — igual aos outros BD do pattern. Contra o
    `ruido-2`, só isso mudou no pattern. Fora dele, o bloco 3 `[128]` foi de 8 para 1.
- O valor da nota, ex.: `0xA503C` = `A` `50` `3C`.
  - O byte do meio parece a **velocity**: `0x50` = 80, a "Normal Velocity" do manual;
    `0x5A` = 90; os CH variam `0x32`…`0x68`, como chimbal humanizado **(deduzido)**.
  - `0x3C` = 60 e o nibble `A` sem leitura ainda.
- `[64..79]`: todos `0x64` = 100 — **probability 100%** **(deduzido)**.
- `[80..130]`: zeros quase sempre; um `3` no step 1 do SD (`[96]`). Candidatos: sub_step,
  cycle, shift **(deduzido)**. **Resolvido pela C5 (10/10/2026), ver 7.6:** PROB `[64+s]`,
  SUB `[80+s]`, CYCLE `[98+s]`, START `[114+s]`.

Parece que **o App lê o pattern inteiro ao abrir** — o obstáculo da TR-8S ("não há editor
de pattern para sniffar") não existe aqui. A **leitura** do pattern está provada contra o
painel. **Escrita: nada provado** — o App só leu; o comando de escrita ainda não apareceu
(C1-S3).

 — (catálogo, 07/10/2026)

O binário do App (`/Applications/Roland/TR-1000 App.app`, versão 1.10, framework JUCE —
código compartilhado com o app do SP-404MKII, cujas strings aparecem junto) tem uma tabela
**contígua** de 2400 nomes de parâmetro, em ordem. `python3 catalogo_app.py` a extrai e a
fatia em blocos pelas âncoras abaixo (os nomes dos blocos e as fronteiras são nossos):

| bloco | começa em | o que tem (resumo) |
|---|---|---|
| sistema | `Bright` | display, Auto Save, Project Num, atenuações das saídas |
| midi | `Device ID` | Omni, Pattern Ch., Kit Ch., Inst Note (normal, A, B, Alt) de cada track, Through, **Tx/Rx Bank Select**, Tx/Rx Edit Data, Tx Nudge, Tx Shuffle, MIDI Out 1/2, MIDI Mode |
| performance | `KIT_NUM` | `KIT_NUM`, `PTN_NUM`, `NEXT_PTN_NUM`, VOLUME, SEQ_TRIG, SEQ_START, `LAST_STEP`, `MUTE_BTN`, ACCENT, SUB_BTN, Shuffle, MOTION_REC, Nudge, RANDOM_PTN, `SUB_STEP_MODE`, PTN_SEL, CTRL_KNOB1..11, `FILLIN_SEL_BTN`, MANUAL_TRIG_BTN, CurTempo, LEVEL SLIDER1..11, `seq_run`, **`cur_step_master`, `cur_step0..10`, `cur_vari_master`, `cur_vari0..10`**, `vari_req`, `sw_fill`, seq_song_mode, `fillin_state`, `loop_step_sw`, `loop_step0..15`, `roll_sw`, motion_knob_tmp0..53 |
| projeto | `Tempo Source` | Tempo Sync, TR-REC Mode, Fill In Trigger, Pattern Lock, Normal/Weak Velocity, Mute Mode, Track Sync, Sync Delay, Ext In, Trig In/Out |
| kit | `CUSTOM LED` | cores, nomes, sends, side chain, mods, layers, níveis A/B, nomes de sample |
| pattern | `Name1` | nome (16), **Tempo, Variation**, Flam Space, MOTION SW, Accent, Accent Depth, KIT Ref SW, Master Prob, Pattern Gain, TRK GAIN1..10, Scale, Scale Trk1..11, Shuffle Trk1..11, **Begin/End Step A..H, Fill 1..4, Track1..11**, End Step Track SW1..11, AUTO SW/CYC, grooves, QUANTIZE |
| step | `Accent Weak` | Trigger, **`note0..`, `probability0..`, `sub_step`, `cycle`, `shift`, `trk_shift`**, motion, param, valid, pattern, mode, loop, variation, grv_timing, grv_velo |
| hardware | `ANA DEBUG` | calibração e detecção dos circuitos analógicos — **nunca tocar** |
| efeitos_inst | `PRE DLY` | parâmetros de reverb/delay/MFX/IFX e dos GEN |

O que isso muda em relação à TR-8S:

- **A variação que toca é legível, por track** (`cur_vari0..10`), se esse bloco for o que
  parece. Na TR-8S não estava em lugar nenhum que a gente lesse, e o grid deduzia contando
  clock (`CicloVars`), com "?" quando não sabia. Aqui o playhead pode ser exato e polimétrico.
- **`ServerApp::ReadAllParametersReq`** existe: o App lê tudo ao abrir. Na TR-8S, o
  obstáculo registrado era "o App da TR-1000 edita só kits, não há editor de pattern para
  sniffar" (tr8s REFERENCIA 8). O catálogo mostra que o App **conhece** o pattern e o step,
  e o boot deve ler ao menos o cabeçalho do pattern — a C1 diz.
- A performance tem a mesma cara do bloco `01 00 00 00` da TR-8S (kit, pattern atual,
  próximo pattern...) **(TR-8S)**.

**Ressalva principal — é vocabulário, não layout** (achado na revisão de 07/10/2026): a
tabela sai da seção de strings do binário, onde o linker guarda cada string idêntica **uma
vez só**. Os 2400 nomes têm **zero** repetidos, o que já denuncia a deduplicação: o `CTRL1`
de cada instrumento, os `PRM1..`, os `LEVEL` aparecem só na primeira ocorrência, e um bloco
de 10 instrumentos vira um conjunto de nomes. A ordem só é candidata a ordem de offset onde
os nomes são únicos por natureza — a performance (`cur_step0..10`) e o cabeçalho do pattern
(`Begin Step A..H`) — e mesmo ali é hipótese.

Outras ressalvas: a ordem dos nomes **não** é prova de ordem de offset — parâmetros de 2 bytes,
reservas e alinhamento quebram a correspondência um-para-um. E as contagens das séries
(`note0..63`; `probability`, `sub_step`, `cycle`, `shift` e `valid` em `0..15`; `motion0..95`;
`variation`, `grv_timing` e `grv_velo` em `0..127`) ainda não têm interpretação. Os de 16
casam com 16 steps; `note0..63` pode ser 16 steps × 4 sub-steps; 128 pode ser 8 variações × 16.
Hipóteses, nada mais.

### 2.3 O MIDI documentado — (manual MIC p.1–2, RM p.46–48)

Vale como plano B de leitura e para a página de performance, não como caminho de escrita
do pattern:

- **Canais:** Pattern Ch. 10 (troca pattern e kit), Kit Ch. 1 (só kit)
- **Notas** (Single Ch.): BD 36 (A 35, B 99), SD 38 (40, 104), LT 43 (41, 105), HT 50 (48, 112),
  RS 37 (ALT 56), HC 39 (54), CH 42 (44), OH 46 (58), CC 49 (61), RC 51 (63), TRG 84. Em
  `tr1000.NOTAS_PADRAO`. Mudáveis em MENU > SYSTEM > MIDI > Inst Note
- **66 CCs**, Tx e Rx (`tr1000.CC`), com `Rx/Tx Edit Data` = ON. MORPH = 89, MFX ON = 15,
  AFX ON = 19. **Sem CC:** mute, variação, fill, steps, accent level, volume, tempo
- **Program Change** 0–127, sem Bank Select na chart (mas o catálogo tem `Tx/Rx Bank
  Select` — divergência a medir)
- **Clock, Start, Continue, Stop**; **SPP** só em Song Mode
- **SysEx:** ✗ na chart. A da TR-8S também era ✗ — a chart não é evidência de ausência

**Falta no `manuals/`:** o documento *MIDI Implementation* (Owner's Manual p.1), separado
da Chart. Se a Roland publicou algum mapa SysEx, é lá. Baixar antes da C1.

---

## 3. O que está provado vs. deduzido vs. desconhecido

| item | estado | onde |
|---|---|---|
| nomes e quantidade das portas | **medido 07/10** | 2.1 |
| clock contínuo na `TR-1000` **mesmo parada**; `start`/`stop` chegam; notas transmitidas por disparo | **medido 08/10** | 7.3 |
| sem resposta ao Identity Request | **medido 07/10** | 2.1 |
| nada chegou na CTRL nem na MIDI IN em 8 s parados | **medido 07/10** (sem autoteste na CTRL — ambíguo) | 7.2 |
| formato Roland RQ1/DT1 na CTRL | **(deduzido)** da TR-8S e da existência da porta | 2.1 |
| o App fala por **serial USB** (`/dev/tty.usbmodem*`), não MIDI, com `ctrlPort` = 0 | **medido 08/10** | 2.1b |
| "Use CTRL Port" = 1 com o App já aberto: segue na serial; a UI não tem a opção | **medido 08/10** | 2.1b |
| "Use CTRL Port" = 1 num App aberto do zero | **desconhecido** — a C1-S0 diz | 2.1b |
| o App fala com a máquina continuamente (~600 B/s) | **medido 08/10** (`lsof`, offset do fd) | 2.1b |
| a serial carrega SysEx Roland (H1) | **falso — medido 08/10** (C1-S0: 0,2% em quadros) | 2.1c |
| transporte: serial USB a 230400, pacotes `0x14` (12 B) / `0x15` (16 + n), enquadramento sem sobra | **medido 08/10** | 2.1c |
| leitura de parâmetros: `82 bloco inst índice n` → `02 …` + n × u32 | **medido 08/10** | 2.1c |
| ler o pattern pela serial (nome, tempo, steps 118+3v, slots 0/FF/nota) | **medido 08/10**, conferido no painel | 2.1c |
| slots 0/1 do step = layer A/B; vermelho = A, verde = só B | **medido 08/10** | 2.1c |
| piso de ruído entre dois boots sem gesto: zero (139 blocos iguais) | **medido 08/10** (`ruido-1`/`ruido-2`) | 2.1c |
| bloco 3 `[128]` = variação selecionada no painel (8 = H, 1 = A) | **(deduzido)** de dois diffs; a C5 achou a seleção no **cabeçalho `[18]`** (máscara) | 2.1c, 7.6 |
| **PROB, SUB, CYCLE, START do step; ACCENT; ALT; LAST STEP; Scale; variação/chain; MUTE; FILL; STEP LOOP**: onde moram | **medido 10/10, painel** (C5/C5b, gesto + foto + diff); **nenhum escrito por nós** | 7.6 |
| bloco 3 `[3]` = índice global do pattern (0..127), `[2]` = o kit atual; `[21]` = pattern no banco; `[36]` = tempo × 100 | `[2]`=`[3]`=x **medido 08/10** (1-01, 1-02, 2-01); a separação kit `[2]` / pattern `[3]` **medida 15/10** pelo PC de kit, o `[3]` como pattern **(deduzido)** até o F5 | 2.1c, 7.10 |
| blocos de pattern: `x` = índice global do pattern | **medido 08/10** (boot do App em 1-01, 1-02 e 2-01, conferidos no painel) | 2.1c |
| velocity no byte do meio da nota; `[64..79]` = probability | **medido 10/10** (C5: velocity 90 → 40 no byte do meio; PROB 100 → 50 em `[64+s]`) | 7.6 |
| comando de escrita: `01 bloco x y índice u32` → `03 …` | **medido 08/10** (App escrevendo; nunca por nós) | 2.1c |
| o mesmo `01` escreve steps (bloco 118+3v) | **(deduzido)** — é o teste C3 | 2.1c |
| espião grava `read`/`write` da serial, quadros remontados | **medido 08/10** (pty e com o App) | 2.1b |
| **escrita nossa de um step (`01`) obedecida: bumbo some/volta, LED apaga/acende vermelho** | **medido 08/10, OUVIDO** (C3.1, C3.2) | 3.1 |
| **escrita nossa de parâmetro de kit (TUNE do sample do BD) obedecida** | **medido 08/10, OUVIDO** e conferido no App (C3.3) | 3.1 |
| os 74 parâmetros das controladoras (mixer, reverb, delay nos 4 types, LFO, MASTER FX nos 19 types): endereço e faixa | **medido 09–10/10** (o App escrevendo; nunca por nós) | 7.5 |
| x dos blocos de kit = o do bloco 3 `[2..4]` quando os três coincidem | **medido 10/10** (F2.9: no 1-02, o PAN escrito com x = 1 mudou o som tocando); com eles diferentes, o kit é o `[2]` (15/10, só ele mudou com o PC de kit); os blocos de kit no x do `[2]` **(deduzido)** até o F5 | 7.5, 7.10 |
| escrita nossa de parâmetro pelas controladoras | **medido 10/10, OUVIDO** (ROTEIRO-F2 inteiro) e conferido no App | 7.5 |
| os 8 tracks do meio (SD..CC) nos parâmetros por track: o mesmo passo do BD ao RC | **(deduzido)** — o App foi visto só no BD e no RC; SD PAN/RVB/DLY **ouvidos** no F2.2 | 7.5 |
| **a sessão serial morre com 1–3 s sem pedido**: depois disso a máquina não responde; uma conexão nova (aperto de novo) volta na hora | **medido 10/10** (1 s ok, 3 s não; lendo a cada 1–2 s, viva por 47 s) | 2.1c |
| model ID | **não se aplica** à serial (não é SysEx); a versão `"1.22"` vem no aperto de mão | 2.1c |
| o LAST por track (polimetria) **escrito por nós** pelo Play (`last_trk` do show) | **não ouvido**: o portão aceita o `[84/95/106 + track]` desde a C5; o T6 do `DOMINGO.md` | 7.11 |
| ordem dos parâmetros por bloco | **(catálogo)** | 2.2 |
| endereços de qualquer coisa | **desconhecido** | |
| RQ1 inválido envenena a CTRL? | **desconhecido** — tratar como sim | CLAUDE.md |
| a máquina empurra estado sozinha? | **desconhecido** (a TR-8S empurrava o step atual) | C0/C1 |
| o painel transmite nota/CC/PC? | **desconhecido** (a TR-8S não transmitia CC) | C0 |

### 3.1 Critério de saída da fase 0 (o portão)

Reescrito em 08/10/2026 para a realidade da serial (2.1b/2.1c): não há SysEx nem model ID.
A fase 1 (o grid escrevendo) só começa quando **todos** estes forem **medidos**:

| # | critério | estado |
|---|---|---|
| 1 | Formato da mensagem provado em captura real (enquadramento sem sobra, aperto de mão com versão) | ✅ 08/10 (C1-S0) |
| 2 | Ler o pattern pela serial e conferir no painel | ✅ 08/10 (Dub Techno, var A/H) |
| 3 | **Um step desligado e ligado por escrita NOSSA (`01`), ouvido pelo Luan** | ✅ **08/10 — desligar (C3.1) e ligar (C3.2), ouvidos** |
| 4 | Endereçamento pattern × variação provado em **3 patterns** diferentes | ✅ **08/10** — 1-01 Dub Techno, 1-02 Groovy Beach, **2-01 "Weoow..." 165 BPM (outro banco, x = 16)**, os três conferidos no painel |
| 5 | Step atual / variação que toca lidos com a máquina tocando | ✅ **08/10 — pela porta MIDI comum**: `start`/`stop` + clock 24 ppqn + notas transmitidas (7.3). Pela serial, não existe: o App não acompanha o step |
| 6 | WRITE (gravar o pattern) seguido de religar a máquina, e o step sobrevivendo | ⏸ **adiado por decisão do Luan (08/10/2026)** — não bloqueia o grid: ele grava com o **WRITE do painel**. O comando de WRITE do App (OVERWRITE) nunca foi capturado |

**Fase 1 aberta em 09/10/2026** — o grid (`motor.py`, `launchpad.py`, `ROTEIRO-F1.md`).
Ver 7.4.

**Decisão de 08/10/2026:** a fase 0 está **suficiente**, com os critérios 1–5 cumpridos e o 6
adiado. A fase 1 (o grid nos Launchpads) pode começar. Até o critério 6 ser feito, nada
nosso grava na memória da máquina: tudo o que o grid escrever fica no buffer de edição, e
**religar descarta** (medido na C4.1).

**C3.1 — 08/10/2026, a primeira escrita nossa, OUVIDA:**
- **O que saiu:** `sessao_c3.py step2 desligar`, máquina tocando só a var A do Dub Techno.
  Dois pacotes `01` byte a byte iguais ao formato do App: bloco 118, x 0, y 0, índices 1253
  e 1254, valor `FF`.
- **O que voltou:** `03` para os dois; releitura `FF FF`.
- **O Luan, na frente da máquina:** o bumbo do step 2 **sumiu**, o LED do step 2 **apagou**,
  e a máquina **seguiu tocando** sem parar nem engasgar.
- **Captura:** `capturas/2026-10-08-c3-step2-desligar.serlog`.
- **Uma lição:** a primeira tentativa não mandou nada, nem pelo Terminal (Enter vazio) nem
  pelo `!` (sem teclado). A trava do `sim` segurou as duas, e daí veio o `--sim`.
- **Para ouvir o step é preciso que a máquina toque SÓ a variação editada.** Ela estava
  encadeando A → B…, e o step 2 só soava em parte do tempo.

**C3.2 — 08/10/2026, ligar de novo, OUVIDO:**
- **O que saiu:** `sessao_c3.py step2 ligar`, o valor `0xA503C` (o que o painel tinha posto
  em `step-bd2`) nos dois slots.
- **O que voltou:** `03` nos dois, releitura `A503C A503C`.
- **O Luan, na frente da máquina:** o bumbo do step 2 **voltou**, o LED acendeu
  **vermelho** (layer A tocando, como a 2.1c previa), e a máquina seguiu tocando.
- **Captura:** `capturas/2026-10-08-c3-step2-ligar.serlog`.

**C3.3 — 08/10/2026, o TUNE do BD de volta ao original, OUVIDO e conferido no App:**
- **O que saiu:** `sessao_c3.py tune 509`, um `01` no bloco 156, x 126, índice 962,
  valor 509. O pacote é **idêntico byte a byte** ao primeiro que o App mandou em
  `knob-bd-tune`.
- **O que voltou:** `03`; releitura 1000 → 509.
- **O Luan:** o BD ficou **mais grave**. Abrindo o App original, o TUNE apareceu **bem no
  centro**.
- **Captura:** `capturas/2026-10-08-c3-tune-509.serlog`.
- A máquina voltou ao estado de antes das capturas: step 2 do BD aceso, como o Luan
  deixou em `step-bd2`, e TUNE 509. Nada foi gravado com WRITE.

**Com C3.1 + C3.2 o critério 3 do portão está cumprido:** lemos e escrevemos steps do
pattern interno da TR-1000 pela serial, e a máquina obedece de ouvido. Faltam os critérios
4–6 (três patterns, step atual tocando, WRITE + religar).

**Revisão do PR #2 (08/10/2026) — o que ela mudou:**
- **A prova do boot vazio tinha sido sobrescrita.** O MIDI Monitor ficou aberto e salvou
  por cima três vezes, já ouvindo as portas virtuais do Logic. Restaurada do commit
  original (idêntica byte a byte à de 00:47); o `TesteRevisaoPR2` trava o conteúdo.
- **As capturas da C3 não se sobrescrevem mais.** Abrem com `"x"`, e uma segunda rodada no
  mesmo dia ganha `-2`, `-3`… As versionadas foram conferidas: cada uma tem a escrita real.
- **Toda saída passa por um portão** (`conferir_pacote`):
  - escrita na lista;
  - leitura só dentro do que o App leu;
  - fora isso, só o aperto de mão.
- **Escrita de dois slots interrompida no meio** diz o que já mudou e relê o estado.
- **Robustez da conexão:**
  - a entrada é limpa ao abrir;
  - o enquadramento descarta "tamanhos" absurdos;
  - a escrita na porta tem prazo;
  - porta caindo vira erro tratado.

A escrita da C3 passa só por `sessao_c3.py` → `conexao_serial.py`, com **lista de 3
endereços** no código (`ESCRITAS_PERMITIDAS`: os dois slots do step 2 do BD na var A e o
TUNE do sample do BD), os bytes mostrados e `sim` digitado antes de cada uma. Os pacotes
são **byte a byte** iguais aos que o App mandou e a máquina aceitou (`TesteEscritaC3`).

### 3.2 Método: como descobrir coisas nesta máquina

> Copiado **sem mudança** do tr8s-grid (REFERENCIA 3.2 de lá). Os exemplos são da TR-8S;
> as regras valem iguais aqui, e foi por isso que vieram inteiras.

Destilado da sessão de 14/08/2026, que decodificou o mute, o ALT e o step atual em algumas
horas depois de meses de itens parados. O que mudou não foi a sorte — foram estas regras.
Elas custaram caro para aprender e são baratas de seguir.

**1. Autoteste sempre, e periódico.** Sem ele, "não apareceu nada" é ambíguo entre a
máquina calada e o listener surdo, e a leitura errada vira achado no documento. Foi o
autoteste que tornou confiável o resultado negativo do `sniff`, e foi a falta dele que
produziu os 15 endereços fantasma da 3.1 — a primeira versão do `varrer` conferia se a
máquina respondia **uma vez, no começo**, e não viu que ela morreu no meio.

**2. Piso de ruído antes de qualquer diff.** Dois snapshots sem tocar em nada, e compare.
Custa 10 segundos. Sem essa medida, um byte que muda sozinho — e existem, como o offset 90
do nó de pattern — vira "achado" no primeiro diff que você olhar.

**3. Um gesto por vez, e o inverso logo em seguida.** O valor tem que voltar. Mutar o BD e
desmutar o BD prova mais que mutar cinco instrumentos, porque o retorno elimina
coincidência.

**4. Segundo passe em todo achado.** Endereço de verdade responde duas vezes; falso
positivo não. É uma linha de código e teria matado os 15 fantasmas sozinha.

**5. Ler blocos, não sondar bytes.** Uma leitura de 128 bytes cobre o que 128 sondas
cobririam, é ~100× mais rápida e **não envenena a porta** (3.1). A varredura byte a byte
existe para mapear fronteiras de região, e é o último recurso, não o primeiro.

**6. O que muda sem motivo aparente merece uma pergunta antes de virar ruído.** O byte de
step atual (2.8) apareceu como "ruído que muda sozinho" num diff de mute e quase foi
descartado. Ele acabou consertando dois bugs do playhead.

**7. Teste negativo não vira afirmação geral.** O CC de LEVEL não silenciar virou "não dá
para silenciar por software", e essa frase ficou errada no documento por um dia — tempo em
que um recurso funcionando parecia impossível (seção 10). Registre o que **foi** testado,
não a generalização que ele sugere.

**8. A ordem certa é do barato para o caro.** `snap`/`snapdiff` nos endereços conhecidos →
leitura em bloco de regiões novas → varredura → MIDI Monitor. Cada degrau só se justifica
quando o anterior não alcança; a sessão de 14/08 quase começou pelo caro e teria gasto
várias religadas da máquina à toa.

**9. O que o hardware confirma vale mais que o que o round-trip confirma.** Escrever um
valor e reler prova que a máquina *aceitou*, não que ela *obedeceu*. O mute só virou fato
quando o Luan ouviu os chimbais sumirem.

---

## 5. Launchpad Mini MK3

Mesmo hardware do tr8s-grid, medido aqui em 07/10/2026: quatro portas com nomes idênticos
(`LPMiniMK3 DAW` e `LPMiniMK3 MIDI`, ×2). Toda a seção 5 da REFERENCIA de lá vale: programmer
mode (`F0 00 20 29 02 0D 0E 01 F7`), notas = linha×10+coluna (11–88), CC 91–98 na fileira de
cima e 89…19 na coluna de cena, cor RGB por SysEx `F0 00 20 29 02 0D 03 ...`, `learn` com três
pads por aparelho para descobrir a rotação. A camada entra como `launchpad.py` na fase 1, sem
mudança de lógica.

---

## 6. Configurações da TR-1000 que importam — (manual RM p.47–48)

MENU > SYSTEM > MIDI. A anotar como estão na máquina do Luan durante a C0:

| parâmetro | por que importa |
|---|---|
| Pattern Ch. / Kit Ch. | onde o program change age |
| Tx/Rx Edit Data | sem ON, nenhum CC passa (página de performance) |
| Tx/Rx Program Change | |
| Rx Start Stop Cont | |
| TX Note / RX Note | se o painel manda nota quando toca — útil para a C0 |
| USB MIDI Through / Soft Through | eco que pode confundir uma captura |
| MIDI Mode | Single Ch. ou Each Track Ch. (muda o mapa de notas) |
| Tempo Sync (projeto) | Auto/MIDI/USB/INT — o Mac **não** deve virar mestre de clock sem querer |

---

## 7. Fase 0 — o plano de captura

Do barato para o caro (regra 8 do Método). O passo a passo para o Luan está no
`ROTEIRO-C0-C3.md`; aqui fica o porquê e o que cada um responde.

### 7.1 As sessões

| sessão | ferramenta | responde |
|---|---|---|
| **C0** escuta passiva | `lp_tr1000.py escutar` | clock parada × tocando; o painel transmite nota/CC/PC?; a máquina empurra SysEx? |
| **C1** sniff do App | ~~MIDI Monitor~~ → **espião da serial** (`espiao.py` + `tr1000_serial.py`, 2.1b) + `tr1000_sysex.py resumo/fx/diff` | **model ID**, formato, **mapa de endereços e tamanhos** (boot), lista branca de RQ1, keep-alive, mute, WRITE, formato de bulk |
| **C2** decodificar o pattern | `snap`/`snapdiff` (a portar do tr8s-grid), **só em endereços da lista branca** | layout do step, layer A/B, ALT, prob, sub, cycle, last step, máscara de variações, `cur_step`/`cur_vari` |
| **C3** primeiras escritas | um DT1 por vez, ouvido | o portão (3.1) |

Regra que atravessa todas: **nunca RQ1 em endereço que o App não pediu**.

### 7.2 Medições de 07/10/2026 (sessão zero, sem o Luan mexer)

- `ports`: tabela da 2.1
- `identidade`: ninguém respondeu (2.1)
- `escutar --segundos 8`: `TR-1000` mandou **409 clocks** (51 51 51 51 52 51 51 51 por
  segundo ≈ 127,5 bpm) e nada mais; CTRL e MIDI IN mudas. **O estado da máquina (parada ou
  tocando) não foi anotado**, então isto ainda não responde à armadilha 2. É a primeira
  pergunta da C0.

---

### 7.3 Critério 5 — o step atual vem pela porta MIDI comum (medido 08/10/2026)

**Pela serial não dá.** O que foi medido:
- `sessao_c4.py estado`, com a máquina parada e depois tocando, leu os blocos 3–12 cerca de
  17×/s. Só 7 valores mudaram, **os mesmos** parada ou tocando, todos com cara de LFO ou
  medidor:
  - `[47]`, `[56]`: senoide/triângulo;
  - `[53]`, `[59]`: dente de serra 0x37..0x6E;
  - `[71]`: rampa lenta;
  - `[168]`, `[169]`: ~0x12 com ruído.
- O App, com a máquina tocando (`app-tocando-2`, 90 s), só relê **6 parâmetros soltos** a
  cada ~1,5 s, e nenhum muda. Ele não mostra o playhead, então não o acompanha. O catálogo
  tem `cur_step0..10`, mas em nenhum endereço que o App leia.

**Pela porta MIDI `TR-1000`:**

| medida | resultado |
|---|---|
| **clock com a máquina PARADA** | **sim**, contínuo, 66/s a 165 BPM. A armadilha 2 da TR-8S **vale aqui**: clock não prova que está tocando |
| **START** | chega `start` (0xFA). As notas do step 1 chegam ~3 ms **antes** dele |
| **STOP** | chega `stop` (0xFC). As notas param na hora; o clock continua |
| **notas** | uma `note_on` por disparo, canal 10, com velocity (accent = 92, normal = 80; HT layer B = 50), nas notas padrão da chart (BD 36, HT A 48 / B 112, CH 42, RC 51, HC 39, TRG 84…) |
| **TRG** | no 2-01 toca em **todo** step (a cada ~91 ms = semicolcheia a 165 BPM). É do pattern, não regra |

**O que o grid faz com isso** (fase 1):
- Conta clock a partir do `start`: 6 pulsos por semicolcheia na scale 16th.
- Para no `stop`.
- Usa as notas transmitidas como **conferência**: o step em que o BD do pattern lido tocou
  tem que bater com a contagem.
- **Polimetria**: com o FIRST/LAST STEP por track lido do bloco 116, o playhead de cada
  linha é calculado; não é lido da máquina.

Capturas: `capturas/2026-10-08-c4-estado*.serlog`, `app-tocando*.serlog`,
`c4-start.txt`, `c4-stop.txt`.

### 7.4 Fase 1 — como o grid lê e escreve (09/10/2026; F1 PASSOU no hardware no mesmo dia)

**Resultado do ROTEIRO-F1 (09/10/2026, o Luan na frente da máquina):**

| passo | o que | resultado |
|---|---|---|
| F1.0 | `learn` | ✅ esquerdo origem 88 (girado), direito 81 — a mesma geometria do tr8s-grid |
| F1.1 | o grid lê o 1-01 | ✅ BD, SD (vermelho/verde) e as outras linhas visíveis batem com o painel |
| F1.2 | um step pelo grid | ✅ acende no painel, o bumbo soa; desligar também. E o **inverso**: editar no painel aparece no grid |
| F1.3 | velocity 66 e 127 | ✅ **66 aparece e soa fraco, 127 forte** — a fórmula `nota(vel)` está **provada** |
| F1.4 | layer B | ✅ **verde** no grid e no painel, e **só o layer B soa** |
| F1.5 | playhead | ✅ anda em tempo **depois de um START**. Com o grid ligado e a máquina já tocando, não aparece até o próximo START (limite previsto) |
| F1.6 | troca de pattern no painel | ✅ o grid segue (1-01 → 1-02 → 1-01) |
| F1.7 | rolagem; variação B | ✅ CC e RC aparecem com ▼. Editar a **var B enquanto a máquina toca a A** funciona: o step só soa quando a máquina vai para a B |

**Uma confusão que o roteiro precisa evitar:** há dois "B" no grid.
- A **variação B** fica no topo do Launchpad esquerdo.
- O **layer B** é o botão "Session" do Launchpad direito.

O Luan apertou o primeiro achando que era o segundo. O ROTEIRO-F1 agora diz qual é qual pelo nome impresso no botão.

**Ideia registrada:** adotar a máquina já tocando ao ligar o grid. As notas transmitidas (o TRG toca todo step no 2-01; o BD no step 1) dão a fase sem esperar o próximo START.

- **Ler:** a cada ~0,5 s, o bloco 3 (`[2]` = x do pattern selecionado) e os 10 blocos
  `bloco_de_steps(v)` da variação mostrada (n = 131 a partir do índice 1249). Se o x mudou,
  limpa tudo e relê. Pela medida da C4: ~0,04 s para o pattern inteiro.
- **Escrever um toque:** `01 <bloco_de_steps(v)> <x> <track> <1249 + 4·step + slot> <valor>`.
  - Um pacote por slot, e o cache só muda depois do `03`.
  - **Slots:** layer A = 0, layer B = 1. O modo `AB` escreve os dois (o que o painel faz);
    track simples só o 0.
  - **Desligar = `FF`**, como o painel.
  - **Velocity:** `nota(vel) = 0xA0000 | vel << 8 | 0x3C`. Deduzida de cinco valores lidos,
    **provada no F1.3** (66 fraco, 127 forte, no painel e de ouvido).
- **Playhead:** MIDI clock da porta `TR-1000`.
  - O `start` zera; 6 pulsos por step (scale 16th **assumida**); dá a volta em 16
    (**assumido**); o `stop` apaga.
  - Clock com a máquina parada é ignorado, porque só o `start` liga.
- **Limites desta fase:**
  - não sabe qual variação está tocando;
  - sem ACC/TRG;
  - sem scale/last step;
  - não grava.

### 7.4b A sessão serial morre parada (medido 10/10/2026)

A primeira rodada da C5 falhou: o aperto de mão respondeu, mas a primeira leitura, **37 s
depois** (o tempo até o Enter), não. Medido em seguida, só com leituras:

| espera desde o último pedido | resposta |
|---|---|
| 1 s | ✅ |
| 3, 4, 5, 7, 10, 20, 30, 40 s | ❌ nenhuma |
| lendo a cada 2 s por 47 s | ✅ 23 de 23 |
| conexão nova depois da falha | ✅ na hora; nada travou, ao contrário da CTRL da TR-8S |

- **O App faz isso sozinho:** ocioso, ele relê uns parâmetros a cada ~1,5 s
  (`app-tocando-2`). Era o keep-alive dele.
- **O grid nunca viu o problema** porque lê a cada 0,5 s.
- **Explica a C3:** a `sessao_c3` "não mandou nada" quando esperou o `sim` digitado. O
  aperto já tinha sido feito, e a sessão morreu enquanto ela esperava. Foi atribuído ao
  EOF.
- **A correção:** `ConexaoTR1000.perguntar` substitui o `input()`, lendo 1 valor do bloco 3
  a cada `MANTER_VIVA_A_CADA` = 1 s enquanto espera. A `sessao_c3` e a `sessao_c4 c5` a
  usam.

### 7.6 C5 — onde moram o step, a performance e o cabeçalho (medido 10/10/2026, painel)

`sessao_c4.py c5`, `c5b` e `c5c` (esta com **séries**: um clique por foto, e o Luan digita o
que o visor mostra). Os `[n]` abaixo são **posições na leitura**. O índice absoluto é a
posição mais o início da faixa: steps 1249 + n, cabeçalho 988 + n, bloco 3 112 + n.

O método:
- uma foto de tudo que o App lê no boot (439 leituras, 0,1 s);
- **um** gesto no painel, outra foto, o diff;
- o gesto inverso, e a conferência.

O piso de ruído parado foi 0. Tocando, foram 16 valores do bloco 3, todos medidores.
Capturas `capturas/2026-10-10-c5-3.*` e `c5b.*`.

**Nada disso foi escrito por nós.** É o painel escrevendo e a serial lendo. Escrever em
qualquer um destes é ampliar a regra: **decisão do Luan, por grupo**.

**No bloco de steps** (118 + 3v, y = track; `s` = step 0..15):

| campo | índice | valores vistos |
|---|---|---|
| nota (slot 0/1) | `[4s + slot]` | velocity no byte do meio: 90 → 40 (`A5A3C` → `A283C`) |
| **ALT** (tracks simples) | o slot 0 ganha o bit 23 | `0` → `8A503C`; o 2º toque com LAYER [B] deixou `8A323C`, ALT com velocity fraca (o roxo fraco) |
| PROB | `[64 + s]` | 100 → 50 (`64` → `32`) |
| SUB STEP | `[80 + s]` | **mapa inteiro (c5c):** 0 = OFF, 1 = 1/2, 2 = 1/3, 3 = 1/4, 4 = Flam, 5–8 = Triplet 1–4, 9–13 = Quad 1–5 |
| CYCLE | `[98 + s]` | **mapa inteiro (c5c):** 0..35 = 1/1, 1/2, 2/2, 1/3, 2/3, 3/3 … 8/8 (o "a/b" vale b·(b−1)/2 + a − 1), 36 = 1st Only, 37 = Except 1st |
| START (micro-timing) | `[114 + s]` | **−100..+100**, com sinal em 32 bits (−100 = `FFFFFF9C`; c5c) |
| `[96]`, `[97]`, `[130]` | — | sem leitura ainda |

**O comportamento do painel** (explica os efeitos colaterais):
- Pôr SUB num step **regrava a nota com a velocity padrão** (90 → 80).
- Com o [SUB] aceso, apertar um step que **já tem nota o apaga**.

**ACCENT:** fica no **1º dos 3 blocos da variação** (117 + 3v), y = 0, `[0]`.
- É uma **máscara de 16 bits em nibbles**, como na TR-8S: o nibble k são os steps 4k+1..4k+4,
  e o bit j é o step 4k+j+1.
- O 1-01 tem `1111` (steps 1, 5, 9 e 13); o accent no step 6 deu `1131`.

**No cabeçalho do pattern** (116):

| campo | índice | valores |
|---|---|---|
| Scale | `[36]` | 0 = 8th(T), 1 = 16th(T), 2 = 16th, 3 = 32nd (os quatro medidos) |
| variação escolhida / chain | `[18]` | máscara: A = 1, B = 2, A+B = 3 |
| FIRST STEP da variação | `[60 + v]` | 0-based: 0 → 2 = step 3 (c5c) |
| LAST STEP da variação | `[72 + v]` | 0-based: 15 → 11 = step 12 |
| FIRST STEP do track | `[84 + track]` | 0 → 2 (c5c), com a mesma chave `[106 + track]` |
| LAST STEP do track | `[95 + track]` | 15 → 7, com a chave "track com FIRST/LAST próprio" em `[106 + track]` 0 → 1 |
| FILL (PLAY) | `[119]` | 0 = FILL1, 1 = FILL2 |

**No bloco 3** (estado; não é do pattern):

| campo | índice | valores |
|---|---|---|
| **MUTE** | `[12]` | máscara por track: o SD mutado deu 2. `[11]` = 1 com o modo MUTE aceso (confirmado sozinho na c5c) |
| **STEP LOOP** | `[150]` | 1 com o modo ligado |
| step segurado no loop | `[151 + s]` | segurar o STEP 5 acendeu o `[155]` (também mudaram `[172]` = 84 e `[177]` = 1) |
| tela/modo do painel | `[131]` | 0, 4, 7 conforme a tela; não é dado |

**Abrir a Routing Matrix no App não lê nada novo** (captura `routin`, 10/10/2026, apagada em
12/10 depois de conferida): nenhuma escrita, só o polling do bloco 3 e um `(13, 0, 9) [558]`
(o DLY SND do RC), que o boot já lê. A página usa o que o App leu no boot.

**Side chain e routing** (App escrevendo; `sidechain` e `routing-2`, 10/10/2026). O App foi
visto escrevendo neles, então cabem na regra de hoje; mas nenhum knob nem página os usa
ainda (PR D).

| o quê | bloco | índice | faixa |
|---|---|---|---|
| SIDE CHAIN SOURCE | 12 | 546 | 0..18 (OFF, BD A&B, BD A, BD B, SD A&B … HT B, RS, HC, CH, OH, CC, RC) |
| RELEASE | 12 | 548 | 1..1000 |
| CURVE | 12 | 549 | 0..1000 |
| POLARITY | 12 | 550 | 0 = DUCK, 1 = GATE |
| HLD STEP | 12 | 552 | 0..32 |
| HLD MODE | 12 | 553 | 0 = TIME, 1 = STEP |
| SC DEPTH do REVERB / DELAY / EXT IN | 5 / 6 / 9 | 2372 / 2414 / 516 | 0..1000 |
| **FX ROUTE** (a Routing Matrix) de BD..RC | 13, y = track | 559 | 0 = THROUGH, 1 = MASTER FX, 2 = ANALOG FX |
| FX ROUTE do RVB / DLY / EXT | 5 / 6 / 9 | 2369 / 2411 / 517 | idem |

O **MSTR DEP** e o **HLD TIME** foram girados no App e ele não escreveu nada. Pelo **painel**
([SHIFT]+[KIT], página SIDE CHAIN) a c5c achou os dois:
- **MSTR DEP** = bloco 12, **551** (o kit estava em 1000; é o C1 da 2ª página);
- **HLD TIME** = bloco 12, **547** (o kit estava em 20; o fim à direita deu 500).

Esses dois são **medidos pelo painel**, não pelo App.

**Efeito colateral do painel (c5c):** o [SHIFT]+STEP do FIRST STEP também gravou `FF` nos 4
slots daquele step do track selecionado.

**Surpresa:** na `c5b`, o Flam foi parar na **Fill 1** (bloco 142), não na var A. O gesto
`fill` da 1ª rodada deve ter deixado a Fill 1 como alvo de edição.

### 7.7 O layout da fase 2 (decidido pelo Luan, 10/10/2026)

**Layout A, "uma página para cada coisa".** Desenho em
https://claude.ai/artifact/G8Zu9Zd3rDyRfEgK4DfMun; etiquetas em `adesivo.pdf`, geradas por
`gen_adesivo.py --medido 93`.

- **Steps** como hoje, 16 colunas nos dois aparelhos.
  - **▲ / ▼ trocam direto entre dois bancos** (ideia do Luan, 10/10/2026, 22:30): BD SD LT
    HT **RS HC** CH OH, ou BD SD LT HT **CC RC** CH OH. O CC divide a linha do RS, e o RC a
    do HC; BD e SD ficam independentes.
  - As etiquetas laterais são BD, SD, LT, HT, RS/CC, HC/RC, CH, OH.
  - **Sem linhas de accent e de TRG nos Launchpads:** o accent é feito no painel da TR-1000
    (o Controller só o mostra).
- **Coluna lateral do esquerdo:** o MUTE da linha ao lado. Na página PAR, ela escolhe o
  track.
- **Topo direito:** bancos, layer AB/A/B, e as páginas **PAR** (96), **PERF** (97) e
  **ROUT** (98).
- **Borda direita:** a velocity. Na página PAR, ela escolhe o parâmetro (PROB, SUB, CYCLE,
  START, VEL, ALT).
- **Escrita liberada pelo Luan** para os quatro grupos aprendidos pelo painel (step,
  accent, cabeçalho, performance do bloco 3). Cada um entra na regra com a faixa medida
  e é testado num roteiro F3 antes de valer.
- **Etiquetas:** as de borda são as do tr8s-grid (12,3 mm para o botão de 15 mm: meio mm a menos de cada lado que no tr8s, pedido do Luan depois de colar). Os
  **números dos steps** são novos: 8 × 6,5 mm, pretos com letra branca, colados no bezel
  embaixo de cada coluna.

### 7.8 O TR-1000 Controller (10/10/2026; leitura testada em 10/10, ESCRITA no F3 em 12/10)

**Testado na máquina em 10/10/2026, 23:07, só com leituras** (o agente não escreve):

| o quê | resultado |
|---|---|
| ON pela API | ✅ TR-1000 (versão 1.22), os 2 Launchpads e as 2 controladoras |
| grade do 1-01 | ✅ BD 1, 5, 9, 13; SD vermelho 4, 12, verde 2, 7, 9, 10, 13, 15, 16 (igual ao F1) |
| accent / scale / tempo | ✅ 1, 5, 9, 13 (a máscara `1111` da C5); 16th; 128 BPM |
| kit, 99 parâmetros | ✅ batem com o App: MFX SIDE BAND FILTER/SBF2, DELAY PAN, REVERB HALL2, SIDE CHAIN BD B, MSTR DEP 1000, HLD TIME 20, BD em MASTER FX |
| tela | ✅ as 4 abas com os valores lidos; os nomes dos knobs mudam com o TYPE |
| OFF | ✅ uma conexão nova faz o aperto e lê o pattern na hora: a serial ficou livre |

**Resultado do `ROTEIRO-F3.md` (12/10/2026, o Luan na frente da máquina):** a primeira
escrita dos campos aprendidos pelo **painel**.

| passo | o quê | resultado |
|---|---|---|
| F3.1 | ON com o App da Roland aberto / fechado | ✅ recusa ("App esta aberto") / liga os 4 |
| F3.2.1 | step do BD pela tela | ✅ tela, Launchpad e painel concordam, liga e desliga |
| F3.2.2 | PROB 50 % no SD step 4 | ✅ de ouvido e no painel |
| F3.2.3 | SUB 1/2, START +50 | ✅ dois toques; atrasado; o painel mostra o mesmo |
| F3.2.4 | ALT no RS step 2 | ✅ roxo na tela, no Launchpad e no painel; o som ALT |
| F3.2.5 | bancos ▼/▲ no Launchpad | ✅ linhas 5–6 viram CC e RC; o toque cai no CC |
| F3.3.1 | PAN do SD pela tela, depois o knob | ✅ a caixa anda; o knob pega no caminho |
| F3.3.2 | MASTER FX TYPE = ISOLATOR, LOW | ✅ |
| F3.3.3 | Routing: SD em THROUGH | ✅ só o SD escapa do efeito |
| F3.3.4 | SIDE CHAIN: SOURCE, MSTR DEP, RELEASE, **POLARITY** | ✅ de ouvido. O **MSTR DEP** (551, vindo do painel) provado |
| F3.4.1 | MUTE do HT, pela tela e pela tecla lateral | ✅ os dois caminhos |
| F3.4.2 | chain A+B | ✅ alterna A → B |
| F3.4.3 | FILL 2 | ✅ o FILL IN TRIG toca a 2 |
| F3.4.4 | Scale 32nd | ✅ dobro da velocidade e volta |
| F3.4.5 | LAST da variação = 12 | ✅ a máquina volta no 12 |
| F3.4.6 | STEP LOOP | ⚠️ ver abaixo |
| F3.5 | OFF, depois o App da Roland | ✅ o App conecta |

**STEP LOOP:**
- **O `[150]` age:** com ele em 1, segurar o step 5 na tela repete o 5. Com ele em 0,
  segurar o 5 deixa a máquina **em silêncio**.
- **O LED do painel não acende,** e a tecla do painel não enxerga o nosso estado. O
  contrário funciona: ligar no painel aparece na tela.
- Por isso, segurar um step pela tela agora liga o `[150]` e devolve o valor dele ao
  soltar (fase 2b).

**O que a tela mostrou de errado:**
- **O playhead da tela pulava steps:** o polling era de 250 ms.
- **O playhead ignorava a Scale e o LAST:** corria até o 16 com o LAST em 12, e a máquina
  volta no 12.

Os dois foram corrigidos na fase 2b.

**Ainda não escritos por nós:** FILL 3 e 4, CYCLE e o FIRST/LAST por track (escritos pela
tela, mas não conferidos no F3).


O TR-8S Controller, para a TR-1000:
- **`servidor.py`:** stdlib, 127.0.0.1:**8734**, cookie HttpOnly + token em header + Host +
  Origin + CSP, e ações numa lista fechada.
- **`web/`:** ES modules sem build; abas Pattern, Mixer e Efeitos (a Performance entrou no
  Pattern na fase 2b).
- **`instalar_agente.py`:** o LaunchAgent, rodando uma cópia em `~/Library/Application
  Support/tr1000-grid`, com as capturas de referência do portão.
- **`criar_app.py`:** o `.app` no Desktop.
- **`icone.py`:** o ícone e o PNG do "Adicionar ao Dock".

**Um processo só é dono da serial:**
- O ON liga a máquina, os Launchpads e as controladoras.
- O OFF solta tudo.
- O ON recusa com o App da Roland aberto.

**O que a tela escreve:** o mesmo portão de sempre, `campos.py` + `parametros.py`. O accent
é só leitura, porque é feito no painel. O roteiro é o `ROTEIRO-F3.md`.

**Fase 2g (12/10/2026, F4.1b): o playhead anda como a máquina.**

No F4.1b, a chain A (LAST 12) + B (16) deixou o playhead perdido, e o LAST trocado tocando
o deixou atrasado. A causa era a conta: "steps desde o START" dividido pelo comprimento de
**uma** variação. Agora o motor anda a **sequência**:
- o estado é (variação, coluna);
- a coluna sobe até o LAST e passa para a próxima variação da chain, no FIRST dela;
- os extremos são lidos a cada step.

As notas **conferem** essa sequência. Se dois steps da janela não batem, o motor procura o
ponto de partida único que explica o que soou e ressincroniza; se não acha, mostra `?`.
Isso vale também para adotar sem START. A busca de ressincronização só olha os steps
tocados depois da última troca de FIRST/LAST.

**Deduções, nenhuma medida ainda:**
- a chain toca na ordem A → H;
- um LAST trocado tocando vale quando a coluna chega nele, e a coluna já além dele volta
  na hora;
- um FIRST subido acima da coluna não interrompe a volta;
- um track com FIRST/LAST próprio anda sozinho e não recomeça quando a chain troca de
  variação.

**O SD "fora da grade" era o DIRECTION (12/10/2026, depois do F4).**
- **No painel:** o playhead do SD andava "2 1 4 3 6 5…". É o **DIRECTION = R-L** do
  TRACK SETTING (SHIFT + botão do track, [C1]; manual RM p.18). O pattern de fábrica 1-01
  já vem assim.
- **Medido com foto e diff, só leitura:** o SD de R-L para FWD mudou o índice **`[96]`
  do bloco de steps** do SD (absoluto 1345) de **3 para 0**, nas **12 variações** de uma
  vez.
- **Valores, pela ordem do manual:** FWD 0, BWD 1, P-P 2, R-L 3, L-R 4, RND 5, DNK 6,
  DNK2 7. **Só o 0 e o 3 foram medidos;** o resto é dedução.
- **No Controller** (`campos.STEP_DIRECAO`, `tocando.coluna_tocada`, fase 2k):
  - BWD, R-L e L-R viram a coluna que o track toca, para o playhead e para a conferência;
  - P-P, RND, DNK e DNK2 não dão para prever: o track sai da conferência ("talvez") e
    fica sem playhead;
  - a grade mostra a direção ao lado do nome do track.
- **Na escuta só da A (50 steps):** com o DIRECTION, **zero erros em todos os tracks**.
  O SD só parecia "fora da grade".

**Resultado do `ROTEIRO-F4.md` (12/10/2026, o Luan na frente da máquina):**

| passo | o quê | resultado |
|---|---|---|
| F4.1 | playhead por SSE, um step por vez | ✅ liso |
| F4.1b | Scale 32nd; LAST 12; chain A12+B16 | ✅ depois das fases 2g/2h (a 1ª versão errava a chain e ficava em `?`); TOCA alterna A/B |
| F4.2 | segurar o step 5 com o STEP LOOP apagado | ✅ liga o modo sozinho e devolve ao soltar |
| F4.3 | fileiras edita / toca (Shift soma) | ✅ |
| F4.4 | PTN digitado → Program Change | ✅ **só com o Rx Program Change em ON** (estava OFF); PC 1 → 1-02, PC 16 → 2-01 (x = PC, sem Bank Select); tocando, troca no fim do pattern |
| F4.5 | salvar sessão | ✅ os arquivos do ON, das trocas de pattern e do botão |
| F4.6 | PT / EN | ✅ |
| F4.6b | standby chuva / ambiente, com o App da Roland aberto | ✅ |
| F4.6c | PAR (VEL incluída), PERF (5 linhas), ROUT | ✅; a PAR ficou legível na fase 2i (só os steps que tocam) |
| F4.6d | gráfico do SIDE CHAIN e presets | ✅ (os números dos presets ficam como estão) |
| F4.6e | ON com a máquina já tocando | ✅ "fase achada pelas notas" no mesmo segundo |
| F4.7 | c5d (o TEMPO) | ✅ ver abaixo |
| F4.8 | BPM digitado (fase 2j) | ✅ 124.5 e de volta a 128 |

As mudanças de chain e de LAST feitas com a máquina tocando aparecem no log como
"ressincronizei pelas notas", e o modelo se corrige sozinho.

**c5d (12/10/2026, painel, só leitura):**
- **O knob TEMPO** muda dois valores, ambos × 100:
  - o **cabeçalho `[16]`**, o tempo do pattern, com centésimos: 129.01 → `3265`, 128.03 → `3203`;
  - o **bloco 3 `[36]`**, o tempo atual.
- **Trocar de pattern pelo painel** muda o bloco 3 `[2]` (o kit do pattern), `[3]` (o pattern), `[4]`, `[21]`
  (o número) e `[36]` (o tempo do pattern novo), igual ao Program Change.

**BPM digitável (fase 2j, liberado pelo Luan em 12/10/2026):** o campo BPM do topo escreve
os dois, como o painel. A faixa é 40.00..300.00, a da TR-8S, não medida aqui.
**F4.8 ✅ (12/10/2026):** digitar 124.5 levou o painel e o som a 124.5, e a volta a 128
também. As pontas da faixa não foram testadas.

**Fase 2h (12/10/2026, F4.1b): a conferência tolera um track fora da grade.**
- **O que foi medido:** com o `?` aparecendo mesmo depois de STOP/START, uma escuta só de
  leitura da porta `TR-1000` (3 s, a chain A12+B16 tocando) mostrou:
  - toda nota chega no **pulso 6** do step, logo antes do pulso que abre o seguinte (o
    TRG 84 vem um pulso depois). É o que o motor assume;
  - a sequência **A (12) → B (16)** explica todos os tracks, **menos o SD**. Ele soa um
    step antes ou depois do esperado, sem PROB, SUB, CYCLE ou START nos steps.
  - O cabeçalho tem `[37..47]` = 0, `[48]` = 30 e `[49..59]` = 100 logo depois da Scale.
    Parecem a "Scale Trk" e a "Shuffle Trk" do catálogo, mas **não foram decifrados**.
    Dedução a medir: o SD tem um ajuste por track que não lemos.
- **O que mudou** (`tocando.decidir`), em duas etapas:
  1. a comparação **exata**, com todos os tracks; um pattern de 1 ou 2 tracks decide como
     antes;
  2. só se ela não decide: **um** track de fora por vez, valendo apenas se todas as
     respostas concordam no mesmo estado.

  O modelo "bate" se bater exato, ou, com um track de fora, se for o melhor de todos.
- **Na captura:** 18 de 18 janelas com o estado certo, nenhuma errada, e o modelo certo
  aceito em todas.
- **Não testado em hardware:** a ressincronização de verdade (chain editada tocando) e a
  adoção com patterns de 1 ou 2 tracks. Só há uma captura, de um pattern.

**Fase 2f (12/10/2026): a variação que TOCA, pelas notas** (`tocando.py`).

Pela serial não há de onde ler isso (7.3). Mas a máquina manda uma `note_on` por disparo
(canal 10, as notas da chart), e o grid tem os steps de cada variação da chain:
- **A comparação:** em cada step, o que **soou** (os tracks das notas) contra o que cada
  variação **tocaria** naquela coluna. Ficam de fora os tracks mutados e os steps com
  PROB < 100 ou CYCLE.
- **A decisão:** a variação que bate com os últimos steps (janela de 8), e só ela. Para a
  troca A → B aparecer logo, vale o maior final da janela que dá resposta única. Em empate,
  fica na de antes, se ela ainda bate, ou mostra `?`. Não chuta.
- **A máquina já tocando quando o Controller liga (sem START):**
  - **três steps com notas na virada do step** fazem o motor "adotar" a máquina. Notas
    fora da grade de 16as contam contra: um pad tocado com a máquina parada não vira
    playhead. Desistindo da fase, só um START/STOP liga a busca de novo;
  - o deslocamento único que põe os 8 últimos steps ouvidos no lugar dá a fase;
  - enquanto não acha, o playhead não aparece. Um pattern que se repete a cada 4 steps
    não tem fase única, e aí o playhead fica escondido;
  - 32 steps sem nota desistem (era um pad tocado com a máquina parada).
- **Notas e steps:** a nota que chega depois do último pulso de um step é do step seguinte
  (as do step 1 chegam ~3 ms antes do START). Uma nota empurrada para o fim do step
  (START perto de +100) conta no seguinte, e aquele trecho fica `?`.
- **Parada:** as variações da chain não são relidas.
- **As outras variações da chain** são relidas uma por vez, a cada releitura (5 s cada).
- **Mostrado em:**
  - a tela: o mostrador TOCA e a borda branca na fileira "toca";
  - o Launchpad: o botão de variação em branco = toca, azul = editada.
- **Deduções, a medir no F4:**
  - as variações da chain têm o mesmo comprimento (o contador de steps é um só);
  - um track mutado não manda nota.

**Fase 2e (12/10/2026): o gráfico e os presets do SIDE CHAIN** (aba Efeitos).
- **O gráfico** (`web/js/envelope.mjs`) é a nossa leitura do App, com três pontos:
  - o de baixo: HOLD (o `sc.hld_step` ou o `sc.hld_time`, conforme o HLD MODE) × MSTR DEP;
  - o de cima: o RELEASE;
  - o do meio: a CURVE.

  O GATE vira o desenho de cabeça para baixo. Arrastar manda o mesmo `param` dos sliders.
  O desenho é proporcional à faixa crua, porque as unidades não foram medidas.
- **Os 9 presets** (`parametros.PRESETS_SC`, ação `preset_sc`) gravam cada valor pelo
  `definir_param`. Os números são palpite, a acertar de ouvido no F4. O dropdown mostra o
  preset que bate com o kit, ou "—".

**Fase 2d (12/10/2026): as páginas do Launchpad.** O botão do topo direito abre a página, e
o mesmo botão volta aos steps. Tudo chama as mesmas ações da tela (o mesmo portão).
- **PAR (96):**
  - a coluna lateral escolhe o track (segue o banco); a borda direita escolhe PROB, SUB,
    CYCLE, START, VEL ou ALT;
  - os pads são 16 colunas × 8 níveis. O toque põe o valor do nível no step (tabela
    `campos.NIVEIS_PAR`; o START tem o 0 no 4º nível);
  - VEL reescreve só os slots que tocam (o ALT fica). ALT alterna, só nos tracks simples.
- **PERF (97):**

  | linha | o que faz |
  |---|---|
  | 1 | MUTE dos 10, e FILL 1/2 nas colunas 13–14 |
  | 2 | chain A–H: tocar = só ela; segurando outra, soma ou tira |
  | 3 | STEP LOOP enquanto o pad está segurado |
  | 4 | LAST da variação |
  | 5 | Scale |

  Trocar de página solta os steps de loop segurados.
- **ROUT (98):**

  | linhas | o que faz |
  |---|---|
  | 1–3 | THROUGH / MASTER / ANALOG das 13 fontes |
  | 5–6 | SC SOURCE (19) |
  | 8 | POLARITY (colunas 1–2) e HLD MODE (colunas 4–5) |

  O kit é relido a cada 2 s com a página aberta.
- Não testado em hardware até o `ROTEIRO-F4.md`.

**Fase 2c (12/10/2026): standby.**
- `chuva` e `ambiente` soltam **só a serial**: o App da Roland abre, e os Launchpads
  ficam com as ondas do `lp_tr8s.py` (as mesmas constantes `ONDA_*` e
  `STANDBY_ESTILOS`, que já rodaram em hardware na TR-8S). Um toque solta mais uma onda,
  no estilo da vez.
- **OFF** continua soltando tudo, para outro programa poder usar os Launchpads. Isso é
  diferente do plano, onde o OFF fazia ondinha.
- `POST /modo`, com a lista fechada `on / off / chuva / ambiente`, substitui o `/ligar`.
- Não testado em hardware até o `ROTEIRO-F4.md`.

**Fase 2b (12/10/2026, pedidos do Luan durante o F3; testada só na mesa até o
`ROTEIRO-F4.md`):**
- **Playhead:**
  - **`/passo`** (Server-Sent Events): um evento por step, do motor para a tela. O
    `/estado` continua a cada 250 ms para o resto.
  - Os pulsos por step vêm da **Scale** do cabeçalho: 8th(T) = 8, 16th(T) = 4, 16th = 6,
    32nd = 3, contados step a step (a Scale trocada tocando vale do step seguinte).
  - Ele **dá a volta no FIRST/LAST** da variação mostrada, e um track com FIRST/LAST
    próprio anda sozinho.
- **STEP LOOP:** segurar um step liga o `[150]` antes e devolve o valor dele quando o
  último dedo solta (vale com vários segurados).
- **PTN digitável:** **Program Change** no Pattern Ch. 10, pela porta `TR-1000`. É uma
  escrita **fora da serial**, pedida pelo Luan. Que o PC `x` = o pattern `x` (sem Bank
  Select) é palpite da MIDI chart, a medir no F4.
- **BPM:** ainda só leitura (`[36]`). A sessão `sessao_c4.py c5d` aprende o TEMPO pelo
  painel (série) e a troca de pattern; o BPM só fica escrevível depois dela, por decisão
  do Luan.
- **Salvar sessão:** foto **só no app**: os steps das 12 variações, o accent, o
  cabeçalho, o bloco 3 e o kit, todos crus com o índice inicial. É tirada no ON, quando o
  pattern muda (depois de 3 s parado nele) e pelo botão, uma variação por tick, para não
  travar pads e knobs. As automáticas guardam as 200 últimas; as do botão nunca saem.
  Restaurar é decisão futura do Luan.
- **A tela:**
  - PT | EN;
  - as variações em três fileiras: **edita** (o que a grade mostra), **toca** (a chain;
    Shift-clique soma) e **fill**;
  - o mostrador **TOCA** mostra a chain;
  - o FIRST/LAST do track abre clicando no nome dele.

### 7.9 Fase 2l — a aba Ritmos e o Kit por Program Change (13/10/2026; NÃO testada no hardware até o `ROTEIRO-F5.md`)

**Revista na 7.10 (15/10/2026):** os botões Kit, BPM, Auto BPM, Auto kit e Mix dub deram
lugar a um Play e um Restaurar, e o kit passou a ser lido no bloco 3 `[2]`. O resto desta
seção (o diário, o portão, os avisos, a biblioteca) continua valendo.

O pedido do Luan foi uma aba de ritmos prontos inspirada na Grooves do tr8s-grid, com a
família reggae/dub, pelo menos 2 variações por ritmo, preferência pelos kits analógicos e
pesquisa de acurácia. As decisões dele em 13/10/2026: botão **Kit por Program Change**,
**foto + Desfazer**, e o escopo "reggae/dub + port do tr8s + auditoria + o que falta".

**Os arquivos:**
- `biblioteca.py` tem os dados: 83 ritmos em 37 estilos, cada um com A, B (às vezes C) e
  Fill 1, e a **fonte** de cada um.
- `ritmos.py` tem o formato, a validação e a conta que vira escrita (só a diferença), mais
  a lista `KITS`.
- `motor.escrever_ritmo` / `desfazer_ritmo` / `trocar_kit` fazem a parte da máquina.
- `web/js/abas/ritmos.mjs` é a aba.

**O que é medido, deduzido e não testado:**
- **Medido (captura):** os 128 nomes da lista de kits `0c`, na ordem
  (`capturas/2026-10-08-s0-autoteste.serlog`; o `TesteRitmos` redecodifica). Do 64 ao
  127 vêm vazios.
- **Deduzido:**
  - o kit N da lista = o Program Change N no **Kit Ch. 1**: a MIDI chart diz "Only KIT
    switches", o canal é o padrão do manual;
  - quais kits têm circuito **analógico**: o TR-808-1000 e o TR-909-1000 pelo nome, os OG
    pela ideia.

  Nada disso foi medido; é o **F5.1**.
- **Não testado:**
  - o tempo de uma escrita inteira: são 60 a 200 escritas por ritmo, 12 por tick;
  - o som de cada ritmo;
  - os sends do Mix dub fora do SD.

**Como a escrita anda:**
1. A foto da sessão (`-ritmo.json`, só leitura). Se a foto falha, nada é escrito.
2. O Kit PC, se o "Auto kit" está ligado, e uma espera de 0,6 s. Depois o motor relê.
   Se o `x_kit` não virou o do ritmo (Rx PC desligado, outro canal, outro número), a aba
   avisa e o mix **não** é escrito, para não cair no kit errado.
3. A leitura das variações que o ritmo usa, do accent e do cabeçalho.
4. Só a diferença:
   - os slots 0/1 (o slot 1 só em BD..HT);
   - PROB/SUB/CYCLE/START só nos steps que tocam, com o que o ritmo não diz voltando ao
     neutro (100/0/0/0);
   - o step que tocava e sai vira `FF`;
   - no cabeçalho: Scale, chain, FIRST/LAST das variações, FILL 0 e `CAB_TRK_SW = 0`.

   Cada escrita confirmada entra no **diário** na hora: um OFF no meio não perde o que o
   Desfazer precisa.
5. O Mix dub: os sends, com o valor de antes lido na hora. Com o kit incerto (bloco 3
   [2..4] diferentes), o mix não é escrito.

**O diário** só substitui o do ritmo anterior quando algo do novo foi escrito de fato:
um ritmo que falha no começo não apaga o Desfazer do anterior.

**O Desfazer** reescreve o diário de trás para frente:
- um slot que era `00` volta `FF`, porque o portão recusa `00` e as duas pausas soam
  iguais;
- um valor antigo que o portão recusa não volta, e o Desfazer avisa;
- com o pattern trocado, o tempo atual (bloco 3) não volta.

**Os avisos:**
- o DIRECTION ≠ FWD, que era só leitura (o caso do SD em R-L da fase 2k); desde 15/10 o
  Play o põe em FWD (7.10);
- o accent na variação, que não é gravável.

**Os limites da máquina e as saídas usadas:**
- **Accent:** vira velocity (`X` = 127).
- **Shuffle:** não há gravável. O swing de tercina é a **Scale 16th(T) com LAST 12**
  (meio compasso por variação) ou **8th(T) com LAST 12** (um compasso).
- **Chain:** é uma **máscara**, não uma ordem. O A A B C do amen fica A B C.
- **MT:** a TR-1000 não tem. O MT do tr8s virou LT ou HT, anotado no ritmo.

**A convenção do reggae: meio-tempo.** São 60–90 BPM, com o drop/backbeat nos steps 5 e 13,
como na notação da Wikipedia (`bd` no 2 e no 4 a ♩=80), no *Wicked Beats* e no dubroom.
- **Rockers** = bumbo em cada tempo (1 5 9 13).
- **Steppers** = bumbo em cada colcheia (os steps ímpares).
- **Flying cymbal** = o chimbal aberto nos steps pares (o "e" da contagem rápida).

As fontes principais:
- Gil Sharone, *Wicked Beats* (Hudson Music 2017), na amostra: o capítulo Ska inteiro;
- Wikipedia: One drop rhythm, Carlton Barrett, Nyabinghi rhythm, Rocksteady, D-beat,
  Amen break, Sleng Teng;
- dubroom.org (tutoriais 05 e 15), bonedo.de (one drop, Cold Sweat), DancehallMag (2026),
  attackmagazine (dub, UK drill), Native Instruments e orphiq (Jersey club).

O que só tinha "conhecimento geral" está escrito assim no campo `fonte`.

**A auditoria do tr8s** (o que estava errado lá e foi corrigido aqui):
- o CH tocava junto do OH no contratempo (house, deep, techno, disco), contra a regra de
  choke do próprio tr8s;
- o **d-beat** tinha bumbo e caixa juntos no 7 e no 15 (Wikipedia: bumbo 1 7 11, caixa no
  2 e no 4);
- o **Cold Sweat** tinha uma barra só (bonedo: a figura é de dois compassos, a segunda
  caixa do 1º atrasada uma colcheia, o 2º sem backbeat);
- o **amen** tinha uma barra só: agora são as barras 1–2, 3 e 4;
- o "dancehall" do tr8s virou o **Dancehall (anos 90)**, com fonte.

**Pesquisados e não incluídos**, por falta de uma grade com fonte: funk 150 (só a história
do Polyvox e o tempo), brega funk, pisadinha e Baltimore club.

### 7.10 O bloco 3 `[2]` é o kit; a aba Ritmos vira Play + Restaurar (15/10/2026)

**O que o Luan viu na máquina:** só o botão Kit funcionava. O Escrever não mudava o que
tocava, o BPM da aba não mudava, e a segunda escrita parou em "o pattern mudou no meio".

**O que os logs e as fotos de sessão mostram** (`tr1000-grid-agente.log`,
`tr1000-sessoes/2026-10-15-*`):

| quando | o quê | bloco 3 `[2..4]` | `[36]` |
|---|---|---|---|
| 11:37 | ON no 1-01 | `[0, 0, 0]` | 12800 |
| 11:40:54 | PC de kit 40 (canal 1) | **`[40, 0, 0]`** | **12800**, o do 1-01 (o x 40 tem 12600) |
| 11:50:38 | PC de pattern 0 (canal 10) | `[0, 0, 0]` | — |
| 11:51:59 | PC de kit 44 no meio de um ritmo | `[44, 0, 0]` | — |

Nas trocas pelo painel, o `[36]` sempre passou a ser o tempo do pattern novo; depois do PC
de kit, não. E o Luan viu o visor **continuar em 1-01**, com só o som do kit mudando.

**A conclusão:** o `[2]` é o **kit atual**; o pattern é o `[3]`. Nas trocas pelo painel os
dois vêm iguais, porque cada pattern de fábrica carrega o kit de mesmo número. Por isso a
medida de 08/10 tomou o `[2]` pelo pattern. O `[4]` não segue regra clara (1-03 → 3,
1-07 → 6) e fica fora do código.

**O que isso explicava:** depois do PC de kit, o motor achou que estava no "3-09". As 158
escritas e o BPM foram para a memória do x 40, que não tocava: a foto das 11:41:51 mostra
os steps do Steppers e o tempo 75 lá. Na segunda tentativa, o Auto kit mudou o `[2]` no meio
e o gerador parou. Essas escritas ficaram só na memória; religar descarta.

**O que mudou no código:**
- `tr1000_serial.OFF_PATTERN_GLOBAL = 3` e `OFF_KIT_ATUAL = 2`. O `x_kit` do motor sai só do
  `[2]`; o "kit incerto" dos três diferentes acabou.
- **A aba Ritmos** (decisões do Luan, 15/10/2026):
  - um menu com os 64 kits, que começa no kit sugerido pelo ritmo;
  - **▶ Play** (`motor.tocar_ritmo`): no pattern da tela, o kit (PC no Kit Ch. 1, só se
    for outro, conferido pelo `[2]`), as variações e a chain, **sempre** o tempo
    (`cab[16]` e `b3[36]`) e o mix dub do ritmo que o tem, com o kit confirmado. **Sem Start:**
    a máquina segue como está;
  - **Restaurar** (o Desfazer de antes, com o mesmo diário).
- **Os kits sugeridos** da `biblioteca.py` saíram da lista de 64 pelo **nome** e pelo estilo
  (Dub Techno Kit no dub, Backline Kit no reggae, Glitchy DnB Kit, Trance Kit, 727 Kit 2 nos
  brasileiros…), sem ouvir. Quem cita uma máquina na fonte (808, 909, 707, Jungle) ficou
  com ela.

**O DIRECTION em FWD (fase 2n, pedido do Luan depois do primeiro Play):** no 1-01 o SD
vem em R-L de fábrica, e o ritmo tocava embaralhado ("2 1 4 3…"). O portão passou a
aceitar o `[96]` do bloco de steps, só com **0 (FWD) e 3 (R-L)**, os dois medidos na 7.8. O
Play lê o `[96]` dos 10 tracks nas **12 variações** (o painel muda as 12 juntas) e escreve
0 onde não é FWD. O Restaurar volta o 3; outro valor antigo (BWD, RND…) o portão recusa, e
a aba avisa. **Não testado:** a escrita do `[96]` por nós (só o painel foi visto escrevendo).

**As correções da revisão do PR #21 (na mesma fase):**
- o Restaurar não manda o PC do kit antigo se o pattern da tela mudou, como já fazia com o
  tempo;
- a foto do `sessao_c4.py` lê os blocos de kit no x do kit (`[2]`);
- o `x_kit` só vale para kit com nome (`ritmos.KITS`); outro valor para os knobs de kit;
- um teste roda o Play pelo `reler` de verdade, com o PC de kit mudando o `[2]`. Com o
  pattern de volta no `[2]`, ele falha.

**Medido / deduzido / não testado:**
- **Medido (15/10):** o PC de kit muda só o `[2]`, e o pattern tocando fica.
- **Deduzido, até o ROTEIRO-F5:** o `[3]` é o pattern quando difere do `[2]`; os blocos de
  kit seguem o x do `[2]`.
- **Não testado:** o Play inteiro na máquina, o Restaurar do kit e o som de cada kit
  sugerido.

### 7.11 O show de 06/12/2026 — `set/show.yaml` e o `show.py` (05/12/2026; NÃO testado no hardware)

O pedido do Luan foi um set de até 3 h com a TR-1000, o Sub 37 e o GM-800 (guitar synth),
meio techno, meio synthwave, sem computador no palco. O Sub 37 e o GM-800 entram nas duas
entradas mono do EXTERNAL IN (Ext In Mode = Mono, RM p.49). O sábado foi offline, sem
hardware, e o domingo é o único dia com o equipamento. A
auditoria do pedido está em `set/AUDITORIA.md`; o passo a passo, em `DOMINGO.md`.

**A decisão:** não há `.syx`. A TR-1000 não edita pattern por SysEx (2.1c), e a chart está
certa. A bateria do show entra pela **aba Ritmos** como o estilo **SHOW**, e o **▶ Play**
a escreve pelo mesmo caminho dos 83 ritmos: portão, foto, diário e Restaurar. Não foi
criado um segundo programa escrevendo na serial.

**Os arquivos:**
- `set/show.yaml` é a fonte única:
  - 12 patterns (T1–T6 de techno, S1–S5 de synthwave, a irmã S1b por herança) + um
    TESTE de 4 steps;
  - 3 kits de fábrica (057, 001, 012). São 4 trocas de kit, e o `show.py` recusa uma troca
    fora de uma ponte de pad (o stop entre BPMs);
  - 13 songs (com `mundo`, `transicao` e a cena do GM-800), 24 presets do Sub 37 e 10 cenas
    do GM-800.
- `show.py` gera tudo:
  - `set/gerado/ritmos_show.json`, que o `ritmos.py` carrega antes da biblioteca e o
    agente leva na cópia (`instalar_agente.DADOS`);
  - as grades, a folha, os presets e a ficha do GM-800 em `set/saida/`;
  - o log das escritas, com cada pacote passado no portão offline (2420, nenhuma
    recusada);
  - o step entry do Sub 37 e o backup dele por SysEx.

**O que mudou no `ritmos.py`:** o campo `last_trk` ({track: n}). Para cada track nele, o
Play escreve FIRST 0, LAST n−1 e a chave `[106 + track]` = 1. Os outros tracks continuam
perdendo o FIRST/LAST próprio, como antes. Os steps depois do LAST do track têm de ser
pausa. **A regra do portão não mudou:** esses índices já eram aceitos desde a C5
(REFERENCIA 7.6, CLAUDE.md).

**O que fica fora da serial:**
- **O SHUFFLE** do synthwave não é gravável (`biblioteca.py`): o `shuffle:` do pattern é
  um passo de painel (PTN SETTING > Shuffle, RM p.26), e as grades e a folha o lembram.
- **O GM-800:** o projeto não tem SysEx nem editor dele. As cenas saem numa ficha para
  montar à mão (`python3 show.py gm800`), e os números dos tones da Sound List não foram
  conferidos.
- **O BIT RDCT** existe só num GEN de **sample** (RM p.65). O lo-fi do chillwave depende
  do INST.

**Medido / deduzido / não testado:**
- **Medido de mesa:** todo pacote do show passa no portão, e o desfazer também
  (`TesteShow`).
- **Não testado:**
  - o projeto 16;
  - o WRITE guardando uma escrita nossa;
  - o LAST por track e o CYCLE escritos por nós;
  - o som de tudo;
  - o Sub 37 inteiro;
  - o EXT IN em Mono;
  - se a troca de kit corta o GM-800 junto;
  - o GM-800 ignorando o Program Change da TR.

  A lista completa está no fim do `DOMINGO.md`.

### 7.5 Fase 1b — as controladoras de knobs (09–10/10/2026; F2 PASSOU no hardware em 10/10)

**Resultado do ROTEIRO-F2 (10/10/2026, o Luan na frente da máquina):**

| passo | o que | resultado |
|---|---|---|
| F2.1 | BD GAIN | ✅ suave, sem pulo; **silêncio** no fim anti-horário (−INF), forte no horário |
| F2.2 | SD PAN, RVB SND, DLY SND | ✅ de ouvido |
| F2.3 | BD LFO DTH | ✅ **no App**: o AMOUNT 1 foi ao máximo. Não se ouve porque o TARGET 1 do LFO do BD está em NONE neste kit |
| F2.4 | REVERB | ✅ TYPE e TIME de ouvido; PREDELAY, LOWCUT, HIGHCUT e DENSITY **no App** (máx, máx, mín, meio, como os knobs ficaram) |
| F2.5 | DELAY | ✅ LEVEL, TYPE e DELAY 2–3, **inclusive depois de trocar o TYPE**: os knobs seguem o type da máquina |
| F2.6 | LFO do kit | ✅ RATE e WAVEFORM de ouvido, com o TARGET 1 = MFX: MANUAL posto no App e o **SYNC em STEP** (o RATE foi para o 530) |
| F2.7 | MASTER FX | ✅ TYPE troca o efeito; ISOLATOR LOW, MID e HIGH; CRUSHER BALANCE, SAMPLE e FILTER, com MFX 4–7 parados; FLANGER DEPTH e STEP, com o SYNC em OFF (o 2557) |
| F2.8 | conferir no App | ✅ ver F2.3 e F2.4 |
| F2.9 | pickup depois de trocar de pattern | ✅ a caixa não pulou; o knob só pegou no centro, o PAN do 1-02 |

**O que confundiu no caminho:**
- **O MASTER FX não soava** porque o knob de TYPE tinha parado no **BYPASS**, o fim
  anti-horário. O terminal agora diz o nome do TYPE, do WAVEFORM e do REVERB TYPE onde o
  knob parou.
- **O FILTER do CRUSHER parecia não responder:** o pickup esperava o knob passar pelo valor
  da máquina, e só uma volta inteira passou. Ficou registrado como ideia, na seção 8.

Duas controladoras na USB, cada uma uma porta MIDI:
- **MC-24** (canal 2): REVERB, LFO, DELAY, MASTER FX;
- **CM-MC50** (canal 3): 10 tracks × GAIN, PAN, RVB SND, DLY SND, LFO DTH.

O `controladoras.py mapear` mediu o CC de cada uma das 74 posições (`mapas/controladoras.json`).
Todas são **potenciômetros absolutos**, e 49 param em 125, não em 127. A conversão usa a
faixa medida de cada knob.

**Como cada parâmetro foi decifrado (B2):**
- uma captura do espião por tela do App, com o Luan girando um knob de cada vez, ponta a
  ponta;
- `tr1000_serial.py escritas` lista os endereços na ordem em que foram tocados, com
  mín/máx;
- a escala vem do visor do App, lida pelo Luan.

Tudo vai para a `parametros.py`, com a captura de origem.

| o quê | bloco | índice | faixa | captura |
|---|---|---|---|---|
| GAIN (TRK GAIN, −INF..+6 dB) | 116 (**pattern**) | 1014 + track | 0..661 | mixer-bd/rc |
| PAN / RVB SND / DLY SND | 13, y = track | 556 / 557 / 558 | 0..1000 | mixer-bd/rc |
| LFO DTH = AMOUNT 1 do LFO do instrumento | 22 + 10·track | 606 | 500..1500 (centro 1000) | inst-lfo |
| REVERB TYPE, TIME, PREDELAY, LOWCUT, HIGHCUT, DENSITY | 5 | 2368, 2371, 2402..2405 | ver tabela | kit-reverb |
| DELAY TYPE / LEVEL (DELAY 1) / RVB SEND | 6 | 2407 / 2409 / 2410 | 0..3 / 0..1000 | kit-delay |
| DELAY 2–6 | 6 | **próprios de cada type** (DELAY 2429.., PAN 2437.., ECHO 2446.., PITCH 2458..) | por type | delay-tipos |
| LFO WAVEFORM | 10 | 519 | 0..4 | kit-lfo |
| LFO RATE | 10 | **529 / 530 / 531** com o SYNC (532) em TIME / STEP / NOTE | 0..180 / 0..255 / 0..24 | kit-lfo, lfo-sync |
| MASTER FX TYPE | 7 | 2512 | 0..18 (BYPASS, CRUSHER … DJFX DELAY) | mfx-1/2/3 |
| MFX 1–7 | 7 | **próprios de cada efeito** (2536..2625) | por efeito | mfx-1/2/3 |

**O que as capturas ensinaram:**
- **Os parâmetros que dependem do type não são slots compartilhados.** Cada type de delay
  e cada efeito do MASTER FX tem os seus índices. O knob lê o TYPE da máquina e escolhe a
  entrada. Num type sem aquele parâmetro (o CRUSHER só tem 3), o knob fica parado.
- **O SYNC pode mudar o índice de um knob que não muda de nome.** O STEP do FLANGER é 2564
  com SYNC ON e 2557 com OFF; o do PHASER é 2572 / 2566. A tabela tem uma segunda
  condição para isso. O SYNC do DJFX DELAY (2626) **não** muda o índice do TIME.
- **"DELAY 2–6" e "MFX 1–7"** são os parâmetros na ordem da tela do App: de cima, da
  esquerda para a direita, depois a fileira de baixo. Entram os menus; ficam fora os
  botões de SYNC e o FX ROUTE (decisão do Luan).
  - O TRANSIENT2 tem 8: o MFX 7 é o **Q** (2601), e o BYPASS dele (2605) ficou de fora
    (decisão do Luan, 10/10).
- **Faixas que o giro não levou ao topo:** SBF WIDTH (247) e FET IN/OUT LEVEL (241). O
  portão aceita só o medido.

**O motor (B5):**
- **Pickup** ("pegar no caminho"): no primeiro movimento, o knob lê o valor da máquina e
  só escreve depois de passar por ele, ou de chegar a um passo dele. Troca de pattern ou de
  kit solta todos os knobs.
- **Escritas juntadas:** só o último valor de cada knob, no máximo a cada 30 ms.
- **Os TYPEs e SYNCs** são relidos a cada releitura de 0,5 s, porque o painel pode tê-los
  trocado. Um knob cujo endereço mudou volta ao pickup.
- **O x do kit** sai do bloco 3 `[2]` (desde 15/10/2026, 7.10). Antes o motor exigia
  `[2]`, `[3]` e `[4]` iguais e parava os knobs de kit quando não vinham (1-03, 1-04, 1-09…).
- **Leitura:** as capturas B2 entraram nas `CAPTURAS_DE_REFERENCIA`, porque nelas o App
  lê de volta, um a um, cada parâmetro que escreve. Nos blocos de kit e de pattern, as
  faixas lidas com x = 0 valem para todo x de 0..127.

### 7.12 O firmware 1.50, o WRITE pela serial, o PTN SETTING e a KNOB ASSIGN (07–08/12/2026)

A TR-1000 foi atualizada para o **firmware 1.50** pelo Roland Cloud Manager (o App foi a 1.50 junto).
O que mudou e o que foi medido, na ordem:

| o quê | como se descobriu | resultado |
|---|---|---|
| **Blocos de pattern +25** | o Play falhou (a 1ª escrita sem `03`; DIRECTION lido = 100); as fotos da sessão do 1-01 de outubro (1.22) contra a de hoje: cabeçalho (223 valores) e steps (12 variações × 10 tracks) **iguais 25 índices adiante**; o App 1.50 lê 116 em 1013, 117+3v em 1261, 118+3v em 1274, 119+3v em 1405 | `conexao_serial.deslocamento`: a conexão soma, o portão confere o endereço da 1.22. **Provado**: o TESTE no 1-16 escrito, ouvido e sobrevivendo a religar |
| **O nome do pattern** | `[0..15]` do cabeçalho, lido desde a 1ª foto | escrito pela serial, conferido no visor |
| **O WRITE** | captura do App 1.50 (`2026-12-07-write`): "Write Kit" = pacote curto `0x27`, "OVERWRITE (PTN/KIT)" = `0x22` (`14 08 41 F2 22 00 00 00 00 10 56 05`); a TR responde `14 08 F0 00 22 … 02` em ~1 s | `ConexaoSerial.overwrite`. **Provado**: o nome "WRITE OK" sobreviveu a religar |
| **Edição sem WRITE** | 6 patterns escritos em sequência, sem WRITE entre eles | todos ficaram: a TR guarda a edição de vários patterns até desligar |
| **PTN SETTING** | diff de duas aberturas do App, com valores marcados no painel (`2026-12-07-boot-antes/depois`) | `[17]` kit do pattern (0-based; **provado**: o 1-01 passou a chamar o kit 57), `[19]` Flam Space, `[22]` Accent Depth, `[23]` KIT Ref SW, `[24]` Master Prob, `[48]` Shuffle (+37 → 37) |
| **Blocos de kit na 1.50** | as janelas que o App 1.50 lê, e o diff | 5 reverb +25 (REVERB TIME), 6 delay +25 (FEEDBACK), 13 mixer +24 (RVB/DLY SEND). Os outros andaram 24..69 e alguns cresceram: **fechados** na 1.50 |
| **KNOB ASSIGN** | três diffs (`boot-depois`, `-depois2`, `-depois3`) | bloco **24 + 10 × track**, x = kit, **y = knob** (0 TUNE, 1 DECAY, 2 MIX, 3 CTRL1 — o CTRL único do RS..RC —, 4 CTRL2, 5 CTRL3), índice 624 (+25), 6 atribuições: `[0..5]` liga, `[18..23]` mín, `[24..29]` máx (× 10 %), `[30..35]` parâmetro. Códigos: **2467 RVB SEND, 2468 DLY SEND** (iguais em todo track), **1556 FLT A CUTOFF** (0 = 8,2 Hz … 1000 = 44701 Hz), **1** = o decay do knob DECAY. O "GEN A DECAY" muda com o instrumento (38 no BD, 74 no HT): fora |

**O que o Controller faz agora** (decisões do Luan: "vc faz tudo"): o Play escreve também o kit do
pattern, o KIT Ref SW = ON e o shuffle; a ação `knobs` põe CTRL1 = RVB SEND, CTRL2 = DLY SEND,
CTRL3 = CUTOFF (200..1000) + decay (500..1500) nos tracks de 3 CTRL e RVB + DLY no CTRL único; a
ação `write` grava. O `lote.py` faz tudo em lote: o show (1-01..1-06, 1-16) e os 83 ritmos da aba
Ritmos de 2-01 a 7-03.

**Não verificado de ouvido:** os knobs atribuídos girando (a escrita foi confirmada pela máquina),
o shuffle soando, o mix na 1.50, o negativo do shuffle (fora).

## 8. Ideias registradas, não implementadas

- **Side chain e routing matrix no Launchpad** (pedido do Luan, 10/10/2026, a planejar):
  - testar o **SIDE CHAIN** (o botão "Side Chain" no rodapé do App, e os SC DEPTH do
    reverb, do delay e do external input);
  - testar a **Routing Matrix** do KIT: cada track e o RVB, DLY e EXT vão para THROUGH,
    MASTER FX ou ANALOG FX;
  - talvez virar funções no Launchpad, por exemplo uma página com a matriz de
    roteamento e o liga/desliga do MASTER FX (2513) e do ANALOG FX.

  Cada endereço precisa de uma captura antes, e escrever neles é ampliar a regra:
  decisão do Luan.
- **Mostrar o knob "esperando" o pickup:** no F2, o FILTER do CRUSHER só respondeu
  depois de uma volta inteira, porque o knob ainda não tinha passado pelo valor da
  máquina. Um aviso no terminal ou um LED evitaria a dúvida.
- **Leitura por CC como plano B:** se `Tx Edit Data` funcionar de verdade (a TR-8S não
  transmitia), os knobs do painel chegam de graça para a página de mixer
- **Polimetria visível:** com FIRST/LAST STEP por track, pintar fora da janela de cada
  track em cinza, e o playhead de cada linha andando no seu próprio passo

---

## 9. Referências

- `../tr8s-grid/REFERENCIA.md` — a TR-8S decifrada; seções 2.9 (mapa oficial via ARIA),
  3.1 (envenenamento da CTRL), 3.2 (Método), 5 (Launchpad), 7 (portas)
- `../TR-8S-SysEx/` (compuphonic) — o mapa oficial da TR-8S em `js/Tr8s/Tr8sData.js`; vale
  procurar se a Roland publicou algo equivalente para a TR-1000 (ARIA, Roland Cloud)
- Manuais em `manuals/` (fora do git) — ver README
- Launchpad Mini MK3 Programmer's Reference (Novation)
