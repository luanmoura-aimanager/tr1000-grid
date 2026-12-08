#!/usr/bin/env python3
"""
conexao_serial.py - falar com a TR-1000 pela serial USB, como o TR-1000 App fala

Por que existe (REFERENCIA 2.1b/2.1c): a maquina nao edita parametros por
MIDI; o App usa uma porta serial CDC (/dev/cu.usbmodem*) com um protocolo de
pacotes proprio, decodificado das capturas do espiao. Este modulo repete o que
o App faz - a abertura da porta, o aperto de mao, a leitura 82 e a escrita 01 -
copiando os bytes das capturas, sem inventar campo nenhum.

TODO PACOTE QUE SAI PASSA POR UM PONTO SO (_mandar), que recusa antes de
qualquer byte sair:
  - escrita (01) que nao passa em escrita_permitida: so STEPS (layers A/B,
    valor nota ou pausa, qualquer pattern), os PARAMETROS da tabela da
    parametros.py (endereco e faixa medidos no App) e as 3 historicas da C3 -
    REFERENCIA 3.1 e 7.5. Ampliar a regra e decisao do Luan, nao de codigo;
  - leitura (82) fora das faixas que o PROPRIO App leu nas capturas de
    referencia (CAPTURAS_DE_REFERENCIA), com os blocos de pattern valendo
    para qualquer x 0..127 - a armadilha 1 do CLAUDE.md: na TR-8S, leitura em
    endereco invalido derrubava a porta;
  - qualquer outro pacote que nao seja o aperto de mao.

Uso direto: ver sessao_c3.py. Aqui so a conexao.
"""
import fcntl, os, select, struct, subprocess, sys, termios, time

AQUI = os.path.dirname(os.path.abspath(__file__))
import campos
import espiao
import parametros
import tr1000_serial as ts

NOME_USB = "Roland TR-1000"              # o no do ioreg (medido 08/10/2026)
TIOCEXCL = 0x2000740D                    # o 1o ioctl do App (espiao, 08/10/2026)
IOSSIOSPEED = 0x80085402                 # o ultimo, com 230400
BAUD = 230400
ESPERA = 1.0                             # s: a maquina respondeu em ~2-30 ms
# A maquina ENCERRA a sessao se ficar entre 1 e 3 s sem pedido nenhum: depois
# disso nao responde mais (o aperto continua valendo so numa conexao nova).
# Medido em 10/10/2026 (C5): 1 s parado respondeu, 3 s nao. O App, ocioso,
# rele uns parametros a cada ~1,5 s (app-tocando-2) - era o keep-alive dele.
MANTER_VIVA_A_CADA = 1.0                 # s

# A ESCRITA DO GRID (fase 1, decisao do Luan de 08/10/2026): so STEPS -
# os slots 0 e 1 (layer A e B) dos 16 steps dos 10 tracks, nas 12 variacoes,
# de qualquer pattern; valor so nota (A··3C, velocity 1..127) ou pausa (FF).
# Nada de cabecalho, kit, mixer, probability. Ver escrita_permitida.
N_VARIACOES = len(ts.VARIACOES_SERIAL)             # 12: A..H + Fill 1..4
N_TRACKS = len(ts.TRACKS_SERIAL)                   # 10: BD..RC
N_PATTERNS = 128                                   # 8 bancos x 16 (manual RM p.13)
BLOCOS_DE_STEPS = frozenset(ts.bloco_de_steps(v) for v in range(N_VARIACOES))


