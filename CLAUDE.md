# TR-1000 Grid — contexto para o agente

## Leia a `REFERENCIA.md` antes de agir

Ela é a fonte da verdade do projeto e **separa o que está provado do que é dedução**. O
protocolo SysEx da TR-1000 não é documentado pela Roland; tudo o que soubermos vai ser
levantado empiricamente e registrado lá, com a seção 3 dizendo o que foi testado com
hardware e o que não foi.

Este projeto é um **fork adaptado do `../tr8s-grid`**. Lá está a história inteira da
engenharia reversa da TR-8S — a `REFERENCIA.md` de lá é leitura obrigatória quando a dúvida
for "como a gente descobriu X na TR-8S". Mas **nada medido na TR-8S vale como fato aqui**:
entra como hipótese a remedir.

A seção **"Método"** (3.2) vale ler mesmo para tarefas que não são de engenharia reversa.

## Quem opera o hardware

**O Luan.** Eu não aperto pad, não vejo LED e não escuto a caixa. Isso muda como o
trabalho é entregue:

- Passos **exatos** para ele executar, um por vez, com o que esperar de cada um
  (`ROTEIRO-C0-C3.md` é o modelo)
- Dizer sempre, e sem ser perguntado, **o que não foi testado em hardware**
- Quando algo depende de julgamento visual ou auditivo, pedir a observação em vez de
  afirmar que está certo
- "Compila" e "roda sem exceção" **não** são "funciona"

## O que escreve na máquina, e por onde

A fase 0 está suficiente (REFERENCIA 3.1, decisão do Luan em 08/10/2026), e a fase 1 — o
grid — escreve na máquina. **Toda saída da serial passa por um único portão:
`conexao_serial.conferir_pacote`.**

- **Escrita (`01`)**, pela regra `escrita_permitida`, só de duas coisas:
  - **STEPS:** os slots 0 e 1 (layer A e B) dos 16 steps dos 10 tracks, nas 12
    variações, de qualquer pattern (x 0..127), com valor só nota (`A··3C`, velocity
    1..127) ou pausa (`FF`). Nada de probability nem do resto do step.
  - **PARÂMETROS da tabela da `parametros.py`** (fase 1b, as controladoras de knobs):
    - só endereço que o App foi **visto escrevendo** numa captura (B2). **Exceção, por
      dedução:** nos parâmetros por track, o App foi visto no **BD e no RC**, e os 8 do
      meio seguem o mesmo passo (y, índice ou bloco). SD PAN/RVB/DLY foram **ouvidos**
      no F2.2; os outros tracks do meio não foram testados;
    - com valor **dentro da faixa medida**;
    - os SYNCs e o OFF/FX ROUTE do MASTER FX ficam fora: são lidos, não escritos;
    - os **EXTRAS** da tela, o side chain e a Routing Matrix: vistos no App, menos o
      **MSTR DEP** (551) e o **HLD TIME** (547), que o App não escreveu ao girar e vieram
      do **painel** (c5c). O HLD TIME tem só 20..500 (o valor do kit e o fim à direita).
  - **CAMPOS da `campos.py`**, aprendidos pelo **painel** (C5, REFERENCIA 7.6), liberados
    pelo Luan em 10/10/2026: PROB/SUB/CYCLE/START/ALT do step; o cabeçalho do pattern
    (variações/chain, Scale, FIRST/LAST, FILL); e o MUTE e o STEP LOOP do bloco 3. O
    **accent fica de fora**: é feito no painel. O ROTEIRO-F3 (12/10/2026) provou de
    ouvido quase todos (REFERENCIA 7.8); o CYCLE, o FILL 3/4 e o FIRST/LAST por track
    ainda não foram conferidos, e o LED do STEP LOOP do painel não acompanha o `[150]`.
  - **O NOME do pattern** (`campos.CAB_NOME`, o `[0..15]` do cabeçalho, 16 chars, um por
    u32), só ASCII imprimível (0x20..0x7E), liberado pelo Luan em 07/12/2026 para nomear
    os patterns do show (`motor.definir_nome`, ação `nome`).
  - **O firmware 1.50** (07/12/2026): os blocos de pattern (116..152) andaram 25 índices.
    A conexão soma o deslocamento quando o aperto de mão diz `1.50`, e o portão confere o
    endereço da 1.22 (`conexao_serial.deslocamento`). Os blocos de kit não foram remedidos:
    na 1.50 não se escreve neles (o mix do Play vira aviso).
  - **O PTN SETTING, o mix e a KNOB ASSIGN na 1.50** (07–08/12/2026, "vc faz tudo"),
    medidos por diff de aberturas do App com valores marcados no painel
    (`capturas/2026-12-0[78]-boot-*.serlog`): o kit do pattern `[17]`, o KIT Ref SW `[23]`
    e o Shuffle `[48]` (só 0..100); os blocos de kit 5, 6, 13 e a KNOB ASSIGN (24 + 10 ×
    track, y = knob, só os CTRL 3..5, parâmetros RVB SEND 2467, DLY SEND 2468, CUTOFF
    1556 e o decay 1). Na 1.50 o resto do kit segue fechado. O `lote.py` grava em lote
    (Play + nome + KNOB ASSIGN + WRITE) pelo Controller.
  - **O DIRECTION** do track (`campos.STEP_DIRECAO`, o `[96]` do bloco de steps), só
    **FWD (0) e R-L (3)**, os dois medidos, liberado pelo Luan em 15/10/2026 para o Play
    da aba Ritmos deixar os tracks retos. O Play escreve as 12 variações, como o painel.

  Ampliar a regra é **decisão do Luan**, não detalhe de código. As 3 escritas
  históricas da C3 continuam na lista `ESCRITAS_PERMITIDAS`.
