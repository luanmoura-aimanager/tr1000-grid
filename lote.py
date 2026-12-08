#!/usr/bin/env python3
"""
lote.py - grava patterns em lote pelo Controller ligado (ON), sem painel

    python3 lote.py show [--dry-run]          # o show (set/gerado/ritmos_show.json)
    python3 lote.py biblioteca [--dry-run]    # os ritmos da aba Ritmos, de 2-01 em diante
    python3 lote.py slot 2-05 [--dry-run]     # so um slot do plano

Para cada slot, pelas mesmas acoes da tela (servidor.py /acao, com o token):
PTN (Program Change) -> Play (bateria, chain, tempo, kit do pattern, KIT Ref,
shuffle e, se for o caso, o mix) -> o nome -> a KNOB ASSIGN do kit (uma vez por
kit no lote) -> o WRITE (OVERWRITE pattern + kit, liberado pelo Luan em
07/12/2026). Toda escrita passa pelo portao do Controller (conexao_serial).

O mix escrito num kit vale para todo pattern que usa aquele kit: na biblioteca
o mix so e escrito nos kits que o show nao usa. Para no primeiro erro.

So com o Luan pedindo: o lote escreve e grava na memoria da maquina.
"""
import http.client, json, re, sys, time, unicodedata

import ritmos

HOST, PORTA = "127.0.0.1", 8734
ORIGEM = f"http://{HOST}:{PORTA}"
PRIMEIRO_SLOT_BIBLIOTECA = 16                 # 2-01
PALAVRAS_SOLTAS = {"de", "do", "da", "dos", "das", "em", "e", "o", "a", "com", "/", "-", "&", "+"}
# os nomes do show que o Luan aprovou (07/12/2026)
NOMES_SHOW = {"show_s1": "S1 Chillwave", "show_t1": "T1 Dub Techno", "show_t3": "T3 Hipnotico",
              "show_s3": "S3 Darksynth", "show_t5": "T5 Trance", "show_s5": "S5 Outrun",
              "show_teste": "TESTE BD"}


class ErroLote(Exception):
    pass


def slot_de(x):
    return f"{x // 16 + 1}-{x % 16 + 1:02d}"


def x_de(slot):
    m = re.fullmatch(r"([1-8])-(\d\d)", slot)
    if not m or not 1 <= int(m.group(2)) <= 16:
        raise ErroLote(f"slot {slot!r}: use 1-01 .. 8-16")
    return (int(m.group(1)) - 1) * 16 + int(m.group(2)) - 1


def nome_curto(texto, limite=16):
    """ASCII imprimivel, sem parenteses, cortado numa palavra (o nome do pattern)."""
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    t = re.sub(r"[()\[\],;:]", " ", t)
    t = re.sub(r"^\d-\d\d\s*[·.]?\s*", "", t)          # o "1-01 · " do show
    t = t.replace("·", " ")
    palavras, out = t.split(), []
    for p in palavras:
        if len(" ".join(out + [p])) > limite:
            break
        out.append(p)
    while len(out) > 1 and out[-1].lower() in PALAVRAS_SOLTAS:
        out.pop()
    return (" ".join(out) or t[:limite]).strip()[:limite]


def plano(qual):
    """-> [(x, ritmo, kit_n, nome, com_mix)]"""
    show = [r for r in ritmos.RITMOS if r["estilo"] == "SHOW"]
    kits_do_show = {ritmos.KIT_POR_NOME[r["kit"]] for r in show}
    if qual == "show":
        out = []
        for r in show:
            m = re.match(r"(\d-\d\d)", r["nome"])
            if not m:
                raise ErroLote(f"{r['id']}: sem slot no nome")
            out.append((x_de(m.group(1)), r, ritmos.KIT_POR_NOME[r["kit"]],
                        NOMES_SHOW.get(r["id"]) or nome_curto(r["nome"]), True))
        return out
    if qual == "biblioteca":
        out, x = [], PRIMEIRO_SLOT_BIBLIOTECA
        for r in ritmos.RITMOS:
            if r["estilo"] == "SHOW":
                continue
            if x > 127:
                raise ErroLote("a biblioteca nao cabe de 2-01 a 8-16")
            k = ritmos.KIT_POR_NOME[r["kit"]]
            out.append((x, r, k, nome_curto(r["nome"]), k not in kits_do_show))
            x += 1
        return out
    raise ErroLote(f"plano {qual!r} desconhecido")


