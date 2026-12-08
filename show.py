#!/usr/bin/env python3
"""
show.py - o show TR-1000 + Sub 37 + GM-800 a partir de UMA fonte (set/show.yaml)

    python3 show.py validar                 confere o show.yaml inteiro
    python3 show.py tudo [--dry-run]        ritmos + grades + escritas + folha + sub37.md + gm800
    python3 show.py ritmos   [--dry-run]    set/gerado/ritmos_show.json (a aba Ritmos le)
    python3 show.py grades   [--dry-run]    set/saida/grades.html e .md (imprimir)
    python3 show.py escritas [--dry-run]    set/saida/escritas/*.txt (cada pacote, no portao)
    python3 show.py folha    [--dry-run]    set/saida/folha.html e .md, set/saida/sub37.md
    python3 show.py gm800    [--dry-run]    set/saida/gm800.html e .md (a ficha das cenas)
    python3 show.py sub37 --preset 16-01 [--dry-run] [--porta TRECHO] [--indice N]
    python3 show.py sub37 --todos [--prioridade 1] [--dry-run]
    python3 show.py sub37-dump [--saida ARQ.syx] [--segundos 90]    backup (so escuta)
    python3 show.py sub37-restaurar ARQ.syx [--sim]                  devolve o backup

QUEM ESCREVE NA TR-1000 NAO E ESTE ARQUIVO. Os patterns entram na aba Ritmos
do TR-1000 Controller (estilo SHOW) e o Luan aperta o Play: o mesmo caminho,
o mesmo portao (conexao_serial.conferir_pacote) e o mesmo diario/Restaurar
dos 83 ritmos (REFERENCIA 7.9/7.10). Nao existe .syx: a TR-1000 nao edita
pattern por SysEx (o App fala uma serial propria, REFERENCIA 2.1c). O
`escritas` monta os pacotes que o Play mandaria e passa cada um no portao, sem
abrir porta nenhuma.

O `sub37` e o `sub37-restaurar` sao as unicas coisas daqui que mandam bytes,
e so para o Sub 37 (notas em step record; o SysEx do proprio backup dele), e
SO com o Luan rodando (o agente nunca roda). O `sub37-dump` so escuta. As
portas abrem por indice do rtmidi (portas.py, armadilha 3 do CLAUDE.md), por
trecho do nome.

O GM-800 nao recebe nada daqui: o projeto nao tem SysEx nem editor dele, e as
cenas sao montadas a mao pela ficha (`gm800`). O SHUFFLE dos patterns tambem
nao vai pela serial (nao e gravavel, biblioteca.py): e um passo de painel que
as grades e a folha lembram.
"""
import argparse, copy, html, json, os, sys, time

import campos
import conexao_serial as cs
import parametros
import ritmos
import tr1000_serial as ts

AQUI = os.path.dirname(os.path.abspath(__file__))
FONTE = os.path.join(AQUI, "set", "show.yaml")
SAIDA = os.path.join(AQUI, "set", "saida")
ID_PREFIXO = "show_"

CAMPOS_LINHA = ("prob", "sub", "cycle", "start", "layer", "alt")
CHARS = "".join(ritmos.VEL) + "."
NOTAS = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6,
         "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
NOTA_MIN, NOTA_MAX = 36, 72                     # C2..C5 (o show.yaml explica)
MAX_PASSOS_SUB37 = 64
ESPERA_ESCRITA = 0.02                           # s por escrita (o 03 volta em 2-30 ms)
MUNDOS = ("techno", "synth")
TRANSICOES = ("inicio", "pad", "half-time", "direta")
PAPEIS_GM800 = ("pad", "lead", "textura")


class ErroShow(ValueError):
    pass


# ── carregar e compilar ──────────────────────────────────────
def carregar(caminho=FONTE):
    import yaml                                 # so aqui: o Controller le o JSON
    with open(caminho, encoding="utf-8") as f:
        return yaml.safe_load(f)


def x_do_slot(slot):
    """'1-01' -> 0, '2-01' -> 16 (o x global; REFERENCIA 2.1c)."""
    try:
        banco, n = (int(p) for p in str(slot).split("-"))
    except ValueError:
        raise ErroShow(f"slot {slot!r} (use banco-numero, ex. 1-01)") from None
    if not (1 <= banco <= 8 and 1 <= n <= 16):
        raise ErroShow(f"slot {slot!r} fora de 1-01..8-16")
    return (banco - 1) * 16 + (n - 1)


def _limpa(s):
    return "".join(c for c in s if c not in ritmos.SEPARADORES)


def _passos_de(chave, grade, campo, onde):
    """Uma chave de campo -> os steps (0-based): int = o step, char = todo
    step com aquele char."""
    if isinstance(chave, bool):
        raise ErroShow(f"{onde}: chave {chave!r} em {campo}")
    if isinstance(chave, int):
        if not 1 <= chave <= len(grade):
            raise ErroShow(f"{onde}: {campo} no step {chave}, fora de 1..{len(grade)}")
        return [chave - 1]
    if isinstance(chave, str) and chave in ritmos.VEL:
        return [i for i, c in enumerate(grade) if c == chave]
    raise ErroShow(f"{onde}: {campo} com chave {chave!r} (step 1..16 ou um de {''.join(ritmos.VEL)})")


def compilar_linha(spec, onde):
    """Uma linha do show.yaml -> 16 itens no formato de lista do ritmos.py
    (None, int = velocity, ou dict com vel e os campos do step)."""
    if isinstance(spec, str):
        spec = {"grade": spec}
    if not isinstance(spec, dict) or "grade" not in spec:
        raise ErroShow(f"{onde}: linha sem grade")
    sobra = set(spec) - {"grade"} - set(CAMPOS_LINHA)
    if sobra:
        raise ErroShow(f"{onde}: campos desconhecidos {sorted(sobra)}")
    grade = _limpa(spec["grade"])
    if len(grade) != campos.N_STEPS:
        raise ErroShow(f"{onde}: {len(grade)} steps, precisa de 16")
    ruins = set(grade) - set(CHARS)
    if ruins:
        raise ErroShow(f"{onde}: chars {sorted(ruins)} (use {CHARS})")
    itens = [None if c == "." else {"vel": ritmos.VEL[c]} for c in grade]
    for campo in CAMPOS_LINHA:
        if campo not in spec:
            continue
        val = spec[campo]
        if campo == "alt":
            if val is True:
                val = {c: True for c in ritmos.VEL}
            elif isinstance(val, list):
                val = {s: True for s in val}
        if not isinstance(val, dict):            # escalar: todo step que toca
            val = {c: val for c in ritmos.VEL}
            tolerante = True
        else:
            tolerante = False
        for chave, v in val.items():
            for s in _passos_de(chave, grade, campo, onde):
                if itens[s] is None:
                    if tolerante or isinstance(chave, str):
                        continue
                    raise ErroShow(f"{onde}: {campo} no step {s + 1}, que nao toca")
                itens[s][campo] = v
    return [None if i is None else (i["vel"] if set(i) == {"vel"} else i) for i in itens]


def _aplicar(base, mudancas, onde):
    out = copy.deepcopy(base)
    for tr, spec in mudancas.items():
        if tr not in ritmos.TRACKS:
            raise ErroShow(f"{onde}: track {tr!r} (a TR-1000: {' '.join(ritmos.TRACKS)})")
        if spec is None:
            out.pop(tr, None)
        else:
            out[tr] = spec
    return out


def resolver_padrao(nome, padroes, _pilha=()):
    """O pattern com a heranca resolvida: {'variacoes': {var: {track: spec}},
    e os campos (kit, bpm, last_trk...)}."""
    if nome not in padroes:
        raise ErroShow(f"pattern {nome!r} nao existe")
    if nome in _pilha:
        raise ErroShow(f"heranca circular: {' -> '.join(_pilha + (nome,))}")
    p = padroes[nome]
    if "base" in p:
        res = copy.deepcopy(resolver_padrao(p["base"], padroes, _pilha + (nome,)))
    else:
        res = {"variacoes": {}}
    for k, v in p.items():
        if k not in ("base", "todas", "variacoes"):
            res[k] = copy.deepcopy(v)
    if "base" in p and "slot" not in p:
        raise ErroShow(f"{nome}: a irma precisa do proprio slot")
    variacoes = res["variacoes"]
    for var in list(variacoes):
        variacoes[var] = _aplicar(variacoes[var], p.get("todas") or {}, f"{nome} todas")
    for var, corpo in (p.get("variacoes") or {}).items():
        if var not in ritmos.VARIACOES:
            raise ErroShow(f"{nome}: variacao {var!r} (A..H, Fill 1..4)")
        corpo = dict(corpo or {})
        de = corpo.pop("de", None)
        if de is not None:
            if de not in variacoes:
                raise ErroShow(f"{nome} {var}: de {de!r}, que ainda nao existe")
            inicio = variacoes[de]
        else:
            inicio = variacoes.get(var, {})
        variacoes[var] = _aplicar(inicio, corpo, f"{nome} {var}")
    res["variacoes"] = {v: variacoes[v] for v in ritmos.VARIACOES if v in variacoes}
    return res


