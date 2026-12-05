# Show TR-1000 + Sub 37 — os presets do Sub 37

Gerado de `set/show.yaml`. Banco 16 = prioridade 1 (song n → preset 16-n); banco 15 = os alternativos (prioridade 2). Notas com C4 = 60 = Dó central. Patch = ponto de partida, ajustar de ouvido. Entrada: `python3 show.py sub37 --preset 16-01` (DOMINGO.md, bloco 14:00).

## 16-01 · DUB CORDA 1 (song 1, prioridade 1)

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

## 16-02 · DUB QUINTA + SUB (song 2, prioridade 1)

rate 1/16 · 32 passos · 25 rest(s) · 2 tie(s)

```
  1: .   .   F3  ~   .   .   .   .   .   .   F3  .   .   .   Eb3 .  
 17: .   .   F3  ~   .   .   .   .   .   .   Ab3 .   .   .   .   .  
```

- **osc1**: SAW, 8'
- **osc2**: SAW, 8', FREQ +7 semitons (quinta)
- **mixer**: OSC1 10h, OSC2 9h, SUB OSC 13h (o baixo de 1 nota)
- **filtro**: -24 dB, CUTOFF 10h, RES 9h, EG AMT 13h, KB AMT 12h
- **env_filtro**: A 0, D 11h, S 0, R 10h
- **env_amp**: A 0, D 11h, S 0, R 11h (curto: o delay do EXT IN faz o resto)
- **glide**: OFF

## 16-03 · BAIXO ROLANTE (song 3, prioridade 1)

rate 1/16 · 16 passos · 6 rest(s) · 0 tie(s)

```
  1: .   F2  F2  .   .   F2  F2  F3  .   F2  F2  .   .   F2  Ab2 F2 
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 10h, RES 10h, EG AMT 14h, MULTIDRIVE 10h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF

## 16-04 · LINHA 7 (song 4, prioridade 1)

rate 1/16 · 7 passos · 2 rest(s) · 0 tie(s)

```
  1: C3  .   Eb3 C3  .   G2  Bb2
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 11h, RES 12h, EG AMT 13h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF
- *7 steps contra os 16 da TR: a linha anda sozinha (Dó menor).*

## 16-05 · SEQ GLIDE (song 5, prioridade 1)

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

## 16-06 · DRONE PULSO 8 (song 6, prioridade 1)

rate 1/8 · 8 passos · 0 rest(s) · 0 tie(s)

```
  1: F2  F2  F2  F2  F2  F2  Eb2 F2 
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 10h, RES 10h, EG AMT 14h, MULTIDRIVE 10h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 13h, S 13h, R 14h (a cauda vira drone)
- **glide**: OFF
- **lfo**: LFO1 TRI lento -> CUTOFF, AMOUNT 10h

## 16-07 · BAIXO DIST CONTRA (song 7, prioridade 1)

rate 1/16 · 16 passos · 12 rest(s) · 0 tie(s)

```
  1: .   .   F2  .   .   .   F2  .   .   .   F2  .   .   .   F2  .  
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 11h, RES 10h, EG AMT 13h, MULTIDRIVE 15h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF
- *O side chain do EXT IN (fonte BD, fundo) faz o baixo respirar.*

## 16-08 · ROLANTE 3/TEMPO (song 8, prioridade 1)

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

## 16-09 · ACID 1 (song 9, prioridade 1)

rate 1/16 · 16 passos · 2 rest(s) · 3 tie(s)

```
  1: F2  F2  ~   F3  .   Ab2 F2  ~   Eb3 .   F2  C3  F2  ~   Db3 F2 
```

- **osc1**: SAW, 16'
- **osc2**: OFF (MIXER OSC2 0)
- **mixer**: OSC1 15h, SUB OSC 10h
- **filtro**: -24 dB, CUTOFF 9h, RES 15h, EG AMT 15h, KB AMT 12h, MULTIDRIVE 13h
- **env_filtro**: A 0, D 10h, S 0, R 9h
- **env_amp**: A 0, D 13h, S 14h, R 9h
- **glide**: ON, LEGATO, RATE 9h

## 16-10 · SERRILHADO (song 10, prioridade 1)

rate 1/32 · 32 passos · 17 rest(s) · 0 tie(s)

```
  1: .   .   F2  .   F2  .   F2  .   .   .   F2  .   F2  F2  F2  .  
 17: .   .   F2  .   F2  .   F2  F2  .   .   Eb2 .   F2  F2  F2  .  
```

- **osc1**: SAW, 16'
- **osc2**: SAW, 16', detune 12h30
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 11h, RES 11h, EG AMT 14h, MULTIDRIVE 14h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF
- *rate 1/32: cada semicolcheia = 2 steps; 'F2 F2' = o ratchet, 'F2 .' = nota curta.*

## 16-11 · ARPEJO 64 (song 11, prioridade 1)

rate 1/16 · 64 passos · 0 rest(s) · 0 tie(s)

```
  1: F3  Ab3 C4  Eb4 G4  Eb4 C4  Ab3 F3  Ab3 C4  Eb4 G4  Eb4 C4  Ab3
 17: Db3 F3  Ab3 C4  Eb4 C4  Ab3 F3  Db3 F3  Ab3 C4  Eb4 C4  Ab3 F3 
 33: Eb3 G3  Bb3 Db4 F4  Db4 Bb3 G3  Eb3 G3  Bb3 Db4 F4  Db4 Bb3 G3 
 49: C3  Eb3 G3  Bb3 C4  Bb3 G3  Eb3 C3  Eb3 G3  Bb3 C4  Bb3 G3  Eb3
```

