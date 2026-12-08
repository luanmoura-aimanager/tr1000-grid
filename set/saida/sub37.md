# Show TR-1000 + Sub 37 + GM-800 — os presets do Sub 37

Gerado de `set/show.yaml`. Banco 16 = prioridade 1 (song n → preset 16-n); banco 15 = os alternativos (prioridade 2). Notas com C4 = 60 = Dó central. Patch = ponto de partida, ajustar de ouvido. Entrada: `python3 show.py sub37 --preset 16-01` (DOMINGO.md, bloco das 13h30).

## 16-01 · CHILL REDONDO 1 (song 1, prioridade 1)

rate 1/4 · 16 passos · 0 rest(s) · 10 tie(s)

```
  1: D2  ~   ~   A2  Bb2 ~   ~   ~   F2  ~   ~   C3  A2  ~   ~   ~  
```

- **osc1**: TRIANGLE (WAVE 9h), 16'
- **osc2**: SQUARE, 16', baixo no mixer
- **mixer**: OSC1 14h, OSC2 9h, SUB OSC 12h, NOISE 0
- **filtro**: -24 dB, CUTOFF 9h30, RES 8h, EG AMT 11h, KB AMT 12h
- **env_filtro**: A 11h, D 13h, S 12h, R 12h
- **env_amp**: A 11h (ataque lento), D 14h, S 15h, R 12h
- **glide**: ON, LEGATO, RATE 10h (os ties deslizam)
- *rate 1/4: 4 passos por compasso, 4 compassos. Os ties pedem o LATCH/TIE.*

## 16-02 · DUB CORDA 1 (song 2, prioridade 1)

rate 1/16 · 32 passos · 26 rest(s) · 2 tie(s)

```
  1: .   .   C4  ~   .   .   .   .   .   .   C4  .   .   .   .   .  
 17: .   .   C4  ~   .   .   .   .   .   .   .   .   .   .   C4  .  
```

- **osc1**: SAW, 8'
- **osc2**: SAW, 8', FREQ +3 semitons (Dó toca Dó+Mib = 5ª e 7ª menor de Fá; afinar de ouvido)
- **mixer**: OSC1 10h, OSC2 10h, SUB OSC 0, NOISE 0
- **filtro**: -24 dB, CUTOFF 10h, RES 9h, EG AMT 13h, KB AMT 12h
- **env_filtro**: A 0, D 11h, S 0, R 10h
- **env_amp**: A 0, D 11h, S 0, R 11h (curto: o delay do EXT IN faz o resto)
- **glide**: OFF
- *No lugar do DUO MODE: um oscilador a +3 semitons dá as duas notas com o seq mono.*

## 16-03 · SEQ GLIDE (song 3, prioridade 1)

rate 1/16 · 16 passos · 0 rest(s) · 0 tie(s)

```
  1: F2  F3  Ab2 F2  C3  F2  Eb3 F2  F2  F3  Ab2 F2  Db3 F2  C3  Ab2
```

- **osc1**: SAW, 16'
- **osc2**: OFF (MIXER OSC2 0)
- **mixer**: OSC1 15h, SUB OSC 10h
- **filtro**: -24 dB, CUTOFF 10h, RES 14h, EG AMT 13h, MULTIDRIVE 10h
- **env_filtro**: A 0, D 10h, S 0, R 9h
- **env_amp**: A 0, D 13h, S 14h, R 9h
- **glide**: ON, sempre (não só legato), RATE 8h
- *Glide em todas as notas: GLIDE ON fora do LEGATO.*

## 16-04 · DARK 16 DIST (song 4, prioridade 1)

rate 1/16 · 64 passos · 0 rest(s) · 0 tie(s)

```
  1: F2  F2  F3  F2  F2  F2  Eb3 F2  F2  F2  F3  F2  F2  F2  C3  F2 
 17: Db2 Db2 Db3 Db2 Db2 Db2 C3  Db2 Db2 Db2 Db3 Db2 Db2 Db2 Ab2 Db2
 33: Eb2 Eb2 Eb3 Eb2 Eb2 Eb2 Db3 Eb2 Eb2 Eb2 Eb3 Eb2 Eb2 Eb2 Bb2 Eb2
 49: C2  C2  C3  C2  C2  C2  Bb2 C2  C2  C2  C3  C2  E2  E2  G2  C3 
```