def compilar(show):
    """-> lista de dicts de pattern compilado: o ritmo (formato do ritmos.py)
    e o que as folhas precisam (slot, x, kit, tom...)."""
    kits = show.get("kits") or {}
    for kid, k in kits.items():
        n = k.get("n")
        if not isinstance(n, int) or not 1 <= n <= len(ritmos.KITS):
            raise ErroShow(f"kit {kid}: n {n!r} fora de 1..{len(ritmos.KITS)}")
        if ritmos.KITS[n - 1] != k.get("nome"):
            raise ErroShow(f"kit {kid}: o kit {n} e {ritmos.KITS[n - 1]!r}, nao {k.get('nome')!r}")
    meta = show.get("show") or {}
    padroes = show.get("padroes") or {}
    out, slots = [], {}
    for nome in padroes:
        p = resolver_padrao(nome, padroes)
        for chave in ("nome", "slot", "bpm", "kit"):
            if chave not in p:
                raise ErroShow(f"{nome}: falta {chave!r}")
        if p["kit"] not in kits:
            raise ErroShow(f"{nome}: kit {p['kit']!r} nao esta em kits")
        x = x_do_slot(p["slot"])
        if p["slot"] in slots:
            raise ErroShow(f"{nome}: slot {p['slot']} ja e do {slots[p['slot']]}")
        slots[p["slot"]] = nome
        kit = kits[p["kit"]]
        mundo = p.get("mundo")
        if mundo is not None and mundo not in MUNDOS:
            raise ErroShow(f"{nome}: mundo {mundo!r} ({', '.join(MUNDOS)})")
        shuffle = p.get("shuffle", 0)
        if isinstance(shuffle, bool) or not isinstance(shuffle, int) or not 0 <= shuffle <= 100:
            raise ErroShow(f"{nome}: shuffle {shuffle!r} (inteiro 0..100, o medido)")
        variacoes = {}
        for var, linhas in p["variacoes"].items():
            variacoes[var] = {tr: compilar_linha(spec, f"{nome} {var} {tr}")
                              for tr, spec in linhas.items()}
        r = {
            "id": ID_PREFIXO + nome.lower(),
            "nome": f"{p['slot']} · {nome} {p['nome']}",
            "estilo": meta.get("estilo_aba", "SHOW"),
            "bpm": p["bpm"],
            "kit": kit["nome"],
            "scale": "16th",
            "last": 16,
            "fonte": "set/show.yaml (show.py ritmos)",
            "obs": (f"Grave no {p['slot']} do projeto {meta.get('projeto', '?')}, com o kit "
                    f"{kit['n']:03d}"
                    + (f" e Shuffle {shuffle:+d}" if shuffle else "")
                    + ": o Play escreve o kit do pattern, o KIT Ref e o shuffle; o WRITE "
                    "vai pela serial (lote.py) ou pelo painel."),
            "variacoes": variacoes,
            "chain": "A",
        }
        if shuffle:
            r["shuffle"] = shuffle
        if p.get("last_trk"):
            r["last_trk"] = dict(p["last_trk"])
        if kit.get("mix") and not p.get("sem_mix"):
            r["mix"] = dict(kit["mix"])
        try:
            ritmos.validar(r)
        except ValueError as e:
            raise ErroShow(str(e)) from None
        out.append({"nome": nome, "titulo": p["nome"], "slot": p["slot"], "x": x,
                    "kit_id": p["kit"], "kit": kit, "tom": p.get("tom", "Fá menor"),
                    "bpm": p["bpm"], "mundo": mundo, "shuffle": shuffle, "ritmo": r})
    return out


def _passos_sub37(texto, onde):
    """'F2 . ~ Ab2' -> [('nota', 41, 'F2'), ('rest',), ('tie',), ...]."""
    out = []
    for tok in texto.replace("|", " ").split():
        if tok == ".":
            out.append(("rest",))
        elif tok == "~":
            if not out or out[-1][0] == "rest":
                raise ErroShow(f"{onde}: tie sem nota antes")
            out.append(("tie",))
        else:
            nome, oit = tok[:-1], tok[-1]
            if nome not in NOTAS or not oit.isdigit():
                raise ErroShow(f"{onde}: nota {tok!r} (ex. F2, Ab3, C#4)")
            midi = 12 * (int(oit) + 1) + NOTAS[nome]
            if not NOTA_MIN <= midi <= NOTA_MAX:
                raise ErroShow(f"{onde}: {tok} = {midi}, fora de C2..C5 (36..72)")
            out.append(("nota", midi, tok))
    if not out:
        raise ErroShow(f"{onde}: sem passos")
    if len(out) > MAX_PASSOS_SUB37:
        raise ErroShow(f"{onde}: {len(out)} passos, o Sub 37 guarda ate 64")
    if out[0][0] == "tie":
        raise ErroShow(f"{onde}: comeca com tie")
    return out


def cenas_gm800(show):
    """As cenas do GM-800, conferidas. -> {id: cena}. Nada daqui vai ao GM-800:
    e a ficha para montar a mao."""
    cenas = {}
    for c in (show.get("gm800") or {}).get("cenas") or []:
        cid = c.get("id")
        if not cid or cid in cenas:
            raise ErroShow(f"GM-800: cena sem id ou repetida ({cid!r})")
        partes = c.get("partes") or []
        if not 1 <= len(partes) <= 4:
            raise ErroShow(f"GM-800 {cid}: {len(partes)} partes (a cena tem 1..4)")
        for i, pa in enumerate(partes, 1):
            tone = pa.get("tone")
            if isinstance(tone, bool) or not isinstance(tone, int) or not 1 <= tone <= 9999:
                raise ErroShow(f"GM-800 {cid} parte {i}: tone {tone!r} (o numero da Sound List)")
            if not pa.get("nome"):
                raise ErroShow(f"GM-800 {cid} parte {i}: sem o nome do tone")
            if pa.get("papel") not in PAPEIS_GM800:
                raise ErroShow(f"GM-800 {cid} parte {i}: papel {pa.get('papel')!r} ({', '.join(PAPEIS_GM800)})")
        if not c.get("songs"):
            raise ErroShow(f"GM-800 {cid}: diga em que songs ela toca")
        cenas[cid] = c
    return cenas


def _conferir_transicoes(songs):
    """A ordem do set: toda troca de kit cai numa ponte de pad (o stop); o
    half-time e a direta trocam de song tocando, no mesmo kit."""
    antes = None
    for so in songs:
        if so.get("seguranca"):
            continue
        n, t, pat = so["n"], so.get("transicao"), so["_pat"]
        if t not in TRANSICOES:
            raise ErroShow(f"song {n}: transicao {t!r} ({', '.join(TRANSICOES)})")
        if antes is None:
            if t != "inicio":
                raise ErroShow(f"song {n}: a primeira song entra por 'inicio', nao {t!r}")
        else:
            if t == "inicio":
                raise ErroShow(f"song {n}: 'inicio' so na primeira song")
            if pat["kit_id"] != antes["kit_id"] and t != "pad":
                raise ErroShow(f"song {n}: troca o kit ({antes['kit_id']} -> {pat['kit_id']}) "
                               f"numa transicao {t!r}; troca de kit so na ponte de pad")
            if t == "half-time" and pat["bpm"] != antes["bpm"]:
                raise ErroShow(f"song {n}: half-time pede o mesmo BPM ({antes['bpm']} -> {pat['bpm']})")
        antes = pat