- **osc1**: SAW, 8'
- **osc2**: SQUARE, 8', detune leve
- **mixer**: OSC1 12h, OSC2 11h, SUB 9h
- **filtro**: -24 dB, CUTOFF 11h, RES 12h, EG AMT 12h
- **env_filtro**: A 0, D 11h, S 10h, R 10h
- **env_amp**: A 0, D 12h, S 13h, R 11h
- **glide**: ON, sempre, RATE 7h (só um toque)
- *Fm9 -> Db -> Eb7 -> Cm7, 4 compassos, sem rest nem tie: entra de uma vez.*

## 16-12 · DUB DESCIDA (song 12, prioridade 1)

rate 1/16 · 32 passos · 24 rest(s) · 3 tie(s)

```
  1: .   .   C4  ~   .   .   .   .   .   .   Bb3 .   .   .   .   .  
 17: .   .   Ab3 ~   .   .   .   .   .   .   G3  .   .   .   F3  ~  
```

- **osc1**: SAW, 8'
- **osc2**: SAW, 8', FREQ +3 semitons (Dó toca Dó+Mib = 5ª e 7ª menor de Fá; afinar de ouvido)
- **mixer**: OSC1 10h, OSC2 10h, SUB OSC 0, NOISE 0
- **filtro**: -24 dB, CUTOFF 10h, RES 9h, EG AMT 13h, KB AMT 12h
- **env_filtro**: A 0, D 11h, S 0, R 10h
- **env_amp**: A 0, D 11h, S 0, R 11h (curto: o delay do EXT IN faz o resto)
- **glide**: OFF

## 16-13 · DRONE LONGO (song 13, prioridade 1)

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

## 15-01 · DUB CORDA 2 (song 1, prioridade 2)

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

## 15-03 · PULSO ESPARSO (song 3, prioridade 2)

rate 1/16 · 16 passos · 8 rest(s) · 0 tie(s)

```
  1: .   F2  .   F2  .   F2  .   F2  .   F2  .   Eb2 .   F2  .   F2 
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 10h, RES 10h, EG AMT 14h, MULTIDRIVE 10h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF

## 15-04 · LINHA 5 (song 4, prioridade 2)

rate 1/16 · 5 passos · 2 rest(s) · 0 tie(s)

```
  1: C3  .   G2  .   Eb3
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 10h, RES 10h, EG AMT 14h, MULTIDRIVE 10h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF

## 15-05 · SEQ GLIDE 32 (song 5, prioridade 2)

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

## 15-07 · BAIXO DIST 2 (song 7, prioridade 2)

rate 1/16 · 16 passos · 10 rest(s) · 0 tie(s)

```
  1: .   .   F2  F2  .   .   F2  .   .   .   F2  F2  .   .   Eb2 .  
```

- **osc1**: SQUARE->SAW (12h), 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 11h, RES 10h, EG AMT 13h, MULTIDRIVE 15h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF

## 15-08 · LEAD GATE GLIDE (song 8, prioridade 2)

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

## 15-09 · ACID 2 (song 9, prioridade 2)

rate 1/16 · 16 passos · 3 rest(s) · 3 tie(s)

```
  1: F2  .   F3  ~   Eb3 F2  .   Ab2 ~   F2  C3  .   F2  Db3 ~   C3 
```

- **osc1**: SAW, 16'
- **osc2**: OFF (MIXER OSC2 0)
- **mixer**: OSC1 15h, SUB OSC 10h
- **filtro**: -24 dB, CUTOFF 9h, RES 15h, EG AMT 15h, KB AMT 12h, MULTIDRIVE 13h
- **env_filtro**: A 0, D 10h, S 0, R 9h
- **env_amp**: A 0, D 13h, S 14h, R 9h
- **glide**: ON, LEGATO, RATE 9h

## 15-10 · SERRILHADO 2 (song 10, prioridade 2)

rate 1/32 · 32 passos · 17 rest(s) · 0 tie(s)

```
  1: .   .   F2  .   F2  F2  F2  .   .   .   F2  .   F2  .   Ab2 .  
 17: .   .   F2  F2  F2  .   F2  .   .   .   C3  .   F2  F2  Eb2 .  
```

- **osc1**: SAW, 16'
- **osc2**: SAW, 16', FREQ 0 (detune leve)
- **mixer**: OSC1 13h, OSC2 11h, SUB OSC 12h
- **filtro**: -24 dB, CUTOFF 11h, RES 11h, EG AMT 14h, MULTIDRIVE 14h
- **env_filtro**: A 0, D 10h, S 9h, R 9h
- **env_amp**: A 0, D 12h, S 13h, R 9h
- **glide**: OFF

## 15-12 · DUB ESPAÇO (song 12, prioridade 2)

rate 1/16 · 32 passos · 26 rest(s) · 4 tie(s)

```
  1: .   .   .   .   .   .   C4  ~   ~   .   .   .   .   .   .   .  
 17: .   .   .   .   .   .   Ab3 ~   ~   .   .   .   .   .   .   .  
```

- **osc1**: SAW, 8'
- **osc2**: SAW, 8', FREQ +3 semitons (Dó toca Dó+Mib = 5ª e 7ª menor de Fá; afinar de ouvido)
- **mixer**: OSC1 10h, OSC2 10h, SUB OSC 0, NOISE 0
- **filtro**: -24 dB, CUTOFF 10h, RES 9h, EG AMT 13h, KB AMT 12h
- **env_filtro**: A 0, D 11h, S 0, R 10h
- **env_amp**: A 0, D 11h, S 0, R 11h (curto: o delay do EXT IN faz o resto)
- **glide**: OFF