def escrita_permitida(bloco, x, y, indice, valor):
    """A regra da escrita. Tudo que nao casa e recusado no portao:
      - as 3 historicas da C3;
      - os parametros de kit/mixer decifrados (parametros.py), com valor
        dentro da faixa que o App escreveu (decisao do Luan, 09/10/2026);
      - os steps (o resto desta funcao)."""
    if (bloco, x, y, indice) in ESCRITAS_PERMITIDAS:          # as 3 da C3
        return True
    if parametros.escrita_permitida(bloco, x, y, indice, valor):
        return True
    if campos.knob_permitido(bloco, x, y, indice, valor):       # a KNOB ASSIGN (08/12)
        return True
    if campos.escrita_permitida(bloco, x, y, indice, valor):    # o que o painel mostrou
        return True
    if bloco not in BLOCOS_DE_STEPS or not 0 <= x < N_PATTERNS or not 0 <= y < N_TRACKS:
        return False
    rel = indice - ts.INDICE_STEPS
    if not 0 <= rel < 64 or rel % 4 not in (0, 1):            # slots 0 e 1
        return False
    return valor == ts.SLOT_PAUSA or ts.eh_nota(valor)


# As 3 escritas da C3 (historicas; sessao_c3.py continua funcionando)
# (bloco, x, y, indice) - REFERENCIA 2.1c
ESCRITAS_PERMITIDAS = {
    (118, 0, 0, 1253): "BD var A step 2, layer A",      # 1249 + 4*1 + 0
    (118, 0, 0, 1254): "BD var A step 2, layer B",      # 1249 + 4*1 + 1
    (156, 126, 0, 962): "TUNE do sample do BD (slot 126)",
}

# As leituras que o App fez no boot, com o pattern 1-01 (C1-S0), o 1-02 e o
# 2-01 selecionados (os blocos de pattern vieram com x = 0, 1 e 16). Uma leitura
# nossa so sai se cair DENTRO de uma delas. Para liberar o pattern N, a regra
# e capturar o boot do App com ele selecionado - nao chutar o x.
CAPTURAS_DE_REFERENCIA = [os.path.join(AQUI, "capturas", n) for n in (
    "2026-10-08-s0-autoteste.serlog",
    "2026-10-08-boot-1-02.serlog",
    "2026-10-08-boot-2-01.serlog",          # x = 16: banco 2, pattern 1
    # B2 (09-10/10/2026): o App lendo de volta, um a um, cada parametro que
    # escreveu - e o que libera a leitura do valor atual de um knob (pickup)
    # e dos seletores de type. Tudo com x = 0 (kit 001).
    "2026-10-09-mixer-bd.serlog",
    "2026-10-09-mixer-rc.serlog",
    "2026-10-09-kit-reverb.serlog",
    "2026-10-09-kit-delay.serlog",
    "2026-10-09-kit-lfo.serlog",
    "2026-10-09-kit-lfo-2.serlog",
    "2026-10-10-delay-tipos.serlog",
    "2026-10-10-inst-lfo.serlog",
    "2026-10-10-mfx-1.serlog",
    "2026-10-10-mfx-2.serlog",
    "2026-10-10-mfx-3.serlog",
    "2026-10-10-lfo-sync.serlog",
)]
_leituras_do_app = None


class ErroConexao(Exception):
    pass


def leituras_do_app():
    """{(bloco, x, y): {(indice, n), ...}} - TODAS as faixas que o App pediu,
    somadas de todas as capturas de referencia (nenhuma apaga a outra).
    Carregado uma vez."""
    global _leituras_do_app
    if _leituras_do_app is None:
        todas = {}
        for cap in CAPTURAS_DE_REFERENCIA:
            if not os.path.exists(cap):
                raise ErroConexao(f"sem a captura de referencia {cap}: "
                                  "nenhuma leitura e permitida sem ela")
            for k, fs in ts.todas_as_leituras(ts.pacotes(ts.ler_serlog(cap))).items():
                todas.setdefault(k, set()).update(fs)
        _leituras_do_app = todas
    return _leituras_do_app


def faixa_do_bloco(bloco, x, y):
    """(indice, n) da maior faixa que o App leu nessa chave - o bloco inteiro.
    PermissionError se o App nunca leu a chave: o mesmo erro do portao."""
    fs = _faixas(bloco, x, y)
    if not fs:
        raise PermissionError(f"o App nunca leu {(bloco, x, y)} numa captura de referencia")
    return max(fs, key=lambda f: f[1])