def validar_tudo(show):
    """Compila e confere songs, Sub 37 e GM-800. -> (patterns, songs, presets);
    cada song leva _pat, _secoes e _cena (a do GM-800, ou None)."""
    pats = compilar(show)
    por_nome = {p["nome"]: p for p in pats}
    presets = {}
    for s in show.get("sub37") or []:
        pid = s.get("preset", "?")
        banco, _, num = str(pid).partition("-")
        if not (banco.isdigit() and num.isdigit() and 1 <= int(banco) <= 16 and 1 <= int(num) <= 16):
            raise ErroShow(f"Sub 37: preset {pid!r} (banco-numero, 1..16)")
        if pid in presets:
            raise ErroShow(f"Sub 37: preset {pid} repetido")
        if s.get("rate") not in ("1/4", "1/8", "1/16", "1/32"):
            raise ErroShow(f"Sub 37 {pid}: rate {s.get('rate')!r}")
        s = dict(s, _passos=_passos_sub37(s.get("passos", ""), f"Sub 37 {pid}"))
        presets[pid] = s
    cenas = cenas_gm800(show)
    songs, ns = [], set()
    template = show.get("template_secoes") or []
    for so in show.get("songs") or []:
        n = so.get("n")
        if n in ns:
            raise ErroShow(f"song {n} repetida")
        ns.add(n)
        if so.get("padrao") not in por_nome:
            raise ErroShow(f"song {n}: padrao {so.get('padrao')!r}")
        pat = por_nome[so["padrao"]]
        if isinstance(template, dict):          # um template por mundo
            if not so.get("secoes") and pat["mundo"] not in template:
                raise ErroShow(f"song {n}: o {pat['nome']} nao tem mundo com template")
            padrao = template.get(pat["mundo"]) or []
        else:
            padrao = template
        secoes = so.get("secoes") or padrao
        for sec in secoes:
            if sec["var"] not in pat["ritmo"]["variacoes"]:
                raise ErroShow(f"song {n}: a variacao {sec['var']} nao existe no {pat['nome']}")
            modo = str(sec["modo"])
            if modo not in ("WAIT", "SKIP", "END") and not (
                    modo.startswith("LOOP ") and modo[5:-1].isdigit() and modo.endswith("x")
                    and 1 <= int(modo[5:-1]) <= 64):
                raise ErroShow(f"song {n}: modo {modo!r} (LOOP 1x..64x, WAIT, SKIP, END)")
        for pid in so.get("sub37") or []:
            if pid not in presets:
                raise ErroShow(f"song {n}: preset do Sub 37 {pid} nao existe")
        for var in so.get("dicas") or {}:
            if var not in pat["ritmo"]["variacoes"]:
                raise ErroShow(f"song {n}: dica para a variacao {var}, que o pattern nao tem")
        cena = None
        if so.get("gm800") is not None:
            if so["gm800"] not in cenas:
                raise ErroShow(f"song {n}: cena do GM-800 {so['gm800']!r} nao existe")
            cena = cenas[so["gm800"]]
            if n not in cena["songs"]:
                raise ErroShow(f"song {n}: a cena {cena['id']} nao lista a song {n} em songs")
        songs.append(dict(so, _pat=pat, _secoes=secoes, _cena=cena))
    _conferir_transicoes(songs)
    return pats, songs, presets


# ── as escritas (o que o Play mandaria), conferidas no portao ──
def _cab_vazio():
    """Um cabecalho de pattern INIT presumido: Scale 16th, chain A, LAST 16."""
    cab = [0] * 248
    cab[campos.CAB_SCALE], cab[campos.CAB_VARIACOES] = 2, 1
    for v in range(campos.N_VARS):
        cab[campos.CAB_LAST_VAR + v] = 15
    for t in range(campos.N_TRACKS):
        cab[campos.CAB_LAST_TRK + t] = 15
    return cab


def _steps_vazios():
    return [0] * 64 + [100] * 16 + [0] * 51       # PROB 100, o resto 0, DIRECTION FWD


def escritas_do_pattern(p, base_steps=None, cab=None):
    """[(bloco, x, y, indice, valor, o que e)] na ordem do Play: steps e
    cabecalho, o tempo, o mix. Contra um pattern vazio, salvo outra base."""
    r, x = p["ritmo"], p["x"]
    base_steps = _steps_vazios() if base_steps is None else base_steps
    cab = _cab_vazio() if cab is None else cab
    lidos = {v: {tr: list(base_steps) for tr in range(campos.N_TRACKS)} for v in ritmos.expandir(r)}
    es = [(e.bloco, e.x, e.y, e.indice, e.valor) for e in ritmos.escritas_do_ritmo(r, x, lidos, cab)]
    x100 = round(r["bpm"] * 100)
    if cab[campos.CAB_TEMPO] != x100:
        es.append((campos.CAB, x, 0, campos.INI_CAB + campos.CAB_TEMPO, x100))
    es.append((campos.B3, 0, 0, campos.INI_B3 + campos.B3_TEMPO, x100))
    x_kit = p["kit"]["n"] - 1
    for id, valor in (r.get("mix") or {}).items():
        par = parametros.TABELA[id]
        es.append(parametros.endereco(par, x_kit, parametros.track_do_id(id)) + (valor,))
    return es


def descrever(bloco, x, y, indice, valor):
    """Uma escrita em portugues: (onde, valor)."""
    if bloco == campos.CAB:
        pos = indice - campos.INI_CAB
        nomes = [(campos.CAB_VARIACOES, 1, "chain (mascara)"), (campos.CAB_SCALE, 1, "Scale"),
                 (campos.CAB_FILL, 1, "FILL"), (campos.CAB_TEMPO, 1, "tempo x100"),
                 (campos.CAB_FIRST_VAR, campos.N_VARS, "FIRST var"),
                 (campos.CAB_LAST_VAR, campos.N_VARS, "LAST var"),
                 (campos.CAB_FIRST_TRK, campos.N_TRACKS, "FIRST track"),
                 (campos.CAB_LAST_TRK, campos.N_TRACKS, "LAST track"),
                 (campos.CAB_TRK_SW, campos.N_TRACKS, "FIRST/LAST proprio")]
        for ini, n, nome in nomes:
            if ini <= pos < ini + n:
                if n == campos.N_VARS:
                    nome = f"{nome} {ritmos.VARIACOES[pos - ini]}"
                elif n == campos.N_TRACKS:
                    nome = f"{nome} {ritmos.TRACKS[pos - ini]}"
                if nome == "Scale":
                    return f"cabecalho {nome}", campos.SCALES[valor]
                if "proprio" in nome:
                    return f"cabecalho {nome}", "liga" if valor else "desliga"
                if "LAST" in nome or "FIRST" in nome:
                    return f"cabecalho {nome}", f"step {valor + 1}"
                return f"cabecalho {nome}", str(valor)
        return f"cabecalho [{pos}]", str(valor)
    if bloco == campos.B3:
        return "bloco 3 tempo atual x100", str(valor)
    if bloco in cs.BLOCOS_DE_STEPS:
        v = (bloco - ts.bloco_de_steps(0)) // ts.BLOCOS_POR_VAR
        rel = indice - ts.INDICE_STEPS
        onde = f"{ritmos.VARIACOES[v]:<6} {ritmos.TRACKS[y]}"
        if rel < 64:
            slot = "layer A" if rel % 4 == 0 else "layer B"
            if valor == ts.SLOT_PAUSA:
                desc = "pausa (FF)"
            else:
                alt = " ALT" if valor & campos.BIT_ALT else ""
                desc = f"nota vel {(valor >> 8) & 0xFF}{alt}"
            return f"{onde} step {rel // 4 + 1:2} {slot}", desc
        if rel == campos.STEP_DIRECAO:
            return f"{onde} DIRECTION", campos.DIRECOES[valor]
        for nome, (ini, mn, _mx) in campos.CAMPOS_STEP.items():
            if ini <= rel < ini + campos.N_STEPS:
                s = rel - ini + 1
                vv = campos.com_sinal(valor) if mn < 0 else valor
                if nome == "sub":
                    vv = campos.SUB_NOMES[vv]
                elif nome == "cycle":
                    vv = campos.CYCLE_NOMES[vv]
                return f"{onde} step {s:2} {nome.upper()}", str(vv)
    for p in parametros.TABELA.values():
        if parametros.endereco(p, x, parametros.track_do_id(p.id)) == (bloco, x, y, indice):
            return f"kit {x + 1:03d} {p.id}", str(valor)
    return f"bloco {bloco} y {y} [{indice}]", str(valor)


def conferir_no_portao(es):
    """Monta o pacote de cada escrita (os bytes que a conexao mandaria) e passa
    no portao. -> [(escrita, pacote)]; ErroShow na primeira recusada."""
    out = []
    for e in es:
        pac = ts.pacote_dados(ts.CAB_ESCRITA, ts.carga_escrever(*e))
        try:
            cs.conferir_pacote(pac)
        except PermissionError as exc:
            raise ErroShow(f"o portao recusaria {e}: {exc}") from None
        out.append((e, pac))
    return out


def texto_escritas(p):
    es = escritas_do_pattern(p)
    pacs = conferir_no_portao(es)
    # o pior caso (um pattern cheio de outra coisa) tambem tem que passar
    cheio = [ts.nota(1)] * 64 + [50] * 16 + [5] * 16 + [3, 0] + [3] * 16 + [campos.u32(-40)] * 16 + [0]
    conferir_no_portao(escritas_do_pattern(p, cheio, [1] * 248))
    r = p["ritmo"]
    linhas = [
        f"# {r['nome']}  ->  pattern {p['slot']} (x {p['x']}), kit {p['kit']['n']:03d} {p['kit']['nome']}",
        f"# {len(es)} escritas contra um pattern INIT presumido (o Play escreve so a diferenca;",
        "# o DIRECTION so entra se algum track nao estiver em FWD). Todas passaram no",
        "# portao (conexao_serial.conferir_pacote). Nada aqui foi mandado a maquina.",
        f"# tempo estimado do Play: ~{len(es) * ESPERA_ESCRITA:.0f} s de escrita (+ a foto e as leituras)",
        "#",
        "#    n  onde                                    valor                 | pacote (hex)",
    ]
    for i, (e, pac) in enumerate(pacs, 1):
        onde, val = descrever(*e)
        linhas.append(f"{i:6}  {onde:<40} {val:<21} | {ts.hexs(pac)}")
    return "\n".join(linhas) + "\n", len(es)