class Controller:
    """As acoes da tela pelo HTTP local, com o cookie e o token da pagina."""

    def __init__(self):
        _s, ck, _b = self._req("GET", "/")
        if not ck:
            raise ErroLote("o Controller nao deu cookie (esta rodando em 127.0.0.1:8734?)")
        tok = json.loads(self._req("GET", "/token", cab={"Cookie": ck.split(";")[0]})[2])
        self.cab = {"X-TR1000-Token": tok["token"]}

    def _req(self, metodo, rota, corpo=None, cab=None):
        c = http.client.HTTPConnection(HOST, PORTA, timeout=10)
        h = {"Host": f"{HOST}:{PORTA}", "Origin": ORIGEM}
        h.update(cab or {})
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo).encode()
            h["Content-Type"] = "application/json"
        c.request(metodo, rota, body=dados, headers=h)
        r = c.getresponse()
        return r.status, r.getheader("Set-Cookie"), r.read()

    def estado(self):
        return json.loads(self._req("GET", "/estado")[2])

    def acao(self, nome, **arg):
        st, _c, b = self._req("POST", "/acao", dict(arg, acao=nome), self.cab)
        if st != 200:
            raise ErroLote(f"{nome}: {st} {b.decode(errors='replace')}")

    def esperar_log(self, antes, padrao, prazo, ruim=r"\(!\)"):
        """Espera uma linha NOVA no log que case com `padrao`."""
        fim = time.time() + prazo
        while time.time() < fim:
            time.sleep(0.25)
            novas = [l for l in self.estado().get("log") or [] if l not in antes]
            for l in novas:
                if re.search(padrao, l):
                    return l
            erros = [l for l in novas if re.search(ruim, l) and "fase pelas notas" not in l]
            if erros:
                raise ErroLote(erros[-1])
        raise ErroLote(f"sem '{padrao}' no log em {prazo:.0f} s")


def gravar(ctl, x, r, kit_n, nome, com_mix, kits_feitos, log=print):
    slot = slot_de(x)
    e = ctl.estado()
    if not e.get("ligado"):
        raise ErroLote("o Controller nao esta em ON")
    if e.get("x_pattern") != x:
        ctl.acao("ptn", x=x)
        for _ in range(80):
            time.sleep(0.25)
            if ctl.estado().get("x_pattern") == x:
                break
        else:
            raise ErroLote(f"a maquina nao foi para {slot} (Rx Program Change, Pattern Ch. 10?)")
        time.sleep(0.8)
    ctl.acao("ritmo", id=r["id"], kit=kit_n, mix=com_mix)
    est = {}
    for _ in range(1200):
        time.sleep(0.25)
        est = ctl.estado().get("ritmo") or {}
        if est.get("id") == r["id"] and est.get("fase") in ("pronto", "falhou"):
            break
    if est.get("fase") != "pronto":
        raise ErroLote(f"{slot}: o Play nao terminou ({est.get('fase')}): {est.get('avisos')}")
    antes = set(ctl.estado().get("log") or [])
    ctl.acao("nome", texto=nome)
    ctl.esperar_log(antes, "nome do pattern", 10)
    if kit_n not in kits_feitos:
        antes = set(ctl.estado().get("log") or [])
        ctl.acao("knobs")
        ctl.esperar_log(antes, r"KNOB ASSIGN do kit", 30)
        kits_feitos.add(kit_n)
    antes = set(ctl.estado().get("log") or [])
    ctl.acao("write")
    ctl.esperar_log(antes, r"WRITE \(OVERWRITE.*confirmou", 15)
    log(f"{slot}  {nome:<16}  kit {kit_n + 1:3d}  {'mix' if com_mix else 'sem mix'}  "
        f"{est.get('feito')}/{est.get('total')} escritas  WRITE ok")


def main(argv):
    seco = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    if not argv or argv[0] not in ("show", "biblioteca", "slot"):
        print(__doc__)
        return 2
    if argv[0] == "slot":
        if len(argv) < 2:
            raise ErroLote("lote.py slot 2-05")
        x = x_de(argv[1])
        itens = [i for i in plano("show") + plano("biblioteca") if i[0] == x]
        if not itens:
            raise ErroLote(f"{argv[1]} nao esta em nenhum plano")
    else:
        itens = plano(argv[0])
    for x, r, k, nome, mix in itens:
        print(f"{slot_de(x)}  {nome:<16}  kit {k + 1:3d} {ritmos.KITS[k]:<16}  "
              f"{'mix' if mix else 'sem mix'}  {r['id']}")
    if seco:
        print(f"(dry-run) {len(itens)} patterns; nada mandado")
        return 0
    ctl, feitos, t0 = Controller(), set(), time.time()
    for x, r, k, nome, mix in itens:
        gravar(ctl, x, r, k, nome, mix, feitos)
    print(f"{len(itens)} patterns gravados em {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ErroLote as e:
        sys.exit(f"(!) {e}")