- **osc1**: SAW, 16'
- **osc2**: SQUARE, 16', detune 12h30
- **mixer**: OSC1 15h, OSC2 14h, SUB OSC 12h, NOISE 9h
- **filtro**: -24 dB, CUTOFF 11h, RES 11h, EG AMT 13h, MULTIDRIVE 15h
- **env_filtro**: A 0, D 10h, S 10h, R 9h
- **env_amp**: A 0, D 12h, S 14h, R 9h
- **glide**: OFF
- *64 passos, 4 compassos, sem rest nem tie. A bateria em meio tempo, o baixo em 16 avos.*

## 16-05 · ROLANTE 3/TEMPO (song 5, prioridade 1)

rate 1/16 · 16 passos · 4 rest(s) · 0 tie(s)

```
  1: .   F2  F2  F2  .   F2  F2  F2  .   F2  F2  F2  .   Ab2 F2  Eb2
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 10h, RES 10h, EG AMT 14h, MULTIDRIVE 10h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF

## 16-06 · OUTRUN OITAVAS 16 (song 6, prioridade 1)

rate 1/16 · 64 passos · 0 rest(s) · 0 tie(s)

```
  1: F2  F3  F2  F3  F2  F3  F2  F3  F2  F3  F2  F3  F2  F3  F2  F3 
 17: Db2 Db3 Db2 Db3 Db2 Db3 Db2 Db3 Db2 Db3 Db2 Db3 Db2 Db3 Db2 Db3
 33: Eb2 Eb3 Eb2 Eb3 Eb2 Eb3 Eb2 Eb3 Eb2 Eb3 Eb2 Eb3 Eb2 Eb3 Eb2 Eb3
 49: C2  C3  C2  C3  C2  C3  C2  C3  C2  C3  C2  C3  C2  C3  C2  C3 
```

- **osc1**: SAW, 16'
- **osc2**: SQUARE, 16', detune leve
- **mixer**: OSC1 13h, OSC2 12h, SUB OSC 10h
- **filtro**: -24 dB, CUTOFF 11h, RES 10h, EG AMT 13h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 11h, S 12h, R 9h
- **glide**: OFF
- *64 passos sem rest nem tie.*

## 16-07 · DRONE LONGO (song 7, prioridade 1)

rate 1/4 · 8 passos · 0 rest(s) · 7 tie(s)

```
  1: F2  ~   ~   ~   ~   ~   ~   ~  
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 10h, RES 10h, EG AMT 14h, MULTIDRIVE 10h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 13h, D 15h, S 17h, R 15h
- **glide**: OFF
- **lfo**: LFO1 TRI muito lento -> CUTOFF, AMOUNT 11h
- *Alternativa sem sequência: segurar Fá com o LATCH do arpejador.*

## 15-01 · CHILL REDONDO 2 (song 1, prioridade 2)

rate 1/4 · 16 passos · 0 rest(s) · 10 tie(s)

```
  1: D2  ~   ~   ~   C3  ~   Bb2 ~   F2  ~   ~   ~   A2  ~   E2  ~  
```

- **osc1**: TRIANGLE (WAVE 9h), 16'
- **osc2**: SQUARE, 16', baixo no mixer
- **mixer**: OSC1 14h, OSC2 9h, SUB OSC 12h, NOISE 0
- **filtro**: -24 dB, CUTOFF 9h30, RES 8h, EG AMT 11h, KB AMT 12h
- **env_filtro**: A 11h, D 13h, S 12h, R 12h
- **env_amp**: A 11h (ataque lento), D 14h, S 15h, R 12h
- **glide**: ON, LEGATO, RATE 10h (os ties deslizam)

## 15-02 · DUB CORDA 2 (song 2, prioridade 2)

rate 1/16 · 32 passos · 25 rest(s) · 3 tie(s)

```
  1: .   .   C4  ~   .   .   .   .   .   .   Bb3 .   .   .   .   .  
 17: .   .   C4  ~   .   .   .   .   .   .   Ab3 ~   .   .   .   .  
```