# ── as grades (imprimir; o fallback do TR-REC manual) ─────────
def _campos_do_item(item, tr):
    """Os rotulos curtos de um step: p50, ½, F, c1/2, +12, B, alt."""
    if not isinstance(item, dict):
        return []
    out = []
    if "prob" in item and item["prob"] != 100:
        out.append(f"p{item['prob']}")
    if "sub" in item and item["sub"] not in ("OFF", 0):
        out.append({"1/2": "½", "1/3": "⅓", "1/4": "¼", "Flam": "F"}.get(item["sub"], str(item["sub"])))
    if "cycle" in item and item["cycle"] not in ("1/1", 0):
        out.append(f"c{item['cycle']}")
    if item.get("start"):
        out.append(f"{item['start']:+d}")
    if item.get("layer") in ("A", "B"):
        out.append(item["layer"])
    if item.get("alt"):
        out.append("alt")
    return out


def _vel(item):
    return None if item is None else (item if isinstance(item, int) else item.get("vel", 80))


def _char(item):
    v = _vel(item)
    if v is None:
        return "."
    return "X" if v >= 110 else "x" if v >= 70 else "o" if v >= 40 else "g"


def lista_tr_rec(linha):
    """Os steps de uma linha no jeito do TR-REC: fortes, fracos, accent e os
    campos de cada step."""
    fortes = [s + 1 for s, it in enumerate(linha) if _char(it) in "Xx"]
    fracos = [s + 1 for s, it in enumerate(linha) if _char(it) in "og"]
    acc = [s + 1 for s, it in enumerate(linha) if _char(it) == "X"]
    extras = [f"{s + 1}:{','.join(_campos_do_item(it, 0))}" for s, it in enumerate(linha)
              if _campos_do_item(it, 0)]
    partes = []
    if fortes:
        partes.append("fortes " + " ".join(map(str, fortes)))
    if fracos:
        partes.append("fracos " + " ".join(map(str, fracos)))
    if acc:
        partes.append("ACCENT " + " ".join(map(str, acc)))
    if extras:
        partes.append("campos " + " ".join(extras))
    return " · ".join(partes)


CSS = """
:root { --tinta:#111; --papel:#fff; --linha:#bbb; --fraco:#888; --x:#111; --o:#666; --g:#aaa; }
* { box-sizing:border-box; }
body { font:14px/1.35 -apple-system, "Helvetica Neue", Arial, sans-serif; color:var(--tinta);
       background:var(--papel); margin:0 auto; max-width:1100px; padding:12px; }
h1 { font-size:22px; margin:6px 0; } h2 { font-size:19px; margin:4px 0 2px; }
h3 { font-size:15px; margin:12px 0 4px; }
.sub { color:#444; margin:0 0 6px; } .pg { page-break-after:always; break-after:page; padding-bottom:10px; }
.grade { border-collapse:collapse; width:100%; table-layout:fixed; margin:2px 0 4px; }
.grade th, .grade td { border:1px solid var(--linha); text-align:center; padding:2px 0;
                       font:600 15px/1.1 Menlo, Consolas, monospace; }
.grade th.tr { width:44px; text-align:left; padding-left:4px; }
.grade th { background:#eee; font-size:11px; }
.grade td.b4, .grade th.b4 { border-left:2px solid #333; }
.grade td.fora { background:#e4e4e4; }
.grade td small { display:block; font:500 9px/1.1 Menlo, monospace; color:#333; }
.X { color:#000; font-size:17px; } .x { color:#000; } .o { color:var(--o); } .g { color:var(--g); }
.lista { font:12px/1.3 Menlo, monospace; margin:0 0 6px 4px; color:#222; }
.legenda { font-size:12px; color:#333; border:1px solid #ccc; padding:6px 8px; margin:8px 0; }
table.t { border-collapse:collapse; width:100%; margin:4px 0 10px; }
table.t th, table.t td { border:1px solid #ccc; padding:3px 5px; text-align:left; vertical-align:top; font-size:13px; }
table.t th { background:#eee; }
.aviso { background:#fff3cd; border:1px solid #e0c060; padding:4px 8px; margin:6px 0; }
.mono { font-family:Menlo, monospace; }
@media (max-width:700px) {
  body { padding:6px; font-size:13px; }
  .grade th, .grade td { font-size:12px; } .grade td small { font-size:7px; }
  .grade th.tr { width:30px; }
}
@media print { body { max-width:none; padding:0; } .noprint { display:none; } }
"""


def _pagina(titulo, corpo):
    return (f"<!DOCTYPE html>\n<html lang=\"pt-BR\"><head><meta charset=\"utf-8\">"
            f"<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{html.escape(titulo)}</title><style>{CSS}</style></head>"
            f"<body>\n{corpo}\n</body></html>\n")


LEGENDA = ("X = 127 (no TR-REC: step com ACCENT) · x = normal (80) · o = fraco (50) · "
           "g = fantasma (30; no TR-REC é fraco) · campos: p50 = PROB 50% · ½ ⅓ ¼ = SUB · "
           "F = Flam · c1/2 = CYCLE · +12 = START · A/B = só aquele layer · cinza = depois do "
           "LAST do track (não toca) · Shuffle = o Play escreve no PTN SETTING")


def _info_extra(p):
    """O mundo e o shuffle, para o cabecalho da grade."""
    partes = []
    if p.get("mundo"):
        partes.append({"techno": "TECHNO", "synth": "SYNTHWAVE"}[p["mundo"]])
    if p.get("shuffle"):
        partes.append(f"Shuffle {p['shuffle']:+d}")
    return partes


def grade_html(p):
    r = p["ritmo"]
    last_trk = r.get("last_trk", {})
    partes = [f"<section class=\"pg\"><h2>{html.escape(p['slot'])} · {html.escape(p['nome'])} — "
              f"{html.escape(p['titulo'])}</h2>",
              f"<p class=\"sub\">{' · '.join(f'<b>{html.escape(t)}</b>' for t in _info_extra(p))}"
              + (" · " if _info_extra(p) else "")
              + f"{r['bpm']} BPM · {html.escape(p['tom'])} · kit "
              f"{p['kit']['n']:03d} {html.escape(p['kit']['nome'])} · Scale 16th · LAST 16"
              + (" · <b>LAST por track:</b> " + ", ".join(f"{t} {n}" for t, n in last_trk.items())
                 if last_trk else "") + " · chain A</p>"]
    for var, linhas in r["variacoes"].items():
        partes.append(f"<h3>{html.escape(var)}</h3><table class=\"grade\"><tr><th class=\"tr\"></th>"
                      + "".join(f"<th class=\"{'b4' if s % 4 == 0 else ''}\">{s + 1}</th>"
                                for s in range(16)) + "</tr>")
        listas = []
        for tr in ritmos.TRACKS:
            if tr not in linhas:
                continue
            linha = linhas[tr]
            lt = last_trk.get(tr, 16)
            cel = []
            for s, it in enumerate(linha):
                cls = ["b4"] if s % 4 == 0 else []
                if s >= lt:
                    cls.append("fora")
                c = _char(it)
                rot = _campos_do_item(it, 0)
                txt = "" if c == "." else f"<span class=\"{c}\">{c}</span>"
                if rot:
                    txt += f"<small>{html.escape(' '.join(rot))}</small>"
                cel.append(f"<td class=\"{' '.join(cls)}\">{txt}</td>")
            partes.append(f"<tr><th class=\"tr\">{tr}</th>{''.join(cel)}</tr>")
            listas.append(f"{tr:<3} {lista_tr_rec(linha)}")
        partes.append("</table><div class=\"lista\">" + "<br>".join(html.escape(l) for l in listas)
                      + "</div>")
    partes.append("</section>")
    return "\n".join(partes)


def grade_md(p):
    r = p["ritmo"]
    last_trk = r.get("last_trk", {})
    out = [f"## {p['slot']} · {p['nome']} — {p['titulo']}", "",
           "".join(f"**{t}** · " for t in _info_extra(p))
           + f"{r['bpm']} BPM · {p['tom']} · kit {p['kit']['n']:03d} {p['kit']['nome']} · Scale 16th · LAST 16"
           + (" · **LAST por track:** " + ", ".join(f"{t} {n}" for t, n in last_trk.items())
              if last_trk else "") + " · chain A", ""]
    for var, linhas in r["variacoes"].items():
        out += [f"**{var}**", "", "```", "    1    5    9    13"]
        listas = []
        for tr in ritmos.TRACKS:
            if tr in linhas:
                s = "".join(_char(it) for it in linhas[tr])
                out.append(f"{tr:<3} {s[0:4]} {s[4:8]} {s[8:12]} {s[12:16]}")
                listas.append(f"{tr:<3} {lista_tr_rec(linhas[tr])}")
        out += ["```", ""] + [f"- `{l}`" for l in listas] + [""]
    return "\n".join(out)