- **Leitura (`82`)** só dentro das faixas que o **próprio App** leu nas capturas de
  referência (`CAPTURAS_DE_REFERENCIA`, que inclui as capturas B2 das controladoras).
  Os blocos de pattern e de kit valem para qualquer x 0..127 (decisão do Luan, depois de
  três patterns de dois bancos provarem x = índice global).
  - **O TEMPO** (`campos.CAB_TEMPO` [16] e `B3_TEMPO` [36], × 100, 40.00..300.00),
    aprendido na c5d e liberado pelo Luan em 12/10/2026: o BPM digitado na tela.
- **Fora da serial, duas escritas** (as duas por `motor._program_change`, porta `TR-1000`).
  Elas só funcionam com o **Rx Program Change em ON** na máquina (F4.4):
  - o **Program Change do PTN** digitado na tela (`motor.trocar_pattern`, Pattern
    Ch. 10), pedido do Luan em 12/10/2026. Só sai com o Luan digitando, nunca sozinho;
  - o **Program Change do KIT** (`motor.trocar_kit`, Kit Ch. 1, só índice de kit com
    nome em `ritmos.KITS`), aprovado pelo Luan em 13/10/2026 para a aba Ritmos. Sai só no
    **▶ Play** da aba, com o kit do menu, e no Restaurar. Medido em 15/10/2026: muda só o
    bloco 3 `[2]` (o kit), e o pattern tocando fica (REFERENCIA 7.10). O número do kit
    segue **não medido** até o ROTEIRO-F5.
- **A aba Ritmos** (`ritmos.py` + `biblioteca.py`) escreve só o que a regra acima já
  permite: steps, campos do step, cabeçalho, tempo e os sends (`*.rvb`, `*.dly`). Desde
  15/10/2026 é um **▶ Play** só (`motor.tocar_ritmo`): no pattern da tela, o kit, as
  variações e a chain, sempre o tempo e o mix do ritmo; **sem Start**. A escrita anda aos
  pedaços, depois da foto da sessão, e guarda um diário para o **Restaurar**, a primeira
  restauração do projeto (decisão do Luan, 13/10/2026). Um valor antigo que o portão
  recusa não volta: o Restaurar avisa.
- **O show de 06/12/2026** (`set/show.yaml` → `show.py`, REFERENCIA 7.11) entra na aba
  Ritmos como o estilo SHOW (`set/gerado/ritmos_show.json`) e é escrito **pelo mesmo
  Play**: nenhuma escrita nova na serial. O `last_trk` (LAST por track) usa os índices do
  cabeçalho que a regra já aceita. O `show.py` não abre a serial; ele só manda bytes ao
  **Sub 37** (`sub37`: notas em step record; `sub37-restaurar --sim`: o backup dele), e só
  com o Luan rodando. **O GM-800 não recebe nada do `show.py`:** as cenas são uma ficha
  para montar à mão. O `shuffle:` dos patterns é de painel, porque não é gravável. Mudou o
  `show.yaml`? Rode `python3 show.py tudo`: o `TesteShow` confere que os gerados estão em
  dia.
- **A aba Guia** (`abas/guia.mjs` + `guia_textos.mjs`) é só simulação dos Launchpads: não
  escreve nem lê a máquina, não importa o `rede.mjs` (`TesteGuia`). Os textos dela ficam em
  `{pt, en}` no `guia_textos.mjs`, fora do dicionário do `i18n.mjs`.
- **O bloco 3:** o `[3]` é o pattern e o `[2]` o kit (`OFF_PATTERN_GLOBAL`,
  `OFF_KIT_ATUAL`). Até 15/10/2026 o código lia o pattern no `[2]`; os dois só diferem
  depois de um PC de kit (REFERENCIA 7.10).
- Fora isso, só o aperto de mão.
- **Quem escreve é o Luan:** o grid só escreve quando ele aperta um pad ou gira um knob; o
  `sessao_c3.py` só com `sim`/`--sim` digitado por ele. **O agente nunca roda uma
  escrita na máquina por conta própria.**
- **O WRITE pela serial** (desde 07/12/2026, liberado pelo Luan): o OVERWRITE do pattern
  e do kit atuais (`ts.OVERWRITE_PTN_KIT`, o pacote curto `0x22` copiado byte a byte da
  captura `2026-12-07-write` do App 1.50; ação `write`, `motor.gravar_na_memoria`). Só
  com o Luan pedindo. O Write Kit sozinho (`0x27`) não está liberado. Religar descarta o
  que não passou por um WRITE (do painel ou este).