- **osc1**: SAW, 8'
- **osc2**: SAW, 8', FREQ +3 semitons (Dó toca Dó+Mib = 5ª e 7ª menor de Fá; afinar de ouvido)
- **mixer**: OSC1 10h, OSC2 10h, SUB OSC 0, NOISE 0
- **filtro**: -24 dB, CUTOFF 10h, RES 9h, EG AMT 13h, KB AMT 12h
- **env_filtro**: A 0, D 11h, S 0, R 10h
- **env_amp**: A 0, D 11h, S 0, R 11h (curto: o delay do EXT IN faz o resto)
- **glide**: OFF

## 15-03 · SEQ GLIDE 32 (song 3, prioridade 2)

rate 1/16 · 32 passos · 0 rest(s) · 1 tie(s)

```
  1: F2  F3  Ab2 F2  C3  F2  Eb3 F2  F2  F3  Ab2 F2  Db3 F2  C3  Ab2
 17: F2  F3  Ab2 F2  C3  F2  Eb3 F2  Bb2 F3  Ab2 F2  C3  ~   Eb3 F3 
```

- **osc1**: SAW, 16'
- **osc2**: OFF (MIXER OSC2 0)
- **mixer**: OSC1 15h, SUB OSC 10h
- **filtro**: -24 dB, CUTOFF 9h, RES 15h, EG AMT 15h, KB AMT 12h, MULTIDRIVE 13h
- **env_filtro**: A 0, D 10h, S 0, R 9h
- **env_amp**: A 0, D 13h, S 14h, R 9h
- **glide**: ON, sempre, RATE 8h

## 15-04 · DARK PULSO (song 4, prioridade 2)

rate 1/16 · 16 passos · 5 rest(s) · 0 tie(s)

```
  1: F2  .   F2  F3  .   F2  Ab2 .   F2  .   F2  F3  .   C3  Bb2 Ab2
```

- **osc1**: SAW, 16'
- **osc2**: SQUARE, 16', detune 12h30
- **mixer**: OSC1 15h, OSC2 14h, SUB OSC 12h, NOISE 9h
- **filtro**: -24 dB, CUTOFF 11h, RES 11h, EG AMT 13h, MULTIDRIVE 15h
- **env_filtro**: A 0, D 10h, S 10h, R 9h
- **env_amp**: A 0, D 12h, S 14h, R 9h
- **glide**: OFF

## 15-05 · LEAD GATE GLIDE (song 5, prioridade 2)

rate 1/16 · 32 passos · 9 rest(s) · 9 tie(s)

```
  1: C4  ~   .   Eb4 ~   .   F4  .   Ab4 ~   G4  ~   F4  .   Eb4 .  
 17: C4  ~   .   Eb4 ~   .   F4  .   G4  ~   Ab4 ~   Bb4 ~   C5  .  
```

- **osc1**: SAW, 8'
- **osc2**: SAW, 4', detune leve
- **mixer**: OSC1 12h, OSC2 11h
- **filtro**: -12 dB, CUTOFF 12h, RES 11h, EG AMT 12h
- **env_filtro**: A 0, D 12h, S 12h, R 10h
- **env_amp**: A 0, D 12h, S 15h, R 10h
- **glide**: ON, LEGATO, RATE 10h
- *O gate vem dos rests; o glide, dos ties entre notas diferentes (conferir de ouvido).*

## 15-06 · OUTRUN PULSO 16 (song 6, prioridade 2)

rate 1/16 · 64 passos · 0 rest(s) · 0 tie(s)

```
  1: F2  F2  F2  F3  F2  F2  F2  F3  F2  F2  F2  F3  F2  F2  F2  F3 
 17: Db2 Db2 Db2 Db3 Db2 Db2 Db2 Db3 Db2 Db2 Db2 Db3 Db2 Db2 Db2 Db3
 33: Eb2 Eb2 Eb2 Eb3 Eb2 Eb2 Eb2 Eb3 Eb2 Eb2 Eb2 Eb3 Eb2 Eb2 Eb2 Eb3
 49: C2  C2  C2  C3  C2  C2  C2  C3  C2  C2  C2  C3  C2  C2  C2  C3 
```

- **osc1**: SAW, 16'
- **osc2**: SQUARE, 16', detune leve
- **mixer**: OSC1 13h, OSC2 12h, SUB OSC 10h
- **filtro**: -24 dB, CUTOFF 11h, RES 10h, EG AMT 13h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 11h, S 12h, R 9h
- **glide**: OFF