def gerar_grades(pats, meta):
    corpo = [f"<h1>{html.escape(meta.get('nome', 'Show'))} — grades da bateria</h1>",
             f"<p class=\"sub\">Projeto {meta.get('projeto')} · gerado de set/show.yaml pelo show.py "
             f"(não edite à mão)</p>",
             f"<div class=\"legenda\">{html.escape(LEGENDA)}</div>",
             "<div class=\"legenda\"><b>TR-REC manual (fallback):</b> pattern pelo slot; em cada "
             "variação e track, os <i>fortes</i> com o step key e os <i>fracos</i> com SHIFT + step "
             "(TR-REC Mode = Normal; Normal Velocity 80, Weak 50 no PROJECT). O ACCENT é a linha "
             "de accent do painel. PROB/SUB/CYCLE/START e o LAST por track: os campos de cada "
             "step (manual RM: TR-REC p.23, PROB e CYCLE p.24, FIRST/LAST p.20–21). O <b>Shuffle</b> do "
             "cabeçalho vai no PTN SETTING (p.26) nos dois pipelines: a serial não o escreve. "
             "Depois: WRITE.</div>"]
    corpo += [grade_html(p) for p in pats]
    md = [f"# {meta.get('nome', 'Show')} — grades da bateria", "",
          f"Projeto {meta.get('projeto')} · gerado de `set/show.yaml` pelo `show.py` (não edite à mão).",
          "", LEGENDA, ""] + [grade_md(p) for p in pats]
    return _pagina("Grades — " + meta.get("nome", "Show"), "\n".join(corpo)), "\n".join(md) + "\n"


# ── a folha do show ──────────────────────────────────────────
def _compassos(modo):
    if str(modo).startswith("LOOP "):
        return int(str(modo)[5:-1])
    return None