# Os blocos de pattern (cabecalho e as 12 variacoes): o App os leu com x = 0,
# 1 e 16 (tres patterns de dois bancos), e o x e o indice global do pattern.
# Decisao do Luan (08/10/2026): a MESMA faixa vale para qualquer x de 0..127.
BLOCOS_DE_PATTERN = range(ts.BLOCO_CAB_PATTERN,
                          ts.BLOCO_VAR0 + ts.BLOCOS_POR_VAR * N_VARIACOES)


_blocos_com_x = None


def blocos_com_x():
    """Os blocos que o App leu com x > 0 nas capturas de referencia: os de
    pattern e os de kit (no 1-02 e no 2-01 vieram com x = 1 e 16, a mesma
    estrutura do x = 0). Para eles, o x vale 0..127."""
    global _blocos_com_x
    if _blocos_com_x is None:
        _blocos_com_x = frozenset(b for (b, x, y) in leituras_do_app() if x > 0)
    return _blocos_com_x


def _faixas(bloco, x, y):
    """As faixas lidas nessa chave. Nos blocos de pattern e de kit, as do x = 0
    valem para todo x 0..127 (somadas as do proprio x): as capturas B2 leram
    um parametro de cada vez so com x = 0."""
    fs = set(leituras_do_app().get((bloco, x, y), ()))
    if (x and 0 <= x < N_PATTERNS
            and (bloco in BLOCOS_DE_PATTERN or bloco in blocos_com_x())):
        fs |= leituras_do_app().get((bloco, 0, y), set())
    return fs


def chave_lida(bloco, x, y):
    """A chave tem alguma faixa permitida (lida pelo App, ou pattern x 0..127)."""
    return bool(_faixas(bloco, x, y))


def leitura_permitida(bloco, x, y, indice, n):
    return any(i <= indice and indice + n <= i + m for i, m in _faixas(bloco, x, y))


# ── O firmware 1.50 (medido 07/12/2026, fotos da sessao do 1-01: outubro na
# 1.22 contra hoje na 1.50) ──────────────────────────────────────────────────
# Os blocos de PATTERN (116 o cabecalho, 117..152 as 12 variacoes) ganharam 25
# u32 no comeco: os steps dos 10 tracks do 1-01 sao IGUAIS aos de outubro 25
# indices adiante, e o nome e o tempo do cabecalho tambem. O bloco 3 nao mudou
# (o tempo no [36] igual). Os blocos de KIT nao foram remedidos: na 1.50 nao
# se escreve neles (o mix do Play vira aviso).
# Todo o resto do codigo fala no endereco da 1.22 (o logico); so a conexao
# soma o deslocamento, e o portao confere o logico.
DESLOC_150 = 25                                      # (medido)
BLOCOS_PATTERN = range(116, 117 + 3 * 12)            # 116..152
FIRMWARE = {"versao": None}                          # o aperto de mao preenche
# Os blocos de KIT na 1.50 (07-08/12/2026): o App 1.50 le cada bloco num indice
# novo (capturas 2026-12-07-write e boot-*). So os blocos com a MESMA janela
# (n igual) e um valor conferido no diff do painel entram aqui:
#   5 reverb (+25: o REVERB TIME), 6 delay (+25: o FEEDBACK), 13 mixer (+24: o
#   RVB SEND do BD e o DLY SEND do SD), 24 + 10t a KNOB ASSIGN (+25: o BD, o
#   SD, o HT e o RS). Os outros blocos de kit seguem fechados na 1.50.
BLOCOS_KNOB = range(24, 115, 10)                     # BD 24 .. RC 114
DESLOC_KIT_150 = {5: 25, 6: 25, 13: 24, **{b: 25 for b in BLOCOS_KNOB}}
# as janelas (logicas, da 1.22) onde a 1.50 foi conferida: escrita so nelas
JANELAS_150 = {5: (2368, 14), 6: (2407, 21), 13: (556, 9),
               **{b: (624, 40) for b in BLOCOS_KNOB}}