## As armadilhas da TR-8S, a remedir aqui

1. **RQ1 em endereço inválido derrubava a porta CTRL** da TR-8S depois de ~60–75 sondas;
   só voltava religando. Não descobrir se a TR-1000 faz o mesmo do jeito caro — por isso
   a lista branca.
2. **A TR-1000 manda MIDI clock mesmo PARADA**, como a TR-8S. Medido em 08/10/2026:
   66/s a 165 BPM, parada e tocando. Só `start`/`stop` (que chegam) dizem se está tocando
   (REFERENCIA 7.3). O step atual **não** existe pela serial; vem de contar clock desde o
   `start`.
3. **O mido não enxerga os quatro Launchpad.** Ele deduplica portas por nome. Toda
   enumeração e abertura usa **rtmidi cru por índice** (`portas.py`); não "simplificar"
   isso de volta. Medido aqui também em 07/10/2026.
4. **`TR-1000` e `TR-1000 CTRL` casam pelo mesmo trecho de nome.** Use `porta_exata`.
5. **O TR-1000 App não fala MIDI com a máquina** — fala por uma serial USB
   (`/dev/tty.usbmodem*`), e o MIDI Monitor não vê nada (REFERENCIA 2.1b, medido em
   08/10/2026). O "Use CTRL Port" do `settings.xml` não muda isso. Captura do App é com o
   **espião**: `espiao.py rodar <nome>` → `.serlog` → `tr1000_serial.py` /
   `tr1000_sysex.py`.
6. **Feche o MIDI Monitor depois de salvar uma captura.** Documento aberto continua se
   salvando sozinho. Em 08/10/2026 ele gravou três vezes por cima da prova
   `2026-10-08-boot-app-serial-vazio.mmon`, e o `git add -A` levou as versões erradas para
   os commits. A original foi restaurada do histórico, e o `TesteRevisaoPR2` agora trava o
   conteúdo dela.
7. **O espião roda numa CÓPIA do App** em `~/Library/Caches/tr1000-grid/`, re-assinada sem
   hardened runtime. O App em `/Applications` nunca é escrito (`TesteEspiaoPreparo`), e o
   original fica **fechado** enquanto a cópia roda: dois Apps na mesma serial cruzariam as
   respostas.

## Ambiente

- Python 3.9 do Command Line Tools, com `mido` + `python-rtmidi` em `~/Library/Python/3.9`
- `export PYTHONPATH=~/Library/Python/3.9/lib/python/site-packages` antes de rodar
- **Não usar `--break-system-packages`**: o pip é 21.2.4 e não suporta
- PDFs: `pdftotext` não existe aqui. Usar `fitz` (PyMuPDF), que já está instalado — e
  **não** rodar com `python3 -I`, que ignora o `PYTHONPATH` e o `fitz` some
- O TR-1000 App está em `/Applications/Roland/TR-1000 App.app` (versão 1.10 em 07/10/2026)

## Fluxo de trabalho

**Toda edição sai de uma branch e entra na `main` por PR.** Nunca commitar direto na
`main`.

```bash
python3 instalar_hooks.py   # uma vez por clone; liga os hooks de .githooks/
```

- `pre-commit` recusa commit na `main`
- `pre-push` roda `python3 testes.py`; falhou, não empurra
- `post-merge` atualiza o Controller instalado (`instalar_agente.py --se-mudou`) quando um
  merge ou pull na `main` mexe no que a cópia leva. Se mexeu num `.py`, o agente reinicia e
  derruba um ON em andamento: avise o Luan antes de dar pull no meio de uma sessão de
  hardware
- Para escapar de um deles, quando você sabe o que está fazendo: `--no-verify`

O CI (`.github/workflows/testes.yml`) roda os mesmos testes. **Verde não significa
"funciona"**: significa "não quebrou o que já estava provado".

## Capturas

- `capturas/*.mmon` (MIDI Monitor) e `capturas/*.txt` (sniff/escutar) são versionados: é o
  tráfego da máquina do Luan, a matéria-prima de toda conclusão
- `capturas/catalogo-app-*.json` **não** é versionado: é derivado do binário da Roland.
  Regenera com `python3 catalogo_app.py`
- Os manuais (`manuals/*.pdf`) também ficam fora: baixam-se da Roland

## Formatação

**Os `.py` não são formatados automaticamente, e isso é deliberado.** O estilo é
alinhamento manual: comentários alinhados à direita, tabelas de constantes em coluna, e a
coluna de fonte (`(manual ...)`, `(catalogo)`, `(medido)`, `(deduzido)`) que carrega a
distinção que este projeto trata como fundamental. Não rodar `black`.

## Idioma

Código, comentários e documentação em **português**, sem acento nos identificadores e nos
comentários do código. A documentação em `.md` usa acento normalmente.