def _min(segundos):
    m, s = divmod(int(round(segundos)), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def plano_da_song(so):
    """-> (linhas de secao, total em s). Os LOOP contam compassos de 16 steps
    (16th: 4 tempos); o WAIT conta o alvo_min."""
    bpm = so["_pat"]["bpm"]
    bar = 240.0 / bpm
    linhas, total = [], 0.0
    for i, sec in enumerate(so["_secoes"], 1):
        c = _compassos(sec["modo"])
        if c is not None:
            dur = c * bar
            quanto = f"{c} comp. = {_min(dur)}"
        elif sec["modo"] == "WAIT":
            dur = 60.0 * sec.get("alvo_min", 0)
            quanto = (f"alvo {_min(dur)} (~{round(dur / bar)} comp.)" if dur else "aberto")
        else:
            dur, quanto = 0.0, "-"
        total += dur
        dica = (so.get("dicas") or {}).get(sec["var"], "")
        linhas.append((i, sec["var"], str(sec["modo"]), sec.get("papel", ""), quanto, dica))
    return linhas, total


AJUSTES_TR = [
    ("SYSTEM > MIDI", "Tx Edit Data = OFF (CC não mexe no Sub 37 nem no GM-800)"),
    ("SYSTEM > MIDI", "TX Note = OFF (no fim da montagem: o Controller precisa dele ON até lá)"),
    ("SYSTEM > MIDI", "USB MIDI Through = OFF · Soft Through = OFF"),
    ("SYSTEM > MIDI", "MIDI Out 1 = MIDI (Sub 37) · MIDI Out 2 = MIDI (o clock do GM-800)"),
    ("SYSTEM > MIDI", "Tx Program Change = ON só se o teste T3 passar (senão OFF)"),
    ("SYSTEM > GENERAL", "Auto Off = OFF"),
    ("MENU > SOUND (RM p.49)", "Ext In Mode = Mono · Mono1 Level (Sub 37) e Mono2 Level (GM-800) = o balanço do bloco 15h15"),
    ("PROJECT", "Tempo Sync / CLOCK SRC = INT · Tempo Source = Pattern · Kit Select = Pattern"),
    ("PROJECT", "Track Sync = o que o teste T2 escolher"),
    ("PROJECT", "Start Song = 1"),
    ("KIT > EXT IN (cada kit)", "SIDE CHAIN SOURCE = BD · SC DEPTH alto no 001 e no 012, leve no 057"),
    ("PTN SETTING (cada pattern)", "o Play escreve o kit, o KIT Ref SW = ON e o Shuffle; o WRITE vai pela serial (lote.py)"),
    ("Song (cada uma)", "SETTING: Tempo Source = PATTERN"),
    ("GM-800", "Sync Clock = MIDI(AUTO) · Rx Program Change OFF (ou canal 16) · EV-5 = volume"),
]

TRANSICOES_TXT = [
    ("Ponte de pad",
     "1) no último WAIT, com a TR tocando: a cena da PRÓXIMA song no GM-800 (se ela tiver uma) e o pad "
     "dela entra; Mono1 Level = 0 (o Sub 37 sai); HOLD do pad (CTL2); 2) STOP na TR; 3) SONG + step key "
     "da próxima (o BPM e o kit vêm com ela); 4) Sub 37: o preset novo, conferido no fone; 5) START no "
     "tempo do pad. Mono1 Level de volta quando o baixo entra (B). Se trocar de cena cortar o pad "
     "(conferir no bloco do GM-800), troque de cena antes do último WAIT."),
    ("Half-time",
     "No WAIT da saída, com a TR tocando: SONG + step key da próxima. Mesmo BPM e mesmo kit: a bateria "
     "cai para meio tempo (kick no 1, caixa no 9) sem stop."),
    ("Direta", "Techno → techno no mesmo kit: troca de song tocando, como o half-time."),
    ("Mute do Sub 37",
     "O fone do Sub 37 depende do MASTER VOLUME dele, então o mute para o público é na TR: GM-800 calado → "
     "abaixar o knob EXT IN; GM-800 tocando → Mono1 Level = 0."),
]

NOMES_TRANSICAO = {"inicio": "início", "pad": "ponte de pad", "half-time": "half-time", "direta": "direta"}
NOMES_MUNDO = {"techno": "techno", "synth": "synthwave", None: "—"}


def _cena_txt(cena):
    if not cena:
        return "—"
    return f"{cena['id']} " + " / ".join(f"{pa['tone']} {pa['nome']}" for pa in cena["partes"])


def gerar_folha(pats, songs, presets, meta, kits):
    tl, relogio, kit_antes = [], 0.0, None
    n_pontes = sum(1 for so in songs if so.get("transicao") == "pad")
    normais = [so["n"] for so in songs if not so.get("seguranca")]
    faixa = f"songs {normais[0]}–{normais[-1]}" if normais else "songs"
    seg = [so["n"] for so in songs if so.get("seguranca")]
    seg_txt = f" — a song {seg[0]} é a de segurança." if seg else "."
    for so in songs:
        linhas, total = plano_da_song(so)
        kit = so["_pat"]["kit_id"]
        troca = kit_antes is not None and kit != kit_antes and not so.get("seguranca")
        tl.append((so, linhas, total, relogio, troca))
        if not so.get("seguranca"):
            relogio += total
            kit_antes = kit
    cols = ["#", "song", "mundo", "entra por", "início", "dura", "BPM", "tom", "pattern", "kit",
            "Sub 37", "GM-800"]
    md = [f"# {meta.get('nome', 'Show')} — folha do show", "",
          f"Projeto {meta.get('projeto')} · gerado de `set/show.yaml` (não edite à mão). Tempos dos "
          f"WAIT = alvo; os LOOP são exatos; as {n_pontes} pontes de pad (~30–60 s cada) não estão contadas.", "",
          "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    corpo = [f"<h1>{html.escape(meta.get('nome', 'Show'))} — folha do show</h1>",
             f"<p class=\"sub\">Projeto {meta.get('projeto')} · tempos dos WAIT = alvo; os LOOP são "
             f"exatos; as {n_pontes} pontes de pad (~30–60 s cada) não estão contadas · gerado de set/show.yaml</p>",
             "<table class=\"t\"><tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in cols) + "</tr>"]
    for so, _l, total, ini, troca in tl:
        pat = so["_pat"]
        tom = so.get("tom", pat["tom"])
        sub = " / ".join(f"{pid} {presets[pid]['nome']}" for pid in so.get("sub37") or [])
        kit = f"{pat['kit']['n']:03d} {pat['kit']['nome']}" + (" ⚠ TROCA" if troca else "")
        inicio = "—" if so.get("seguranca") else _min(ini)
        entra = "—" if so.get("seguranca") else NOMES_TRANSICAO[so["transicao"]]
        cel = [str(so["n"]), so["nome"], NOMES_MUNDO[pat["mundo"]], entra, inicio, _min(total),
               str(pat["bpm"]), tom, pat["slot"], kit, sub, _cena_txt(so["_cena"])]
        md.append("| " + " | ".join(cel) + " |")
        corpo.append("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in cel) + "</tr>")
    corpo.append("</table>")
    md += ["", f"**Total planejado ({faixa}): {_min(relogio)}**{seg_txt}", ""]
    corpo.append(f"<p><b>Total planejado ({faixa}): {_min(relogio)}</b>{html.escape(seg_txt)}</p>")
    trocas = [so["n"] for so, *_r, troca in tl if troca]
    aviso = (f"Trocas de kit (cortam o som de todas as fontes, RM p.16): na entrada das songs "
             f"{', '.join(map(str, trocas))}, todas numa ponte de pad. O EXT IN leva o Sub 37 E o "
             "GM-800: conferir no teste T5 se o corte pega o EXT IN. Se pegar, a ponte tem um buraco "
             "na troca: troque de song em silêncio e recomece com o pad sozinho.")
    md += [f"> ⚠ {aviso}", ""]
    corpo.append(f"<div class=\"aviso\">⚠ {html.escape(aviso)}</div>")
    plano_b = ("Se trocar de song tocando parar a máquina (teste T4): tocar em MODO PATTERN. "
               "Pattern = a coluna 'pattern'; variações à mão na ordem das seções; os LOOP viram "
               "contagem de compassos; o half-time e as diretas viram troca de pattern tocando.")
    md += [f"> Plano B: {plano_b}", ""]
    corpo.append(f"<div class=\"aviso\">Plano B: {html.escape(plano_b)}</div>")
    md += ["## As transições e o mute", "", "| o quê | como |", "|---|---|"]
    md += [f"| {a} | {b} |" for a, b in TRANSICOES_TXT]
    md.append("")
    corpo.append("<h2>As transições e o mute</h2><table class=\"t\">"
                 + "".join(f"<tr><td><b>{html.escape(a)}</b></td><td>{html.escape(b)}</td></tr>"
                           for a, b in TRANSICOES_TXT) + "</table>")
    for so, linhas, total, ini, troca in tl:
        pat = so["_pat"]
        cab = (f"Song {so['n']} — {so['nome']}")
        info = (f"{NOMES_MUNDO[pat['mundo']]} · {pat['bpm']} BPM · {so.get('tom', pat['tom'])} · "
                f"pattern {pat['slot']} ({pat['nome']}) · kit {pat['kit']['n']:03d} {pat['kit']['nome']}"
                + (f" · Shuffle {pat['shuffle']:+d}" if pat.get("shuffle") else "")
                + " · Sub 37: " + ", ".join(so.get("sub37") or [])
                + f" · GM-800: {_cena_txt(so['_cena'])}"
                + ("" if so.get("seguranca") else f" · entra por: {NOMES_TRANSICAO[so['transicao']]}")
                + f" · ~{_min(total)}")
        md += [f"## {cab}", "", info + ("  ⚠ **TROCA DE KIT na entrada**" if troca else ""), "",
               "| # | var | modo | papel | quanto | o que fazer |", "|---|---|---|---|---|---|"]
        md += [f"| {i} | {v} | {m} | {pa} | {q} | {d} |" for i, v, m, pa, q, d in linhas]
        md.append("")
        corpo.append(f"<section class=\"pg\"><h2>{html.escape(cab)}</h2><p class=\"sub\">"
                     f"{html.escape(info)}</p>"
                     + ("<div class=\"aviso\">⚠ TROCA DE KIT na entrada desta song</div>" if troca else "")
                     + "<table class=\"t\"><tr><th>#</th><th>var</th><th>modo</th><th>papel</th>"
                       "<th>quanto</th><th>o que fazer</th></tr>"
                     + "".join(f"<tr><td>{i}</td><td>{html.escape(v)}</td><td>{html.escape(m)}</td>"
                               f"<td>{html.escape(pa)}</td><td>{html.escape(q)}</td>"
                               f"<td>{html.escape(d)}</td></tr>" for i, v, m, pa, q, d in linhas)
                     + "</table></section>")
    ext = meta.get("ext_in") or {}
    setup = [f"EXT IN em {ext.get('modo', 'Mono')}: {ext.get('mono1', '')} · {ext.get('mono2', '')} · "
             f"Mono1 Level {ext.get('mono1_level', '?')}% · Mono2 Level {ext.get('mono2_level', '?')}% "
             "(ponto de partida)"] + list(meta.get("midi") or [])
    md += ["## O setup", ""] + [f"- {l}" for l in setup] + [""]
    corpo.append("<section><h2>O setup</h2><ul>" + "".join(f"<li>{html.escape(l)}</li>" for l in setup)
                 + "</ul>")
    md += ["## Ajustes da TR-1000 para o show", "", "| onde | o quê |", "|---|---|"]
    md += [f"| {a} | {b} |" for a, b in AJUSTES_TR]
    corpo.append("<h2>Ajustes da TR-1000 para o show</h2><table class=\"t\">"
                 + "".join(f"<tr><td>{html.escape(a)}</td><td>{html.escape(b)}</td></tr>"
                           for a, b in AJUSTES_TR) + "</table>")
    md += ["", "## Os kits", ""]
    corpo.append("<h2>Os kits</h2>")
    for kid, k in kits.items():
        trocas_k = "; ".join(f"{tr} → {t['inst']} (prio {t.get('prioridade', 2)})"
                             for tr, t in (k.get("trocas") or {}).items())
        md.append(f"- **{kid} = kit {k['n']:03d} {k['nome']}** — {k.get('papel', '')}. "
                  f"Trocas de INST: {trocas_k or 'nenhuma'}.")
        corpo.append(f"<p><b>{kid} = kit {k['n']:03d} {html.escape(k['nome'])}</b> — "
                     f"{html.escape(k.get('papel', ''))}. Trocas de INST: {html.escape(trocas_k or 'nenhuma')}.</p>")
    corpo.append("</section>")
    return _pagina("Folha — " + meta.get("nome", "Show"), "\n".join(corpo)), "\n".join(md) + "\n"


def gerar_sub37_md(presets, meta):
    out = [f"# {meta.get('nome', 'Show')} — os presets do Sub 37", "",
           "Gerado de `set/show.yaml`. Banco 16 = prioridade 1 (song n → preset 16-n); banco 15 = "
           "os alternativos (prioridade 2). Notas com C4 = 60 = Dó central. Patch = ponto de "
           "partida, ajustar de ouvido. Entrada: `python3 show.py sub37 --preset 16-01` "
           "(DOMINGO.md, bloco das 13h30).", ""]
    for pid in sorted(presets, key=lambda p: (presets[p].get("prioridade", 9), -int(p.split("-")[0]),
                                              int(p.split("-")[1]))):
        s = presets[pid]
        passos = s["_passos"]
        n_rest = sum(1 for p in passos if p[0] == "rest")
        n_tie = sum(1 for p in passos if p[0] == "tie")
        toks = [p[2] if p[0] == "nota" else ("." if p[0] == "rest" else "~") for p in passos]
        linhas_passos = []
        for i in range(0, len(toks), 16):
            linhas_passos.append(f"{i + 1:>3}: " + " ".join(f"{t:<3}" for t in toks[i:i + 16]))
        out += [f"## {pid} · {s['nome']} (song {s['song']}, prioridade {s.get('prioridade')})", "",
                f"rate {s['rate']} · {len(passos)} passos · {n_rest} rest(s) · {n_tie} tie(s)", "",
                "```"] + linhas_passos + ["```", ""]
        for k in ("osc1", "osc2", "mixer", "filtro", "env_filtro", "env_amp", "glide", "lfo"):
            if k in (s.get("patch") or {}):
                out.append(f"- **{k}**: {s['patch'][k]}")
        if s.get("obs"):
            out.append(f"- *{s['obs']}*")
        out.append("")
    return "\n".join(out) + "\n"


# ── a ficha das cenas do GM-800 (montar a mao) ────────────────
MONTAR_CENA = [
    "Escolha uma cena LIVRE do bloco do show (anote o número na ficha).",
    "Parte 1 = o tone do pad, pelo número da Sound List (confira o nome na tela).",
    "Parte 2 (se houver) = o tone do lead; nível dela uns 3 dB acima do pad.",
    "CTL1 = liga/desliga a parte 2 · CTL2 = o da ficha (HOLD do pad ou o delay) · EXP (EV-5) = volume.",
    "Reverb e delay da ficha; o delay com sync (Sync Clock = MIDI(AUTO) segue a TR).",
    "Nome da cena = o da ficha; salve (WRITE) na cena livre.",
]


def gerar_gm800(cenas, songs, meta, geral):
    """A ficha das cenas: uma pagina por cena. Os nomes dos menus do GM-800 nao
    foram conferidos (o manual dele nao esta em manuals/)."""
    por_cena = {}
    for so in songs:
        if so.get("_cena"):
            por_cena.setdefault(so["_cena"]["id"], []).append(so)
    titulo = f"{meta.get('nome', 'Show')} — cenas do GM-800"
    aviso = ("Os números dos tones são os sugeridos da Sound List oficial e NÃO foram conferidos aqui "
             "(o PDF não está no projeto): confira cada um na tela do GM-800 antes de salvar. Os "
             "nomes dos menus do GM-800 também não foram conferidos.")
    md = [f"# {titulo}", "", "Gerado de `set/show.yaml` (não edite à mão). Nada daqui vai ao GM-800 "
          "por software: as cenas são montadas à mão.", "", f"> ⚠ {aviso}", ""]
    corpo = [f"<h1>{html.escape(titulo)}</h1>",
             "<p class=\"sub\">gerado de set/show.yaml · montar à mão: nada vai ao GM-800 por software</p>",
             f"<div class=\"aviso\">⚠ {html.escape(aviso)}</div>"]
    gerais = [(k, geral[k]) for k in ("midi", "pc", "exp", "nivel", "backup") if geral.get(k)]
    md += ["## Antes das cenas", "", "| | |", "|---|---|"] + [f"| {k} | {v} |" for k, v in gerais] + [""]
    corpo.append("<h2>Antes das cenas</h2><table class=\"t\">"
                 + "".join(f"<tr><td><b>{html.escape(k)}</b></td><td>{html.escape(v)}</td></tr>"
                           for k, v in gerais) + "</table>")
    md += ["## Como montar uma cena", ""] + [f"{i}. {t}" for i, t in enumerate(MONTAR_CENA, 1)] + [""]
    corpo.append("<h2>Como montar uma cena</h2><ol>"
                 + "".join(f"<li>{html.escape(t)}</li>" for t in MONTAR_CENA) + "</ol>")
    resumo = [(c["id"], c["nome"], ", ".join(str(n) for n in c["songs"]),
               _cena_txt(c).split(" ", 1)[1]) for c in cenas.values()]
    md += ["## As cenas", "", "| cena | nome | song(s) | tones |", "|---|---|---|---|"]
    md += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in resumo] + [""]
    corpo.append("<h2>As cenas</h2><table class=\"t\"><tr><th>cena</th><th>nome</th><th>song(s)</th>"
                 "<th>tones</th></tr>" + "".join(f"<tr><td>{html.escape(a)}</td><td>{html.escape(b)}</td>"
                                                 f"<td>{html.escape(c)}</td><td>{html.escape(d)}</td></tr>"
                                                 for a, b, c, d in resumo) + "</table>")
    for cid, c in cenas.items():
        tem_lead = any(pa["papel"] == "lead" for pa in c["partes"])
        usos = por_cena.get(cid, [])
        onde = "; ".join(f"song {so['n']} {so['nome']} ({so['_pat']['bpm']} BPM)" for so in usos)
        ctl = [("CTL1", "liga/desliga a parte 2 (lead)" if tem_lead else "livre (cena sem lead)"),
               ("CTL2", c.get("ctl2", "HOLD do pad")), ("EXP (EV-5)", "volume (todas as partes)"),
               ("reverb", c.get("reverb", "")), ("delay", c.get("delay", "")),
               ("acordes", c.get("acordes", ""))]
        if c.get("obs"):
            ctl.append(("obs", c["obs"]))
        cab = f"{cid} · {c['nome']} — {c.get('tom', '')}"
        md += [f"## {cab}", "", f"Toca em: {onde or '—'}", "",
               "| parte | papel | tone nº | nome | alternativa | conferido |", "|---|---|---|---|---|---|"]
        md += [f"| {i} | {pa['papel']} | {pa['tone']} | {pa['nome']} | {pa.get('alt', '')} | ☐ |"
               for i, pa in enumerate(c["partes"], 1)]
        md += ["", "| | |", "|---|---|"] + [f"| {k} | {v} |" for k, v in ctl] + [""]
        corpo.append(f"<section class=\"pg\"><h2>{html.escape(cab)}</h2>"
                     f"<p class=\"sub\">Toca em: {html.escape(onde or '—')}</p>"
                     "<table class=\"t\"><tr><th>parte</th><th>papel</th><th>tone nº</th><th>nome</th>"
                     "<th>alternativa</th><th>conferido</th></tr>"
                     + "".join(f"<tr><td>{i}</td><td>{html.escape(pa['papel'])}</td>"
                               f"<td class=\"mono\">{pa['tone']}</td><td>{html.escape(pa['nome'])}</td>"
                               f"<td>{html.escape(pa.get('alt', ''))}</td><td>☐</td></tr>"
                               for i, pa in enumerate(c["partes"], 1))
                     + "</table><table class=\"t\">"
                     + "".join(f"<tr><td><b>{html.escape(k)}</b></td><td>{html.escape(v)}</td></tr>"
                               for k, v in ctl)
                     + "</table></section>")
    return _pagina(titulo, "\n".join(corpo)), "\n".join(md) + "\n"


# ── a entrada de passos do Sub 37 ─────────────────────────────
def acoes_sub37(s):
    """A lista do que fazer, em ordem: ('nota', midi, nome) ou ('botao', texto)."""
    out = []
    for i, p in enumerate(s["_passos"], 1):
        if p[0] == "nota":
            out.append(("nota", i, p[1], p[2]))
        elif p[0] == "rest":
            out.append(("botao", i, "ON/REST", "rest"))
        else:
            out.append(("botao", i, "LATCH/TIE", "tie"))
    return out


def entrar_sub37(s, canal, porta=None, dry=False, entrada=input, dormir=time.sleep, log=print):
    """Grava um preset por step record. Com dry, so imprime. `porta` = a
    SaidaMIDI aberta (send_bytes)."""
    acoes = acoes_sub37(s)
    log(f"\n=== {s['preset']} · {s['nome']} (song {s['song']}) — {len(acoes)} passos, rate {s['rate']} ===")
    log("No Sub 37: chame o preset de partida (ou o 16-x atual), ARP/SEQ em SEQ, "
        f"RATE {s['rate']}, PATTERN = REC.")
    if not dry:
        entrada("Pronto para gravar? Enter (Ctrl+C para sair) ")
    on, off = 0x90 | (canal - 1), 0x80 | (canal - 1)
    for tipo, i, a, b in acoes:
        if tipo == "nota":
            log(f"  passo {i:2}: nota {b} ({a})")
            if not dry:
                porta.send_bytes([on, a, 100])
                dormir(0.08)
                porta.send_bytes([off, a, 0])
                dormir(0.12)
        else:
            log(f"  passo {i:2}: {b.upper()} — aperte {a} no Sub 37")
            if not dry:
                entrada(f"  passo {i}: aperte {a} e depois Enter ")
    log(f"Fim. Saia do REC, toque e confira; SAVE no {s['preset']} (banco {s['preset'].split('-')[0]}, "
        f"preset {s['preset'].split('-')[1]}).")
    if not dry:
        entrada(f"Salvou o {s['preset']}? Enter para seguir ")


def abrir_sub37(trecho, indice=None):
    import portas                               # rtmidi so aqui: o dry-run nao precisa
    if indice is not None:
        nomes = dict(portas.listar_portas(entradas=False))
        if indice not in nomes:
            raise ErroShow(f"nao ha saida MIDI no indice {indice}: {nomes}")
        return portas.SaidaMIDI(indice, nomes[indice])
    achadas = portas.achar_portas(trecho, entradas=False)
    if len(achadas) != 1:
        todas = portas.listar_portas(entradas=False)
        raise ErroShow(f"esperava UMA saida com {trecho!r}, achei {achadas or 'nenhuma'}. "
                       f"As saidas: {todas}. Use --porta TRECHO ou --indice N.")
    return portas.SaidaMIDI(*achadas[0])


# ── o backup do Sub 37 (bulk dump por SysEx) ──────────────────
DIR_BACKUP = os.path.join(AQUI, "set", "backup")       # fora do git (.gitignore)


def quadros_sysex(dados):
    """Os F0..F7 de um .syx, inteiros. ErroShow se sobra byte fora de quadro."""
    out, i = [], 0
    while i < len(dados):
        if dados[i] != 0xF0:
            raise ErroShow(f"byte {dados[i]:02X} fora de SysEx na posicao {i}")
        fim = dados.find(0xF7, i)
        if fim < 0:
            raise ErroShow(f"SysEx sem F7 a partir da posicao {i}")
        out.append(bytes(dados[i:fim + 1]))
        i = fim + 1
    return out


def dump_sub37(trecho, caminho, segundos=90.0, silencio=4.0, indice=None, log=print):
    """Escuta a entrada do Sub 37 e grava todo SysEx que chegar. Para depois de
    `silencio` s sem nada (ja tendo chegado algo) ou de `segundos` no total.
    So escuta: nao manda nenhum byte."""
    import rtmidi
    import portas
    if indice is None:
        achadas = portas.achar_portas(trecho, entradas=True)
        if len(achadas) != 1:
            raise ErroShow(f"esperava UMA entrada com {trecho!r}, achei {achadas or 'nenhuma'}; "
                           f"as entradas: {portas.listar_portas(True)}. Use --porta ou --indice.")
        indice, nome = achadas[0]
    else:
        nome = dict(portas.listar_portas(True)).get(indice, "?")
    rt = rtmidi.MidiIn()
    rt.ignore_types(sysex=False, timing=True, active_sense=True)
    rt.open_port(indice)
    log(f"escutando {nome} (indice {indice}). Mande o dump no Sub 37 agora (manual do Sub 37, "
        f"menu GLOBAL, SysEx/Dump). Ate {segundos:.0f} s; para com {silencio:.0f} s de silencio.")
    quadros, ini, ultimo = [], time.time(), None
    try:
        while time.time() - ini < segundos:
            m = rt.get_message()
            if m is None:
                if ultimo is not None and time.time() - ultimo > silencio:
                    break
                time.sleep(0.005)
                continue
            msg = m[0]
            if msg and msg[0] == 0xF0:
                quadros.append(bytes(msg))
                ultimo = time.time()
                if len(quadros) % 16 == 0:
                    log(f"  {len(quadros)} mensagens SysEx...")
    finally:
        rt.close_port()
        rt.delete()
    if not quadros:
        raise ErroShow("nenhum SysEx chegou - o dump saiu? a porta e a do Sub 37?")
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "xb") as f:                 # "x": nunca grava por cima de um backup
        for q in quadros:
            f.write(q)
    log(f"gravado {os.path.relpath(caminho, AQUI)}: {len(quadros)} mensagens, "
        f"{sum(map(len, quadros))} bytes")
    return quadros


def restaurar_sub37(caminho, porta=None, sim=False, pausa=0.1, dormir=time.sleep, log=print):
    """Manda de volta ao Sub 37 cada SysEx de um backup (`sub37-dump`). Sem
    sim, so lista. SOBRESCREVE os presets que o arquivo tiver."""
    with open(caminho, "rb") as f:
        quadros = quadros_sysex(f.read())
    log(f"{os.path.relpath(caminho, AQUI)}: {len(quadros)} mensagens SysEx, "
        f"{sum(map(len, quadros))} bytes")
    if not sim:
        log("(sem --sim: nada mandado. Com --sim, os presets do arquivo SOBRESCREVEM os do Sub 37.)")
        return 0
    for i, q in enumerate(quadros, 1):
        porta.send_bytes(q)
        dormir(pausa)
        if i % 16 == 0:
            log(f"  {i}/{len(quadros)}")
    log("pronto: confira dois presets no Sub 37")
    return len(quadros)


# ── escrever os arquivos ──────────────────────────────────────
def _gravar(caminho, texto, dry, log=print):
    rel = os.path.relpath(caminho, AQUI)
    if dry:
        log(f"  (dry-run) {rel}  {len(texto.encode('utf-8'))} bytes")
        return
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto)
    log(f"  {rel}  {len(texto.encode('utf-8'))} bytes")