def deslocamento(bloco):
    """Quanto somar ao indice logico (o da 1.22) no pacote, nesta maquina."""
    if FIRMWARE["versao"] == "1.50":
        if bloco in BLOCOS_PATTERN:
            return DESLOC_150
        return DESLOC_KIT_150.get(bloco, 0)
    return 0


def escrevivel_na_150(bloco, indice):
    """Na 1.50 so se escreve no bloco 3, nos de pattern e nas janelas de kit
    conferidas (indice logico)."""
    if bloco == 3 or bloco in BLOCOS_PATTERN:
        return True
    j = JANELAS_150.get(bloco)
    return j is not None and j[0] <= indice < j[0] + j[1]


def conferir_pacote(pac):
    """PermissionError se o pacote nao pode sair. O UNICO portao de saida.
    O pacote vem com o indice fisico; a regra e a do indice logico (1.22)."""
    if pac == ts.APERTO:
        return
    if pac == ts.OVERWRITE_PTN_KIT:                  # liberado pelo Luan em 07/12/2026
        return
    c = ts.carga(pac)
    if c[:1] == bytes([ts.ESCREVER]) and len(c) == 13:
        b, x, y, i = struct.unpack_from("<HHHH", c, 1)
        e = (b, x, y, i - deslocamento(b))
        v = struct.unpack_from("<I", c, 9)[0]
        if FIRMWARE["versao"] == "1.50" and not escrevivel_na_150(b, e[3]):
            raise PermissionError(f"escrita em {e}: esse lugar do kit nao foi "
                                  "remedido no firmware 1.50")
        if not escrita_permitida(*e, v):
            raise PermissionError(f"escrita fora do permitido: {e} = {v:X}")
        return
    if c[:1] == bytes([ts.LER_BLOCO]) and len(c) == 11:
        b, x, y, i, n = struct.unpack_from("<HHHHH", c, 1)
        i -= deslocamento(b)
        if not leitura_permitida(b, x, y, i, n):
            raise PermissionError(f"leitura fora do que o App leu no boot: "
                                  f"{(b, x, y, i)} n={n}")
        return
    raise PermissionError(f"pacote que esta conexao nao manda: {ts.hexs(pac[:20])}")


def porta_da_tr1000():
    """O /dev/cu.* que o ioreg pendura debaixo do 'Roland TR-1000'.
    Exatamente um, senao ErroConexao."""
    r = subprocess.run(["ioreg", "-r", "-n", NOME_USB, "-l", "-w0"],
                       capture_output=True, text=True)
    portas = [l.split("=", 1)[1].strip().strip('"') for l in r.stdout.splitlines()
              if '"IOCalloutDevice"' in l]
    if len(portas) != 1:
        raise ErroConexao(f"esperava UMA porta serial da TR-1000, achei {portas or 'nenhuma'}"
                          " - a maquina esta ligada e na USB?")
    return portas[0]