def json_ritmos(pats):
    dados = {"gerado_por": "show.py ritmos — NAO EDITE: mude o set/show.yaml",
             "fonte": "set/show.yaml",
             "ritmos": [p["ritmo"] for p in pats]}
    return json.dumps(dados, ensure_ascii=False, indent=1) + "\n"


def cmd_ritmos(show, dry, log=print):
    pats = compilar(show)
    _gravar(ritmos.SHOW_JSON, json_ritmos(pats), dry, log)
    return pats


def cmd_grades(show, dry, log=print):
    pats = compilar(show)
    h, m = gerar_grades(pats, show.get("show") or {})
    _gravar(os.path.join(SAIDA, "grades.html"), h, dry, log)
    _gravar(os.path.join(SAIDA, "grades.md"), m, dry, log)


def cmd_escritas(show, dry, log=print):
    pats = compilar(show)
    resumo = ["# Escritas que o Play faria, por pattern (contra um pattern INIT presumido)",
              "# todas conferidas no portao: nenhuma recusada", ""]
    total = 0
    for p in pats:
        txt, n = texto_escritas(p)
        total += n
        _gravar(os.path.join(SAIDA, "escritas", f"{p['slot']}-{p['nome']}.txt"), txt, dry, log)
        resumo.append(f"{p['slot']}  {p['nome']:<6} {n:5} escritas  ~{n * ESPERA_ESCRITA:4.0f} s")
    resumo += ["", f"total {total} escritas, ~{total * ESPERA_ESCRITA:.0f} s de escrita pura"]
    _gravar(os.path.join(SAIDA, "escritas", "RESUMO.txt"), "\n".join(resumo) + "\n", dry, log)
    return total