class PortaSerial:
    """A porta de verdade, com a mesma sequencia de abertura do App."""

    def __init__(self, caminho):
        self.fd = os.open(caminho, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self.fd, TIOCEXCL)            # ninguem mais abre enquanto isso
            a = termios.tcgetattr(self.fd)
            a[0] = termios.IGNBRK                     # iflag
            a[1] = 0                                  # oflag
            a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
            a[3] = 0                                  # lflag
            a[4] = a[5] = termios.B230400
            a[6] = [0] * len(a[6])                    # c_cc todo zero, como o App
            termios.tcsetattr(self.fd, termios.TCSANOW, a)
            fcntl.ioctl(self.fd, IOSSIOSPEED, struct.pack("<Q", BAUD))
            # sobra de uma sessao anterior no buffer do sistema desalinharia o
            # enquadramento (na C3 a 1a leitura ja trouxe dois 03 velhos)
            termios.tcflush(self.fd, termios.TCIFLUSH)
        except Exception:
            os.close(self.fd)
            raise

    def escrever(self, b, prazo=ESPERA):
        limite, total = time.time() + prazo, 0
        while total < len(b):
            if time.time() > limite:
                raise ErroConexao(f"a porta nao aceitou os bytes em {prazo} s")
            try:
                total += os.write(self.fd, b[total:])
            except BlockingIOError:
                select.select([], [self.fd], [], 0.05)

    def ler(self, limite):
        r, _, _ = select.select([self.fd], [], [], limite)
        if not r:
            return b""
        try:
            return os.read(self.fd, 4096)
        except BlockingIOError:
            return b""

    def fechar(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


class ConexaoTR1000:
    """Uso:
        with ConexaoTR1000(nome_captura="c3-ler") as c:
            versao = c.aperto()
            valor = c.ler(118, 0, 0, 1253)[0]

    `porta` existe para os testes (uma porta falsa); sem ela, abre a de verdade
    e RECUSA se o TR-1000 App estiver aberto - dois programas na mesma serial
    cruzariam as respostas."""

    def __init__(self, nome_captura=None, porta=None, relogio=time.time,
                 registrar=None):
        self._porta_injetada = porta
        self.porta = None
        self.relogio = relogio
        self.buf = b""
        self.registros = []
        # nunca por cima de uma captura que ja existe (espiao.caminho_livre)
        self.captura = espiao.caminho_livre(nome_captura) if nome_captura else None
        # o log em memoria so existe quando vai virar arquivo: o grid fica
        # horas com UMA conexao aberta, relendo 2x por segundo, e guardar tudo
        # crescia sem limite (revisao do PR #4)
        self.registrando = bool(nome_captura) if registrar is None else registrar

    # ── abrir / fechar ──────────────────────────────────────
    def __enter__(self):
        # o 'S' primeiro e na hora de ABRIR: e o t0 da captura
        self._registrar("S", b"conexao_serial.py", fd=os.getpid())
        try:
            if self._porta_injetada is not None:
                self.porta = self._porta_injetada
                caminho = "(porta de teste)"
            else:
                abertos = espiao.app_aberto()
                if abertos:
                    raise ErroConexao(f"o TR-1000 App esta aberto (pid {', '.join(abertos)}): "
                                      "feche com Cmd+Q antes")
                caminho = porta_da_tr1000()
                try:
                    self.porta = PortaSerial(caminho)
                except OSError as e:
                    raise ErroConexao(f"nao abri {caminho}: {e}")
        except Exception:
            self.captura = None          # porta nem abriu: nao ha conversa para gravar
            raise
        self._registrar("O", caminho.encode())
        return self

    def __exit__(self, *e):
        if self.porta is not None:
            self._registrar("C", b"")
            self.porta.fechar()
        self._gravar_captura()

    # ── log no formato do espiao (.serlog) ──────────────────
    def _registrar(self, tipo, dados, fd=0):
        if not self.registrando:
            return
        self.registros.append((int(self.relogio() * 1e9), tipo, fd, bytes(dados)))

    def _gravar_captura(self):
        if not self.captura or not self.registros:
            return
        os.makedirs(os.path.dirname(self.captura), exist_ok=True)
        with open(self.captura, "xb") as f:                  # "x": nunca sobrescreve
            f.write(ts.serializar(self.registros))

    # ── troca de pacotes ────────────────────────────────────
    def _mandar(self, pac):
        conferir_pacote(pac)                                 # o portao, antes de tudo
        self._registrar("W", pac)
        try:
            self.porta.escrever(pac)
        except OSError as e:
            raise ErroConexao(f"a porta falhou ao escrever: {e}")

    def _esperar(self, aceita, espera=ESPERA):
        """Le ate um pacote para o qual aceita(pac) nao e None; devolve esse
        valor. Os outros pacotes que chegarem (o poll de resposta, por
        exemplo) ficam registrados e sao descartados."""
        limite = self.relogio() + espera
        while True:
            prontos, self.buf = ts.enquadrar(self.buf)
            for p in prontos:
                r = aceita(p)
                if r is not None:
                    return r
            falta = limite - self.relogio()
            if falta <= 0:
                return None
            try:
                chegou = self.porta.ler(min(falta, 0.05))
            except OSError as e:                             # USB puxado, maquina desligada
                raise ErroConexao(f"a porta falhou ao ler: {e}")
            if chegou:
                self._registrar("R", chegou)
                self.buf += chegou

    def aperto(self):
        """O aperto de mao do App. E o AUTOTESTE: sem a versao, nada roda."""
        self._mandar(ts.APERTO)
        v = self._esperar(ts.versao_95)
        if v is None:
            raise ErroConexao("a maquina nao respondeu ao aperto de mao em 1 s")
        FIRMWARE["versao"] = v                          # o deslocamento depende dela
        return v

    def overwrite(self, espera=5.0):
        """O WRITE > OVERWRITE: grava na memoria o pattern e o kit atuais, como
        o painel (liberado pelo Luan em 07/12/2026). Uma vez, sem repetir."""
        self._mandar(ts.OVERWRITE_PTN_KIT)
        if self._esperar(lambda p: ts.resposta_comando(p, ts.CMD_OVERWRITE), espera) is None:
            raise ErroConexao(f"a maquina nao confirmou o OVERWRITE em {espera:.0f} s")
        return True

    def manter_viva(self):
        """Um pedido qualquer: a menor faixa do bloco 3 que o App leu."""
        self.ler(3, 0, 0, *min(_faixas(3, 0, 0), key=lambda f: f[1]))

    def perguntar(self, prompt, entrada=None):
        """input() que mantem a sessao viva enquanto o Luan pensa (a maquina
        desiste em 1-3 s). Sem terminal (testes, o "!" do Claude Code) e o
        input() de sempre, com o EOFError de sempre."""
        entrada = entrada or sys.stdin
        if not entrada.isatty():
            return input(prompt)
        print(prompt, end="", flush=True)
        while True:
            r, _, _ = select.select([entrada], [], [], MANTER_VIVA_A_CADA)
            if r:
                linha = entrada.readline()
                if not linha:
                    raise EOFError
                return linha.rstrip("\n")
            self.manter_viva()

    def ler(self, bloco, x, y, indice, n=1):
        fis = indice + deslocamento(bloco)
        self._mandar(ts.pacote_dados(ts.CAB_LEITURA, ts.carga_ler(bloco, x, y, fis, n)))

        def casa(p):
            r = ts.resposta_02(p)
            return r[4] if r and r[:4] == (bloco, x, y, fis) else None
        v = self._esperar(casa)
        if v is None:
            raise ErroConexao(f"sem resposta a leitura de {(bloco, x, y, indice)}")
        return v

    def pacote_escrita(self, bloco, x, y, indice, valor):
        """Os bytes exatos que escrever() mandaria - para mostrar antes.
        Passa pelo portao ja aqui: o que nao pode sair nem e montado."""
        if not 0 <= valor <= 0xFFFFFFFF:
            raise ValueError(valor)
        fis = indice + deslocamento(bloco)
        pac = ts.pacote_dados(ts.CAB_ESCRITA, ts.carga_escrever(bloco, x, y, fis, valor))
        conferir_pacote(pac)                                 # recusa ja na hora de mostrar
        return pac

    def escrever(self, bloco, x, y, indice, valor):
        """Um 01, uma vez, e espera o 03. Nunca repete sozinho."""
        self._mandar(self.pacote_escrita(bloco, x, y, indice, valor))
        fis = indice + deslocamento(bloco)
        ok = self._esperar(lambda p: ts.ack_03(p) == (bloco, x, y, fis) or None)
        if ok is None:
            raise ErroConexao(f"a maquina nao confirmou (03) a escrita em "
                              f"{(bloco, x, y, indice)} - parando, sem repetir")
        return True