def cmd_folha(show, dry, log=print):
    pats, songs, presets = validar_tudo(show)
    meta = show.get("show") or {}
    h, m = gerar_folha(pats, songs, presets, meta, show.get("kits") or {})
    _gravar(os.path.join(SAIDA, "folha.html"), h, dry, log)
    _gravar(os.path.join(SAIDA, "folha.md"), m, dry, log)
    _gravar(os.path.join(SAIDA, "sub37.md"), gerar_sub37_md(presets, meta), dry, log)


def cmd_gm800(show, dry, log=print):
    _pats, songs, _presets = validar_tudo(show)
    h, m = gerar_gm800(cenas_gm800(show), songs, show.get("show") or {},
                       (show.get("gm800") or {}).get("geral") or {})
    _gravar(os.path.join(SAIDA, "gm800.html"), h, dry, log)
    _gravar(os.path.join(SAIDA, "gm800.md"), m, dry, log)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("comando", choices=("validar", "tudo", "ritmos", "grades", "escritas",
                                        "folha", "gm800", "sub37", "sub37-dump", "sub37-restaurar"))
    ap.add_argument("arquivo", nargs="?", help="sub37-restaurar: o .syx do backup")
    ap.add_argument("--dry-run", action="store_true", help="nao grava arquivo nem manda MIDI")
    ap.add_argument("--fonte", default=FONTE)
    ap.add_argument("--preset", help="sub37: o preset (ex. 16-01)")
    ap.add_argument("--song", type=int, help="sub37: os presets dessa song")
    ap.add_argument("--todos", action="store_true", help="sub37: todos, por prioridade")
    ap.add_argument("--prioridade", type=int, help="sub37 --todos: so essa prioridade")
    ap.add_argument("--porta", help="sub37: trecho do nome da saida MIDI")
    ap.add_argument("--indice", type=int, help="sub37: indice rtmidi da saida (se o nome repete)")
    ap.add_argument("--saida", help="sub37-dump: o arquivo .syx (padrao set/backup/sub37-<hora>.syx)")
    ap.add_argument("--segundos", type=float, default=90.0, help="sub37-dump: espera maxima")
    ap.add_argument("--sim", action="store_true", help="sub37-restaurar: manda de verdade")
    a = ap.parse_args(argv)
    try:
        if a.comando == "sub37-dump":
            caminho = a.saida or os.path.join(DIR_BACKUP, time.strftime("sub37-%Y-%m-%d-%H%M%S.syx"))
            dump_sub37(a.porta or "Sub 37", caminho, a.segundos, indice=a.indice)
            return 0
        if a.comando == "sub37-restaurar":
            if not a.arquivo:
                raise ErroShow("sub37-restaurar: diga o arquivo .syx")
            porta = abrir_sub37(a.porta or "Sub 37", a.indice) if a.sim else None
            try:
                restaurar_sub37(a.arquivo, porta, a.sim)
            finally:
                if porta is not None:
                    porta.close()
            return 0
        show = carregar(a.fonte)
        if a.comando == "validar":
            pats, songs, presets = validar_tudo(show)
            print(f"ok: {len(pats)} patterns, {len(songs)} songs, {len(presets)} presets do Sub 37, "
                  f"{len(cenas_gm800(show))} cenas do GM-800")
            for p in pats:
                print(f"  {p['slot']}  {p['nome']:<6} {NOMES_MUNDO[p['mundo']]:<9} {p['ritmo']['bpm']:>5} BPM"
                      f"  kit {p['kit']['n']:03d}"
                      + (f"  shuffle {p['shuffle']:+d}" if p["shuffle"] else "")
                      + f"  {', '.join(p['ritmo']['variacoes'])}")
            return 0
        if a.comando in ("ritmos", "tudo"):
            cmd_ritmos(show, a.dry_run)
        if a.comando in ("grades", "tudo"):
            cmd_grades(show, a.dry_run)
        if a.comando in ("escritas", "tudo"):
            cmd_escritas(show, a.dry_run)
        if a.comando in ("folha", "tudo"):
            cmd_folha(show, a.dry_run)
        if a.comando in ("gm800", "tudo"):
            cmd_gm800(show, a.dry_run)
        if a.comando == "sub37":
            _pats, _songs, presets = validar_tudo(show)
            meta = show.get("show") or {}
            if a.preset:
                if a.preset not in presets:
                    raise ErroShow(f"preset {a.preset} nao existe ({', '.join(sorted(presets))})")
                fila = [presets[a.preset]]
            elif a.song:
                fila = [s for s in presets.values() if s["song"] == a.song]
            elif a.todos:
                fila = sorted((s for s in presets.values()
                               if a.prioridade is None or s.get("prioridade") == a.prioridade),
                              key=lambda s: (s.get("prioridade", 9), -int(s["preset"].split("-")[0]),
                                             int(s["preset"].split("-")[1])))
            else:
                raise ErroShow("sub37: diga --preset, --song ou --todos")
            if not fila:
                raise ErroShow("nenhum preset para essa escolha")
            porta = None
            if not a.dry_run:
                porta = abrir_sub37(a.porta or meta.get("sub37_porta", "Sub 37"), a.indice)
                print(f"saida MIDI: {porta.name} (indice {porta.idx}), canal {meta.get('sub37_canal', 1)}")
            try:
                for s in fila:
                    entrar_sub37(s, meta.get("sub37_canal", 1), porta, a.dry_run)
            finally:
                if porta is not None:
                    porta.close()
        return 0
    except ErroShow as e:
        print(f"(!) {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\ninterrompido", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
