#!/usr/bin/env python3
"""
testes.py - testes de mesa (unittest), sem porta MIDI e sem hardware

    python3 testes.py

Verde aqui NAO significa "funciona": significa "nao quebrou o que ja estava
provado". Quem diz que funciona e o Luan, na frente da maquina (CLAUDE.md).

Na fase 0 o que se prova de mesa e pouco e e de proposito:
  - a camada Roland (checksum, enderecos, decodificador que acha o model ID)
    contra uma mensagem REAL da TR-8S, que e o unico parente medido
  - o parser/resumo das capturas, que vai ler o boot do App na sessao C1
  - o extrator do catalogo, contra um binario de mentira
  - o portao da fase 0: cada comando do lp_tr1000.py roda contra portas
    falsas, e o unico SysEx que pode sair e o Identity Request
"""
import contextlib, copy, io, os, py_compile, sys, tempfile, time, unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

import roland
import tr1000
import tr1000_sysex
import tr1000_serial
import catalogo_app
import espiao
import conexao_serial
import motor
import launchpad
import controladoras
import parametros
import campos

# Mensagem real, capturada do site ARIA falando com uma TR-8S (tr8s-grid
# REFERENCIA 2.9): "pattern atual -> 127". E o unico SysEx Roland medido que
# temos; serve para provar a aritmetica, nao o mapa da TR-1000.
TR8S_REAL = [0xF0, 0x41, 0x10, 0x00, 0x00, 0x00, 0x45, 0x12,
             0x01, 0x00, 0x00, 0x01, 0x7F, 0x7F, 0xF7]
TR8S_CAB = [0x41, 0x10, 0x00, 0x00, 0x00, 0x45]


class TesteRoland(unittest.TestCase):
    def test_checksum_da_mensagem_real(self):
        self.assertEqual(roland.checksum([0x01, 0x00, 0x00, 0x01, 0x7F]), 0x7F)

    def test_montar_dt1_reproduz_a_real(self):
        self.assertEqual(roland.montar_dt1(TR8S_CAB, (1, 0, 0, 1), [0x7F]),
                         TR8S_REAL)

    def test_decodificar_acha_o_model_id_sozinho(self):
        d = roland.decodificar(TR8S_REAL)
        self.assertIsNotNone(d)
        self.assertEqual(d["cabecalho"], TR8S_CAB)
        self.assertEqual(d["modelo"], (0, 0, 0, 0x45))
        self.assertEqual(d["cmd"], roland.DT1)
        self.assertEqual(d["addr"], (1, 0, 0, 1))
        self.assertEqual(d["data"], [0x7F])
        self.assertTrue(d["chk_ok"])

    def test_decodificar_sem_f0_f7(self):
        self.assertIsNotNone(roland.decodificar(TR8S_REAL[1:-1]))

    def test_cabecalho_errado_recusa(self):
        outro = [0x41, 0x10, 0x00, 0x00, 0x00, 0x46]
        self.assertIsNone(roland.decodificar(TR8S_REAL, cabecalho=outro))
        self.assertIsNotNone(roland.decodificar(TR8S_REAL, cabecalho=TR8S_CAB))

    def test_checksum_ruim_aparece_como_ruim(self):
        # mensagem estragada NAO some: volta marcada, para quem le a captura
        # ver o byte corrompido (revisao de 07/10/2026)
        ruim = list(TR8S_REAL); ruim[-2] = 0x00
        d = roland.decodificar(ruim)
        self.assertIsNotNone(d)
        self.assertFalse(d["chk_ok"])
        self.assertEqual(d["cabecalho"], TR8S_CAB)
        self.assertFalse(roland.decodificar(ruim, cabecalho=TR8S_CAB)["chk_ok"])

    def test_dois_tamanhos_fechando_e_ambiguo(self):
        # model de 1 byte (0x6F) com endereco comecando em 0x11: lido como
        # model de 3 bytes, o "cmd" vira o 0x11 do endereco - e o checksum
        # tambem pode fechar. Tem que voltar marcado, nao sumir
        cab1 = [0x41, 0x10, 0x6F]
        m = roland.montar_dt1(cab1, (0x11, 0x00, 0x00, 0x00), [0x00, 0x00])
        d = roland.decodificar(m)
        self.assertIsNotNone(d)
        com_cab = roland.decodificar(m, cabecalho=cab1)
        self.assertTrue(com_cab["chk_ok"])
        self.assertFalse(com_cab["ambiguo"])

    def test_cabecalho_dominante(self):
        outra = roland.montar_dt1(TR8S_CAB, (0x10, 0, 0, 0), [5])
        ruim = list(TR8S_REAL); ruim[-2] = 0
        self.assertEqual(roland.cabecalho_dominante([TR8S_REAL, outra, ruim]),
                         TR8S_CAB)
        self.assertIsNone(roland.cabecalho_dominante([]))

    def test_model_id_de_outro_tamanho(self):
        # model de 3 bytes, como o de varias maquinas Roland antigas
        cab3 = [0x41, 0x10, 0x00, 0x00, 0x3B]
        m = roland.montar_dt1(cab3, (0x10, 0, 0, 0), [1, 2, 3])
        d = roland.decodificar(m)
        self.assertEqual(d["modelo"], (0, 0, 0x3B))
        self.assertEqual(d["data"], [1, 2, 3])

    def test_rq1_tamanho_em_7_bits(self):
        m = roland.montar_rq1(TR8S_CAB, (0x20, 0, 0, 0), 24504)
        d = roland.decodificar(m)
        self.assertEqual(d["cmd"], roland.RQ1)
        self.assertEqual(roland.de_7bits(d["data"]), 24504)

    def test_addr_soma_com_carry(self):
        self.assertEqual(roland.addr_soma((0x10, 0, 0, 0x7F), 1), (0x10, 0, 1, 0))
        self.assertEqual(roland.addr_soma((0x20, 0, 0, 0), 16384), (0x20, 1, 0, 0))

    def test_endereco_linear_ida_e_volta(self):
        for a in [(0, 0, 0, 0), (0x20, 0x10, 0x7F, 0x01), (0x7F,) * 4]:
            self.assertEqual(roland.int_para_addr(roland.addr_para_int(a)), a)

    def test_nibbles_ida_e_volta(self):
        for m in (0, 1, 0x8001, 0xFFFF, 0x1234):
            self.assertEqual(
                roland.nibbles_para_mascara(roland.mascara_para_nibbles(m)), m)


class TesteIdentidade(unittest.TestCase):
    def test_resposta_roland(self):
        r = roland.decodificar_identidade(
            [0xF0, 0x7E, 0x10, 0x06, 0x02, 0x41, 0x01, 0x02, 0x03, 0x04,
             0x00, 0x01, 0x02, 0x00, 0xF7])
        self.assertEqual(r["fabricante"], [0x41])
        self.assertEqual(r["familia"], [0x01, 0x02])
        self.assertEqual(r["membro"], [0x03, 0x04])

    def test_pedido_nao_e_resposta(self):
        self.assertIsNone(roland.decodificar_identidade(roland.IDENTITY_REQUEST))


def _m(direcao, cmd, addr, data, t):
    return dict(dir=direcao, cmd=cmd, addr=tuple(addr), data=list(data), t=t,
                cabecalho=TR8S_CAB, chk_ok=True)


class TesteCapturas(unittest.TestCase):
    def test_linha_de_texto_do_midi_monitor(self):
        linha = ("  22:01:02.123   To TR-1000 CTRL   SysEx   Roland   "
                 + roland.hexs(TR8S_REAL))
        m = tr1000_sysex.parse_line(linha)
        self.assertEqual(m["dir"], "TX")
        self.assertEqual(m["addr"], (1, 0, 0, 1))

    def test_porta_comum_colada_no_hexa(self):
        # "TR-1000" termina em digitos hexa: sem o lookbehind, o casamento
        # comecava no "00" de "1000" e a linha sumia (revisao de 07/10/2026)
        linha = "22:01:02.123\tFrom TR-1000\t" + roland.hexs(TR8S_REAL)
        m = tr1000_sysex.parse_line(linha)
        self.assertIsNotNone(m)
        self.assertEqual(m["addr"], (1, 0, 0, 1))

    def test_captura_de_texto_marca_o_checksum_ruim(self):
        ruim = list(TR8S_REAL); ruim[-2] = 0
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            for b in (TR8S_REAL, TR8S_REAL, ruim):
                f.write("  10:00:00   From TR-1000 CTRL   " + roland.hexs(b) + "\n")
        try:
            msgs = tr1000_sysex.load(f.name)
        finally:
            os.unlink(f.name)
        self.assertEqual([m["chk_ok"] for m in msgs], [True, True, False])

    def test_mmon_vazio_nao_quebra_e_diz_o_que_monitorava(self):
        # o MIDI Monitor salva sem "messageData" quando nada chegou - foi o
        # boot do App com ctrlPort = 0 (medido 08/10/2026)
        import plistlib
        vazio = {"version": 1, "streamSettings": {
            "portInputStream": [{"name": "TR-1000 CTRL", "uniqueID": 1}],
            "spyingInputStream": [{"name": "TR-1000 CTRL", "uniqueID": 2}]}}
        with tempfile.NamedTemporaryFile(suffix=".mmon", delete=False) as f:
            plistlib.dump(vazio, f, fmt=plistlib.FMT_BINARY)
        try:
            outros = {}
            self.assertEqual(tr1000_sysex.load(f.name, outros=outros), [])
        finally:
            os.unlink(f.name)
        self.assertEqual(outros["espionando"], "TR-1000 CTRL")

    def test_o_formato_que_o_sniff_grava_e_lido(self):
        # o lp_tr1000 sniff --arquivo escreve "From TR-1000 CTRL" + hex
        linha = "  22:01:02   From TR-1000 CTRL   " + roland.hexs(TR8S_REAL)
        self.assertEqual(tr1000_sysex.parse_line(linha)["dir"], "RX")

    def test_resumo_lista_branca_regioes_e_keepalive(self):
        msgs = []
        # keep-alive a cada 3 s, com um atraso no meio (o boot da TR-8S fazia)
        for t in (0, 3, 6, 9.9, 12.9, 15.9):
            msgs.append(_m("TX", roland.RQ1, (0, 3, 0, 0x3B),
                           roland.tamanho_7bits(1), t))
        # leitura de 256 B respondida em dois DT1 de 128 seguidos
        msgs.append(_m("TX", roland.RQ1, (0x20, 0, 0, 0),
                       roland.tamanho_7bits(256), 1.0))
        msgs.append(_m("RX", roland.DT1, (0x20, 0, 0, 0), [0] * 128, 1.01))
        msgs.append(_m("RX", roland.DT1, (0x20, 0, 1, 0), [0] * 128, 1.02))
        # leitura sem resposta
        msgs.append(_m("TX", roland.RQ1, (0x30, 0, 0, 0),
                       roland.tamanho_7bits(8), 2.0))
        # escrita do App
        msgs.append(_m("TX", roland.DT1, (0x50, 0, 0, 0x13), [1], 4.0))
        r = tr1000_sysex.resumir(msgs)

        leit = {(x["addr"], x["tamanho"]): x for x in r["leituras"]}
        self.assertEqual(leit[("20 00 00 00", 256)]["vezes"], 1)
        self.assertTrue(leit[("20 00 00 00", 256)]["respondeu"])
        self.assertFalse(leit[("30 00 00 00", 8)]["respondeu"])
        self.assertIn(dict(ini="20 00 00 00", fim="20 00 02 00", bytes=256),
                      r["regioes"])
        self.assertEqual([k["addr"] for k in r["keepalive"]], ["00 03 00 3B"])
        self.assertEqual(r["escritas"], [dict(addr="50 00 00 13", vezes=1)])

    def test_leitura_unica_nao_e_keepalive(self):
        msgs = [_m("TX", roland.RQ1, (0x10, 0, 0, 0),
                   roland.tamanho_7bits(16), t) for t in (0, 0.01)]
        self.assertEqual(tr1000_sysex.resumir(msgs)["keepalive"], [])


class TesteSerlog(unittest.TestCase):
    """O leitor do .serlog contra capturas sinteticas no MESMO formato que o
    espiao/espiao_serial.c grava (tr1000_serial.serializar). O espiao em si foi
    conferido de ponta a ponta numa pty em 08/10/2026 (REFERENCIA 2.1b); o
    teste de verdade dele e a sessao C1-S0, com o App."""

    def _gravar(self, registros):
        f = tempfile.NamedTemporaryFile(suffix=".serlog", delete=False)
        f.write(tr1000_serial.serializar(registros)); f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_le_os_registros(self):
        c = self._gravar([(1_000_000_000, "S", 42, b"/app"),
                          (1_500_000_000, "O", 7, b"/dev/tty.usbmodem31101"),
                          (2_000_000_000, "W", 7, b"\x01\x02")])
        regs = tr1000_serial.ler_serlog(c)
        self.assertEqual([r["tipo"] for r in regs], ["S", "O", "W"])
        self.assertEqual(regs[2]["dados"], b"\x01\x02")
        self.assertAlmostEqual(regs[1]["t"], 1.5)
        self.assertEqual(tr1000_serial.autoteste(regs), (True, True))

    def test_sem_o_open_o_autoteste_reprova(self):
        c = self._gravar([(0, "S", 1, b"/app")])
        self.assertEqual(tr1000_serial.autoteste(tr1000_serial.ler_serlog(c)),
                         (True, False))

    def test_magico_errado_recusa(self):
        f = tempfile.NamedTemporaryFile(suffix=".serlog", delete=False)
        f.write(b"XXXXXXXX\x01\x00\x00\x00"); f.close()
        self.addCleanup(os.unlink, f.name)
        with self.assertRaises(ValueError):
            tr1000_serial.ler_serlog(f.name)

    def test_quadro_quebrado_em_tres_reads_e_dois_num_read(self):
        q = bytes(TR8S_REAL)
        c = self._gravar([(0, "O", 3, b"/dev/tty.usbmodem1"),
                          (1, "R", 3, q[:4]), (2, "R", 3, q[4:9]),
                          (3, "R", 3, q[9:]),
                          (4, "R", 3, q + q)])
        quadros, sobra = tr1000_serial.quadros_sysex(tr1000_serial.ler_serlog(c))
        self.assertEqual(len(quadros), 3)
        self.assertTrue(all(d == "RX" and b == TR8S_REAL[1:-1]
                            for d, b, _ in quadros))
        self.assertEqual(sobra, {})

    def test_bytes_fora_de_quadro_contam(self):
        # muita sobra = a hipotese H1 (serial = SysEx Roland) esta errada
        c = self._gravar([(0, "W", 3, b"\xAA\x55\x01" + bytes(TR8S_REAL))])
        quadros, sobra = tr1000_serial.quadros_sysex(tr1000_serial.ler_serlog(c))
        self.assertEqual(len(quadros), 1)
        self.assertEqual(sobra, {"TX": 3})

    def test_resumo_pelo_tr1000_sysex(self):
        # o .serlog passa pelo MESMO caminho do .mmon: lista branca de graca
        rq = roland.montar_rq1(TR8S_CAB, (0x20, 0, 0, 0), 128)
        dt = roland.montar_dt1(TR8S_CAB, (0x20, 0, 0, 0), [0] * 128)
        c = self._gravar([(0, "O", 3, b"/dev/tty.usbmodem1"),
                          (1_000_000, "W", 3, bytes(rq)),
                          (2_000_000, "R", 3, bytes(dt))])
        outros = {}
        msgs = tr1000_sysex.load(c, outros=outros)
        r = tr1000_sysex.resumir(msgs)
        self.assertEqual(r["leituras"], [dict(addr="20 00 00 00", tamanho=128,
                                              vezes=1, respondeu=True)])
        self.assertEqual(outros["abriu-serial"], "sim")


class TestePacotesSerial(unittest.TestCase):
    """O enquadramento medido na C1-S0 (REFERENCIA 2.1c), contra pacotes
    copiados da captura real: o pedido 82 do bloco 3 e a resposta 02 dele."""

    PEDIDO = bytes.fromhex("15 08 41 F2 01 00 00 00 C0 17 92 21 0B 00 00 00"
                           "82 03 00 00 00 00 00 70 00 24 01")
    POLL = bytes.fromhex("14 08 40 F0 9B 00 00 00 00 00 00 05")

    def _resposta(self, valores):
        import struct
        c = bytes.fromhex("02 03 00 00 00 00 00 70 00") + struct.pack(
            "<H", len(valores)) + struct.pack(f"<{len(valores)}I", *valores)
        return bytes.fromhex("15 08 F0 00 38 73 84 86 00 00 00 00") + \
            struct.pack("<I", len(c)) + c

    def _regs(self, *pares):
        return [dict(t=i * 0.001, tipo=t, fd=3, dados=d)
                for i, (t, d) in enumerate(pares)]

    def test_enquadra_pacote_cortado_e_colado(self):
        resp = self._resposta([1, 2, 3])
        regs = self._regs(("W", self.PEDIDO[:5]), ("W", self.PEDIDO[5:] + self.POLL),
                          ("R", resp[:20]), ("R", resp[20:]))
        pacs = tr1000_serial.pacotes(regs)
        self.assertEqual([(d, len(p)) for d, _, p in pacs],
                         [("TX", 27), ("TX", 12), ("RX", len(resp))])

    def test_pedido_e_resposta_de_bloco(self):
        pacs = tr1000_serial.pacotes(self._regs(("W", self.PEDIDO),
                                                ("R", self._resposta([7, 8]))))
        self.assertEqual(tr1000_serial.leituras_de_bloco(pacs),
                         {(3, 0, 0): (112, 292)})
        self.assertEqual(tr1000_serial.valores_de_bloco(pacs)[0][1:],
                         (3, 0, 0, 112, [7, 8]))

    def test_x_e_y_sao_dois_u16(self):
        # bloco 13 da S0: y = 0..9 (o track); bloco 156: x = 0..499 (o slot)
        import struct
        ped = bytearray(self.PEDIDO)
        struct.pack_into("<HH", ped, 16 + 3, 126, 9)
        pacs = tr1000_serial.pacotes(self._regs(("W", bytes(ped))))
        self.assertEqual(list(tr1000_serial.leituras_de_bloco(pacs)), [(3, 126, 9)])

    def test_escrita_real_do_knob(self):
        # knob-bd-tune (08/10/2026): o TUNE do BD, primeiro valor escrito
        esc = bytes.fromhex("15 08 41 F2 01 00 00 00 E0 52 AF 2F 0D 00 00 00"
                            "01 9C 00 7E 00 00 00 C2 03 FD 01 00 00")
        pacs = tr1000_serial.pacotes(self._regs(("W", esc)))
        self.assertEqual([w[1:] for w in tr1000_serial.escritas(pacs)],
                         [(156, 126, 0, 962, 0x1FD)])

    def test_byte_estranho_vira_pacote_de_um(self):
        pacs = tr1000_serial.pacotes(self._regs(("R", b"\x42" + self.POLL)))
        self.assertEqual([len(p) for _, _, p in pacs], [1, 12])


class TesteGradeDeSteps(unittest.TestCase):
    """Os slots reais da S0 contra o que o Luan viu no painel (08/10/2026):
    SD var A e BD var H."""

    def test_sd_var_a_bate_com_os_leds(self):
        F, n, m = 0xFF, 0xA503C, 0xA5A3C
        slots = [F, F, F, F,  F, n, 0, 0,  0, 0, 0, 0,  m, m, F, F,
                 F, F, F, F,  F, F, F, F,  F, n, 0, 0,  0, 0, 0, 0,
                 F, n, F, F,  F, n, 0, 0,  0, 0, 0, 0,  m, m, F, F,
                 F, n, F, F,  0, 0, 0, 0,  F, m, 0, 0,  F, n, 0, 0]
        # vermelho 4 e 12 (layers A+B); verde 2 7 9 10 13 15 16 (so o B)
        self.assertEqual(tr1000_serial.grade_de_steps(slots),
                         ".b.x..b.bb.xb.bb")

    def test_step_ligado_no_painel(self):
        # step-bd2 (08/10/2026): o step 2 do BD ligado no painel virou
        # A503C nos slots 0 e 1 - os dois layers, como os outros BD
        v = [0] * 64
        v[4] = v[5] = 0xA503C
        self.assertEqual(tr1000_serial.grade_de_steps(v)[:3], ".x.")

    def test_so_pausas_e_apagado(self):
        self.assertEqual(tr1000_serial.grade_de_steps([0xFF] * 64), "." * 16)


# Pacotes REAIS da captura knob-bd-tune (08/10/2026)
R95_REAL = bytes.fromhex("95 02 f0 00 58 db 7b 86 f4 d1 1e 00 1b 00 00 00 7e 00 00 03 00"
                         "00 00 03 00 5a 01 00 00 5a 01 e0 f8 f1 00 00 00 00 00 31 2e 32 32")
R03_REAL = bytes.fromhex("15 08 f0 00 78 d6 82 86 f4 a0 87 00 0b 00 00 00 03 9c 00 7e 00"
                         "00 00 c2 03 c2 03")
R02_REAL = bytes.fromhex("15 08 f0 00 68 d7 82 86 01 00 00 00 0f 00 00 00 02 9c 00 7e 00"
                         "00 00 c2 03 01 00 fd 01 00 00")
W01_REAL = bytes.fromhex("15 08 41 f2 01 00 00 00 c0 88 06 2d 0d 00 00 00 01 9c 00 7e 00"
                         "00 00 c2 03 fd 01 00 00")
R82_REAL = bytes.fromhex("15 08 41 f2 00 00 00 00 40 87 06 2d 0b 00 00 00 82 9c 00 7e 00"
                         "00 00 c2 03 01 00")


class _MaquinaFalsa:
    """Uma TR-1000 de mentira atras da 'porta': responde ao aperto com o 95
    real, a leitura com um 02 do valor guardado, a escrita com um 03 - em
    pedacos de 5 bytes, porque a porta de verdade entrega cortado.
    calada=True nao confirma escrita nenhuma."""

    def __init__(self, calada=False, confirma_ate=None):
        import struct
        self.st = struct
        self.confirma_ate = confirma_ate          # quantos 03 ela da antes de calar
        self.valores = {(156, 126, 0, 962): 1000, (118, 0, 0, 1253): 0xA503C,
                        (118, 0, 0, 1254): 0xA503C}
        self.recebido, self.saida, self.calada, self.fechada = [], b"", calada, False

    def escrever(self, b):
        st = self.st
        self.recebido.append(bytes(b))
        if b == tr1000_serial.APERTO:
            self.saida += R95_REAL + tr1000_serial.POLL
            return
        c = tr1000_serial.carga(b)
        bloco, x, y, i = st.unpack_from("<HHHH", c, 1)
        if c[0] == tr1000_serial.LER_BLOCO:
            n = st.unpack_from("<H", c, 9)[0]
            blocos = getattr(self, "blocos", {})
            if n == 1 and (bloco, x, y, i) in self.valores:
                vs = [self.valores[(bloco, x, y, i)]]
            elif (bloco, x, y) in blocos or getattr(self, "zeros_ok", False):
                vs = list(blocos.get((bloco, x, y), [0] * n))[:n]
                vs += [0] * (n - len(vs))
            else:
                # endereco que o teste nao previu: falha alto, nao responde
                # zero - zero pareceria "step desligado" (revisao do PR #3)
                raise KeyError((bloco, x, y, i, n))
            corpo = bytes([2]) + c[1:9] + st.pack("<H", n) + st.pack(f"<{n}I", *vs)
            self.saida += bytes.fromhex("15 08 F0 00 68 D7 82 86 01 00 00 00") + \
                st.pack("<I", len(corpo)) + corpo
        elif c[0] == tr1000_serial.ESCREVER and not self.calada:
            if self.confirma_ate is not None:
                if self.confirma_ate == 0:
                    return
                self.confirma_ate -= 1
            self.valores[(bloco, x, y, i)] = st.unpack_from("<I", c, 9)[0]
            corpo = bytes([3]) + c[1:9] + c[7:9]
            self.saida += bytes.fromhex("15 08 F0 00 78 D6 82 86 F4 A0 87 00") + \
                st.pack("<I", len(corpo)) + corpo

    def ler(self, limite):
        pedaco, self.saida = self.saida[:5], self.saida[5:]
        return pedaco

    def fechar(self):
        self.fechada = True


class TesteEscritaC3(unittest.TestCase):
    """O cliente da serial da sessao C3 (REFERENCIA 3.1), sem hardware."""

    def test_pacotes_byte_a_byte_iguais_aos_do_app(self):
        ts = tr1000_serial
        self.assertEqual(ts.pacote_dados(ts.CAB_ESCRITA,
                                         ts.carga_escrever(156, 126, 0, 962, 0x1FD)), W01_REAL)
        self.assertEqual(ts.pacote_dados(ts.CAB_LEITURA,
                                         ts.carga_ler(156, 126, 0, 962, 1)), R82_REAL)

    def test_respostas_reais(self):
        ts = tr1000_serial
        self.assertEqual(ts.versao_95(R95_REAL), "1.22")
        self.assertEqual(ts.ack_03(R03_REAL), (156, 126, 0, 962))
        self.assertEqual(ts.resposta_02(R02_REAL), (156, 126, 0, 962, [509]))

    def test_enquadrar_ao_vivo_em_pedacos(self):
        fluxo = R95_REAL + tr1000_serial.POLL + R03_REAL
        buf, todos = b"", []
        for i in range(0, len(fluxo), 7):
            prontos, buf = tr1000_serial.enquadrar(buf + fluxo[i:i + 7])
            todos += prontos
        self.assertEqual(todos, [R95_REAL, tr1000_serial.POLL, R03_REAL])
        self.assertEqual(buf, b"")

    def test_sessao_completa_com_maquina_falsa(self):
        m = _MaquinaFalsa()
        with conexao_serial.ConexaoTR1000(porta=m) as c:
            self.assertEqual(c.aperto(), "1.22")
            self.assertEqual(c.ler(156, 126, 0, 962), [1000])
            self.assertTrue(c.escrever(156, 126, 0, 962, 509))
            self.assertEqual(c.ler(156, 126, 0, 962), [509])
        self.assertTrue(m.fechada)
        self.assertEqual(m.recebido[0], tr1000_serial.APERTO)

    def test_fora_da_lista_nao_manda_nada(self):
        m = _MaquinaFalsa()
        with conexao_serial.ConexaoTR1000(porta=m) as c:
            with self.assertRaises(PermissionError):
                c.escrever(118, 0, 0, 1251, 0xFF)          # slot 2: nao e layer A/B
            with self.assertRaises(PermissionError):
                c.pacote_escrita(116, 0, 0, 988, 0)        # cabecalho do pattern
        self.assertEqual(m.recebido, [])

    def test_sem_confirmacao_para_e_nao_repete(self):
        m = _MaquinaFalsa(calada=True)
        with conexao_serial.ConexaoTR1000(porta=m, relogio=_relogio_rapido()) as c:
            with self.assertRaises(conexao_serial.ErroConexao):
                c.escrever(118, 0, 0, 1253, 0xFF)
        escritas = [p for p in m.recebido if tr1000_serial.carga(p)[:1] == b"\x01"]
        self.assertEqual(len(escritas), 1)

    def test_lista_permitida_e_so_a_da_c3(self):
        self.assertEqual(set(conexao_serial.ESCRITAS_PERMITIDAS),
                         {(118, 0, 0, 1253), (118, 0, 0, 1254), (156, 126, 0, 962)})

    def test_a_captura_da_sessao_e_lida_como_as_do_espiao(self):
        m = _MaquinaFalsa()
        with tempfile.TemporaryDirectory() as tmp:
            with conexao_serial.ConexaoTR1000(porta=m, registrar=True) as c:
                c.captura = os.path.join(tmp, "c3.serlog")
                c.aperto(); c.ler(156, 126, 0, 962)
            regs = tr1000_serial.ler_serlog(c.captura)
            pacs = tr1000_serial.pacotes(regs)
        self.assertIn(tr1000_serial.APERTO, [p for d, _, p in pacs if d == "TX"])
        self.assertIn(R95_REAL, [p for d, _, p in pacs if d == "RX"])


class TesteSessaoC3(unittest.TestCase):
    """A confirmacao: sem teclado nao manda nada; --sim manda."""

    def _rodar(self, argv, entrada=None):
        import io, contextlib, builtins
        import sessao_c3
        m = _MaquinaFalsa()
        orig_cx, orig_input = conexao_serial.ConexaoTR1000, builtins.input

        class CxFalsa(orig_cx):
            def __init__(s, nome_captura=None, **k):
                super().__init__(porta=m)
        conexao_serial.ConexaoTR1000 = CxFalsa

        def falso_input(prompt=""):
            if entrada is None:
                raise EOFError
            return entrada
        builtins.input = falso_input
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                codigo = sessao_c3.main(argv)
        finally:
            conexao_serial.ConexaoTR1000, builtins.input = orig_cx, orig_input
        escritas = [p for p in m.recebido if tr1000_serial.carga(p)[:1] == b"\x01"]
        return codigo, escritas, m

    def test_sem_teclado_nao_manda(self):
        codigo, escritas, _ = self._rodar(["step2", "desligar"])
        self.assertEqual((codigo, escritas), (1, []))

    def test_enter_vazio_nao_manda(self):
        codigo, escritas, _ = self._rodar(["step2", "desligar"], entrada="")
        self.assertEqual((codigo, escritas), (1, []))

    def test_sim_digitado_manda_os_dois_slots(self):
        codigo, escritas, m = self._rodar(["step2", "desligar"], entrada="sim")
        self.assertEqual((codigo, len(escritas)), (0, 2))
        self.assertEqual(m.valores[(118, 0, 0, 1253)], 0xFF)

    def test_flag_sim_manda(self):
        codigo, escritas, m = self._rodar(["tune", "509", "--sim"])
        self.assertEqual((codigo, len(escritas)), (0, 1))
        self.assertEqual(m.valores[(156, 126, 0, 962)], 509)


class TesteRevisaoPR2(unittest.TestCase):
    """Os achados da revisao do PR #2 (08/10/2026), cada um travado."""

    def test_prova_do_boot_vazio_continua_intacta(self):
        # o MIDI Monitor ficou aberto e salvou por cima dela tres vezes
        import plistlib
        with open(os.path.join(AQUI, "capturas",
                               "2026-10-08-boot-app-serial-vazio.mmon"), "rb") as f:
            p = plistlib.load(f)
        self.assertNotIn("messageData", p)
        self.assertEqual(sorted(x["name"] for x in p["streamSettings"]["spyingInputStream"]),
                         ["TR-1000", "TR-1000 CTRL"])

    def test_leitura_fora_do_que_o_app_leu_nao_sai(self):
        m = _MaquinaFalsa()
        with conexao_serial.ConexaoTR1000(porta=m) as c:
            with self.assertRaises(PermissionError):
                c.ler(999, 0, 0, 0, 5000)
            with self.assertRaises(PermissionError):
                c.ler(118, 0, 0, 1249, 200)        # passa do fim do bloco (131)
        self.assertEqual(m.recebido, [])

    def test_leituras_da_c3_estao_dentro_do_boot_do_app(self):
        for e in conexao_serial.ESCRITAS_PERMITIDAS:
            self.assertTrue(conexao_serial.leitura_permitida(*e, 1), e)

    def test_so_aperto_leitura_e_escrita_saem(self):
        with self.assertRaises(PermissionError):
            conexao_serial.conferir_pacote(tr1000_serial.POLL)
        with self.assertRaises(PermissionError):
            conexao_serial.conferir_pacote(b"\x15" * 30)
        conexao_serial.conferir_pacote(tr1000_serial.APERTO)       # nao levanta

    def test_escrita_pela_metade_avisa_o_que_ja_mudou(self):
        import io, contextlib, sessao_c3
        m = _MaquinaFalsa(confirma_ate=1)
        orig = conexao_serial.ConexaoTR1000

        class CxFalsa(orig):
            def __init__(s, nome_captura=None, **k):
                super().__init__(porta=m, relogio=_relogio_rapido(0.005))
        conexao_serial.ConexaoTR1000 = CxFalsa
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                codigo = sessao_c3.main(["step2", "desligar", "--sim"])
        finally:
            conexao_serial.ConexaoTR1000 = orig
        saida = buf.getvalue()
        self.assertEqual(codigo, 1)
        self.assertIn("JA ESCRITO: BD var A step 2, layer A", saida)
        self.assertIn("estado agora: FF A503C", saida)

    def test_tamanho_absurdo_nao_trava_o_fluxo(self):
        lixo = b"\x15" + b"\x00" * 11 + b"\xff\xff\xff\x7f"   # n = 2 GB
        prontos, resto = tr1000_serial.enquadrar(lixo + R95_REAL)
        self.assertIn(R95_REAL, prontos)
        self.assertEqual(resto, b"")

    def test_captura_comeca_pelo_S_e_no_tempo_certo(self):
        m = _MaquinaFalsa()
        with conexao_serial.ConexaoTR1000(porta=m, relogio=_relogio_rapido(0.005),
                                          registrar=True) as c:
            c.aperto()
        tempos = [r[0] for r in c.registros]
        self.assertEqual(c.registros[0][1], "S")
        self.assertEqual(tempos, sorted(tempos))

    def test_captura_do_mesmo_dia_nao_sobrescreve(self):
        import datetime
        orig = espiao.AQUI
        with tempfile.TemporaryDirectory() as tmp:
            espiao.AQUI = tmp
            try:
                os.makedirs(os.path.join(tmp, "capturas"))
                d = datetime.date(2026, 10, 8)
                a = espiao.caminho_livre("c3-x", d)
                open(a, "w").close()
                b = espiao.caminho_livre("c3-x", d)
            finally:
                espiao.AQUI = orig
        self.assertTrue(a.endswith("2026-10-08-c3-x.serlog"))
        self.assertTrue(b.endswith("2026-10-08-c3-x-2.serlog"))

    def test_usb_puxado_vira_erro_tratado(self):
        class PortaQueCai(_MaquinaFalsa):
            def ler(self, limite):
                raise OSError(6, "Device not configured")
        with conexao_serial.ConexaoTR1000(porta=PortaQueCai()) as c:
            with self.assertRaises(conexao_serial.ErroConexao):
                c.aperto()


class TesteRevisaoPR3(unittest.TestCase):
    def test_faixas_somam_e_nao_encolhem(self):
        # o App rele parametros soltos (n = 1) em blocos que ja leu inteiros
        pacs = []
        for i, n in ((112, 292), (130, 1)):
            c = tr1000_serial.carga_ler(3, 0, 0, i, n)
            pacs.append(("TX", 0, tr1000_serial.pacote_dados(tr1000_serial.CAB_LEITURA, c)))
        todas = tr1000_serial.todas_as_leituras(pacs)
        self.assertEqual(todas[(3, 0, 0)], {(112, 292), (130, 1)})
        self.assertEqual(tr1000_serial.leituras_de_bloco(pacs)[(3, 0, 0)], (112, 292))

    def test_bloco_3_inteiro_continua_lido(self):
        self.assertEqual(conexao_serial.faixa_do_bloco(3, 0, 0), (112, 292))
        self.assertTrue(conexao_serial.leitura_permitida(3, 0, 0, 112, 292))

    def test_chave_nunca_lida_e_permission_error(self):
        with self.assertRaises(PermissionError):
            conexao_serial.faixa_do_bloco(118, 130, 0)     # x fora de 0..127
        with self.assertRaises(PermissionError):
            conexao_serial.faixa_do_bloco(999, 0, 0)       # bloco que nao existe

    def test_segundos_invalido_nao_quebra(self):
        import io, contextlib, sessao_c4
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(sessao_c4.main(["estado", "--segundos"]), 1)
            self.assertEqual(sessao_c4.main(["estado", "--segundos", "8s"]), 1)
        self.assertIn("precisa de um numero", buf.getvalue())

    def test_bloco_de_steps_um_lugar_so(self):
        self.assertEqual([tr1000_serial.bloco_de_steps(v) for v in (0, 1, 11)],
                         [118, 121, 151])


class TesteSessaoC4(unittest.TestCase):
    """Leituras ao vivo dos criterios 4 e 5: so le, e le o pattern inteiro."""

    def _com_maquina(self, m, func):
        import io, contextlib
        orig = conexao_serial.ConexaoTR1000

        class CxFalsa(orig):
            def __init__(s, nome_captura=None, **k):
                super().__init__(porta=m)
        conexao_serial.ConexaoTR1000 = CxFalsa
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                func()
        finally:
            conexao_serial.ConexaoTR1000 = orig
        return buf.getvalue()

    def test_pattern_le_nome_e_grade_sem_escrever(self):
        import sessao_c4
        m = _MaquinaFalsa()
        nome = [ord(ch) for ch in "Dub Techno      "] + [12800]
        bd = [0] * 131
        for passo in (0, 4, 8, 12):
            bd[passo * 4] = bd[passo * 4 + 1] = 0xA503C
        b3 = [0] * 292
        b3[2] = b3[3] = 1                         # 1-02 e o kit dele
        b3[21], b3[36] = 2, 12200                 # 122 BPM (medido 08/10)
        m.blocos = {(3, 0, 0): b3, (116, 1, 0): nome, (118, 1, 0): bd}
        m.zeros_ok = True                 # os outros 119 blocos: vazios
        saida = self._com_maquina(m, sessao_c4.cmd_pattern)
        self.assertIn("pattern 1-02 -> x 1, tempo 122.0", saida)
        self.assertIn("pattern 'Dub Techno', tempo 128.0", saida)
        self.assertIn("BD  x... x... x... x...", saida)
        escritas = [p for p in m.recebido if tr1000_serial.carga(p)[:1] == b"\x01"]
        self.assertEqual(escritas, [])
        # 1 aperto + bloco 3 + cabecalho + 12 bancos x 10 tracks
        self.assertEqual(len(m.recebido), 1 + 1 + 1 + 120)

    def test_foto_le_os_blocos_de_kit_no_x_do_kit(self):
        # revisao do PR #21: depois de um PC de kit, [2] (kit) != [3] (pattern)
        import sessao_c4
        ks = sessao_c4.chaves_da_foto(0, 40)
        kit = [k for k in ks if k[0] not in conexao_serial.BLOCOS_DE_PATTERN
               and k[0] in conexao_serial.blocos_com_x()]
        pat = [k for k in ks if k[0] in conexao_serial.BLOCOS_DE_PATTERN]
        self.assertTrue(kit and pat)
        self.assertEqual({k[1] for k in kit}, {40})
        self.assertEqual({k[1] for k in pat}, {0})
        self.assertEqual(sessao_c4.chaves_da_foto(3), sessao_c4.chaves_da_foto(3, 3))

    def test_pattern_fora_de_0_127_nao_e_lido(self):
        import sessao_c4
        m = _MaquinaFalsa()
        b3 = [0] * 292
        b3[3] = 130                               # fora de 0..127: nao existe
        m.blocos = {(3, 0, 0): b3}
        saida = self._com_maquina(m, sessao_c4.cmd_pattern)
        self.assertIn("fora do que se pode ler", saida)
        self.assertEqual(len(m.recebido), 1 + 1)  # aperto + bloco 3, mais nada

    def test_x_do_pattern_medido(self):
        # boot-1-02 e boot-2-01 (08/10/2026): o App leu os blocos de pattern
        # com x = 1 e x = 16, e o bloco 3 [2] trazia o mesmo numero
        self.assertEqual(tr1000_serial.nome_do_pattern(0), "1-01")
        self.assertEqual(tr1000_serial.nome_do_pattern(1), "1-02")
        self.assertEqual(tr1000_serial.nome_do_pattern(16), "2-01")
        for x in (0, 1, 16):
            self.assertIn((116, x, 0), conexao_serial.leituras_do_app())
        for cap, x in (("2026-10-08-boot-1-02.serlog", 1), ("2026-10-08-boot-2-01.serlog", 16)):
            v = tr1000_serial.ultimos_valores(tr1000_serial.pacotes(
                tr1000_serial.ler_serlog(os.path.join(AQUI, "capturas", cap))))
            self.assertEqual(v[(3, 0, 0)][tr1000_serial.OFF_PATTERN_GLOBAL], x)

    def test_mudancas_so_o_que_muda(self):
        import sessao_c4
        amostras = [(0.0, {(3, 7): 0, (3, 8): 5}), (0.1, {(3, 7): 1, (3, 8): 5}),
                    (0.2, {(3, 7): 1, (3, 8): 5}), (0.3, {(3, 7): 2, (3, 8): 5})]
        self.assertEqual(sessao_c4.mudancas(amostras),
                         {(3, 7): [(0.0, 0), (0.1, 1), (0.3, 2)]})

    def test_nao_ha_escrita_no_arquivo(self):
        with open(os.path.join(AQUI, "sessao_c4.py")) as f:
            fonte = f.read()
        self.assertNotIn(".escrever(", fonte)
        self.assertNotIn("pacote_escrita", fonte)


class _PortaLP:
    """Launchpad de mentira: a saida guarda o que foi mandado; a entrada
    entrega uma vez o que o teste enfileirou."""

    def __init__(self, entrada=()):
        self.enviado, self.fila = [], list(entrada)

    def send(self, msg):
        self.enviado.append(msg)

    def iter_pending(self):
        f, self.fila = self.fila, []
        return f

    def close(self):
        pass


# geometria real do learn no tr8s-grid (o mesmo par de aparelhos): o esquerdo
# girado 90 graus, o direito em pe
GEO = {"E": {"origem": 88, "passo_col": -10, "passo_lin": -1},
       "D": {"origem": 81, "passo_col": 1, "passo_lin": -10}}


def motor_cru(maquina=None):
    """Um Motor sem __init__ (sem abrir porta nenhuma), com Launchpad e
    maquina falsos - o padrao motor_cru() do tr8s-grid."""
    import threading, queue
    m = object.__new__(motor.Motor)
    m.log = lambda *a: None
    m.lock = threading.RLock()
    m.fila_cmd = queue.Queue()
    m.cache = {}
    m.geo = GEO
    m.lp_in = {"E": _PortaLP(), "D": _PortaLP()}
    m.lp_out = {"E": _PortaLP(), "D": _PortaLP()}
    m.maquina = maquina or _MaquinaFalsa()
    m.maquina.zeros_ok = True
    m.conexao = conexao_serial.ConexaoTR1000(porta=m.maquina)
    m.conexao.__enter__()
    m.x_pattern = 0
    m.modo_geral = motor.MODO_ON
    # o Program Change (PTN e kit) cai aqui, nunca numa porta MIDI de verdade
    m.pc_out = _PortaLP()
    m.pc_out.bytes = []
    m.pc_out.send_bytes = m.pc_out.bytes.append
    for tr in range(10):
        m.cache[(0, tr)] = [0] * 131
    return m


def _escritas(maq):
    import struct
    out = []
    for p in maq.recebido:
        c = tr1000_serial.carga(p)
        if c[:1] == b"\x01":
            out.append(struct.unpack_from("<HHHHI", c, 1))
    return out


class TesteRevisaoPR4(unittest.TestCase):
    def test_conexao_sem_captura_nao_guarda_nada(self):
        m = _MaquinaFalsa()
        with conexao_serial.ConexaoTR1000(porta=m) as c:
            c.aperto()
        self.assertEqual(c.registros, [])

    def test_leitura_recusada_nao_derruba_o_tick(self):
        maq = _MaquinaFalsa()
        b3 = [0] * 292
        b3[3] = 130                                    # fora de 0..127
        maq.blocos = {(3, 0, 0): b3}
        m = motor_cru(maq)
        m.proxima_releitura = 0
        m.tick()                                       # nao pode levantar
        self.assertEqual(m.x_pattern, 0)

    def test_variacao_que_nao_le_nao_troca(self):
        m = motor_cru()
        def falha(*a):
            raise conexao_serial.ErroConexao("sem resposta")
        m._ler = falha
        m.executar("variacao", 2)
        self.assertEqual(m.variacao, 0)

    def test_start_sem_stop_limpa_a_coluna_velha(self):
        import mido
        m = motor_cru()
        m.tocando, m.passo = True, 9
        pintadas = []
        m.pintar_coluna = pintadas.append
        m.clk = _PortaLP([mido.Message("start")])
        m._ler_clock()
        self.assertIn(9, pintadas)
        self.assertEqual(m.passo, 0)

    def test_o_sexto_pulso_ainda_e_do_step_0(self):
        import mido
        m = motor_cru()
        m.clk = _PortaLP([mido.Message("start")] + [mido.Message("clock")] * 6)
        m._ler_clock()
        self.assertEqual(m.passo, 0)
        m.clk.fila = [mido.Message("clock")]
        m._ler_clock()
        self.assertEqual(m.passo, 1)


class TesteNota(unittest.TestCase):
    def test_reproduz_os_valores_lidos(self):
        # lidos na S0 e no boot-1-02 (08/10/2026)
        for vel, valor in ((80, 0xA503C), (90, 0xA5A3C), (66, 0xA423C),
                           (74, 0xA4A3C), (88, 0xA583C)):
            self.assertEqual(tr1000_serial.nota(vel), valor)
            self.assertEqual(tr1000_serial.velocidade(valor), vel)
            self.assertTrue(tr1000_serial.eh_nota(valor))

    def test_fora_da_forma(self):
        for v in (0, 0xFF, 0xA503D, 0xB503C, 0xA003C):
            self.assertFalse(tr1000_serial.eh_nota(v), hex(v))
        with self.assertRaises(ValueError):
            tr1000_serial.nota(0)


class TestePortoesDaFase1(unittest.TestCase):
    """A escrita do grid (decisao do Luan, 08/10/2026): so steps, layers A/B."""

    def test_regra_da_escrita(self):
        ok = conexao_serial.escrita_permitida
        n = tr1000_serial.nota(127)
        self.assertTrue(ok(118, 0, 0, 1253, 0xFF))            # BD var A step 2 A
        self.assertTrue(ok(118, 127, 9, 1249 + 60 + 1, n))    # RC, step 16, B
        self.assertTrue(ok(151, 16, 3, 1249, n))              # Fill 4
        self.assertFalse(ok(118, 0, 0, 1251, n))              # slot 2
        self.assertFalse(ok(118, 0, 10, 1249, n))             # track 11
        self.assertFalse(ok(118, 128, 0, 1249, n))            # pattern 129
        self.assertFalse(ok(118, 0, 0, 1249 + 64, n))         # alem do step 16
        self.assertFalse(ok(119, 0, 0, 1249, n))              # bloco de motion
        self.assertFalse(ok(116, 0, 0, 988, n))               # cabecalho
        self.assertFalse(ok(118, 0, 0, 1249, 0))              # vazio nao: so pausa
        self.assertFalse(ok(118, 0, 0, 1249, 0xA503D))        # forma estranha
        self.assertTrue(ok(156, 126, 0, 962, 509))            # a C3 continua

    def test_leitura_de_qualquer_pattern(self):
        ok = conexao_serial.leitura_permitida
        self.assertTrue(ok(118, 127, 9, 1249, 131))
        self.assertTrue(ok(116, 77, 0, 988, 248))
        self.assertFalse(ok(118, 128, 0, 1249, 131))
        self.assertFalse(ok(3, 5, 0, 112, 292))               # so pattern generaliza


class TesteMotor(unittest.TestCase):
    def test_pads_ida_e_volta_nos_dois_aparelhos(self):
        m = motor_cru()
        for dev in ("E", "D"):
            for l in range(8):
                for c in range(8):
                    self.assertEqual(m._decodificar(dev, m.nota_de(dev, l, c)), (l, c))

    def test_toque_liga_e_desliga_os_dois_layers(self):
        m = motor_cru()
        m.alternar(0, 1)                                   # BD, step 2
        n80 = tr1000_serial.nota(80)
        self.assertEqual(_escritas(m.maquina),
                         [(118, 0, 0, 1253, n80), (118, 0, 0, 1254, n80)])
        self.assertEqual(m.slots(0, 1)[:2], [n80, n80])
        m.maquina.recebido.clear()
        m.alternar(0, 1)                                   # de novo: desliga
        self.assertEqual(_escritas(m.maquina),
                         [(118, 0, 0, 1253, 0xFF), (118, 0, 0, 1254, 0xFF)])

    def test_outra_velocity_reescreve_em_vez_de_desligar(self):
        m = motor_cru()
        m.alternar(0, 0)
        m.vel_idx = 4                                      # 66
        m.maquina.recebido.clear()
        m.alternar(0, 0)
        n66 = tr1000_serial.nota(66)
        self.assertEqual([e[4] for e in _escritas(m.maquina)], [n66, n66])

    def test_track_simples_so_slot_0_e_layer_b(self):
        m = motor_cru()
        m.alternar(6, 3)                                   # CH, step 4
        self.assertEqual([e[3] for e in _escritas(m.maquina)], [1249 + 12])
        m.maquina.recebido.clear()
        m.modo_layer = "B"
        m.alternar(1, 4)                                   # SD, step 5, so B
        self.assertEqual([e[2:4] for e in _escritas(m.maquina)], [(1, 1249 + 16 + 1)])

    def test_bancos_trocam_so_as_linhas_5_e_6(self):
        m = motor_cru()
        m.executar("banco", 2)                             # ▼ CC·RC
        self.assertEqual(m.banco, 2)
        m.alternar(4, 0)                                   # linha 5 = CC
        m.alternar(5, 0)                                   # linha 6 = RC
        m.alternar(0, 0)                                   # linha 1 = BD, nos dois
        self.assertEqual([e[2] for e in _escritas(m.maquina)], [8, 9, 0, 0])
        m.executar("banco", 1)
        m.maquina.recebido.clear()
        m.alternar(4, 0)                                   # linha 5 = RS
        self.assertEqual({e[2] for e in _escritas(m.maquina)}, {4})

    def test_coluna_lateral_e_o_mute_da_linha(self):
        import mido
        m = motor_cru()
        m.maquina.valores[(3, 0, 0, 112 + 12)] = 0         # ninguem mutado
        m.banco = 2
        m.lp_in["E"].fila = [mido.Message("control_change", control=94, value=127)]
        m._ler_pads()                                      # 5a de cima (98..94) = CC
        self.assertEqual(_escritas(m.maquina), [(3, 0, 0, 124, 1 << 8)])
        self.assertEqual(m.mudo_mascara, 1 << 8)

    def test_alt_aparece_roxo_e_a_tela_liga(self):
        m = motor_cru()
        m.cache[(0, 4)][8] = 0x8A503C                      # RS step 3 com ALT (c5)
        self.assertEqual(m.cor_do_step(4, 2), launchpad.COR_ALT)
        m.definir_alt(4, 5, True)                          # step 6 vazio: nota + ALT
        self.assertEqual(_escritas(m.maquina)[-1][4], tr1000_serial.nota(80) | campos.BIT_ALT)
        m.definir_alt(0, 5, True)                          # BD nao tem ALT
        self.assertEqual(len(_escritas(m.maquina)), 1)

    def test_campos_do_step_pela_tela(self):
        m = motor_cru()
        m.definir_campo_step(1, 3, "prob", 50)
        m.definir_campo_step(1, 3, "start", -100)
        self.assertEqual(_escritas(m.maquina), [(118, 0, 1, 1249 + 67, 50),
                                                (118, 0, 1, 1249 + 117, 0xFFFFFF9C)])
        self.assertEqual(m.campos_do_step(1, 3)["start"], -100)
        self.assertEqual(m.campos_do_step(1, 3)["prob"], 50)

    def test_cabecalho_e_performance_pela_tela(self):
        m = motor_cru()
        m.cab = [0] * 248
        m.definir_variacoes(3); m.definir_scale(3); m.definir_fill(1)
        m.definir_extremos_track(1, 2, 7)
        m.definir_loop(True); m.definir_loop(True, step=4)
        self.assertEqual(_escritas(m.maquina), [
            (116, 0, 0, 1006, 3), (116, 0, 0, 1024, 3), (116, 0, 0, 1107, 1),
            (116, 0, 0, 1073, 2), (116, 0, 0, 1084, 7), (116, 0, 0, 1095, 1),
            (3, 0, 0, 262, 1), (3, 0, 0, 267, 1)])

    def test_definir_param_pela_tela_solta_o_pickup(self):
        m = motor_com_knobs()
        girar(m, "bd.pan", 0, 64)
        m.definir_param("bd.pan", 1000)
        self.assertEqual(_escritas(m.maquina)[-1], (13, 0, 0, 556, 1000))
        self.assertNotIn("bd.pan", m.pickup.estado)        # o knob pega no caminho de novo
        m.definir_param("bd.pan", 1001)                    # fora da faixa: nada sai
        self.assertEqual(_escritas(m.maquina)[-1], (13, 0, 0, 556, 1000))
        m.definir_param("rota.rc", 0)                      # a Routing Matrix
        self.assertEqual(_escritas(m.maquina)[-1], (13, 0, 9, 559, 0))

    def test_estado_vira_json(self):
        import json
        m = motor_cru()
        m.cab = [0] * 248
        m.cache[(0, 0)][0] = tr1000_serial.nota(80)
        e = m.estado()
        json.dumps(e)
        self.assertTrue(e["grade"][0][0]["a"])
        self.assertEqual(len(e["grade"]), 10)
        self.assertEqual(len(e["mudos"]), 10)

    def test_ler_kit_le_cada_parametro(self):
        m = motor_cru()
        m.x_kit = 0
        m.ler_kit()
        self.assertIn("bd.gain", m.kit_valores)
        self.assertNotIn("mfx.p1", m.kit_valores)           # MFX em BYPASS: sem parametro
        self.assertIn("rota.ext", m.kit_valores)
        m.maquina.valores[(7, 0, 0, 2512)] = 1              # CRUSHER
        m.ler_kit()
        self.assertIn("mfx.p1", m.kit_valores)

    def test_revisao_pr7_clique_repinta_alt_e_kit(self):
        m = motor_cru()
        m.alternar_step(8, 2)                              # CC, fora do banco atual
        self.assertEqual(_escritas(m.maquina)[0][2], 8)
        self.assertEqual(m.banco, 1)                       # o banco nao mudou
        self.assertTrue(any(msg.type == "sysex" for msg in m.lp_out["E"].enviado))  # repintou
        m.maquina.recebido.clear()
        m.definir_alt(4, 9, False)                         # tirar ALT de um step vazio
        self.assertEqual(_escritas(m.maquina), [])         # nao liga nota nenhuma
        m.x_kit = 0

        def caiu(*a):
            raise conexao_serial.ErroConexao("sem resposta")
        lidos = []
        m._ler = lambda *a: (lidos.append(a), caiu())[1]
        m.ler_kit()
        self.assertEqual(len(lidos), 1)                    # para na primeira falha

    def test_sem_launchpads_o_motor_funciona(self):
        m = motor_cru()
        m.lp_in, m.lp_out = {}, {}
        m.alternar(0, 0)
        m.pintar(); m.pintar_botoes(); m._ler_pads()
        self.assertEqual(len(_escritas(m.maquina)), 2)

    def test_cores_espelham_o_painel(self):
        m = motor_cru()
        F, n, f = 0xFF, 0xA503C, 0xA423C
        m.cache[(0, 1)][0:4] = [n, n, F, F]                # vermelho
        m.cache[(0, 1)][4:8] = [F, n, 0, 0]                # so B: verde
        m.cache[(0, 1)][8:12] = [f, f, F, F]               # fraco
        m.cache[(0, 1)][12:16] = [F, F, F, F]              # pausa: apagado
        cores = [m.cor_do_step(1, s) for s in range(5)]
        import launchpad as lp
        self.assertEqual(cores, [lp.COR_FORTE, lp.COR_B, lp.COR_FRACA,
                                 lp.COR_OFF, lp.COR_TEMPO])

    def test_clock_so_anda_depois_do_start(self):
        import mido
        m = motor_cru()
        m.clk = _PortaLP([mido.Message("clock")] * 12)
        m._ler_clock()
        self.assertEqual((m.tocando, m.passo), (False, -1))   # parada: ignora
        m.clk.fila = [mido.Message("start")] + [mido.Message("clock")] * 13
        m._ler_clock()
        self.assertEqual((m.tocando, m.passo), (True, 2))     # 13 // 6
        m.clk.fila = [mido.Message("clock")] * (6 * 14)
        m._ler_clock()
        self.assertEqual(m.passo, 0)                          # deu a volta em 16
        m.clk.fila = [mido.Message("stop")]
        m._ler_clock()
        self.assertEqual((m.tocando, m.passo), (False, -1))

    def test_troca_de_pattern_no_painel_rele_com_o_novo_x(self):
        maq = _MaquinaFalsa()
        b3 = [0] * 292
        b3[2] = b3[3] = 16                                    # 2-01 e o kit dele
        maq.blocos = {(3, 0, 0): b3}
        m = motor_cru(maq)
        self.assertTrue(m.reler())
        self.assertEqual(m.x_pattern, 16)
        lidos = {tr1000_serial.carga(p)[1:7] for p in maq.recebido
                 if tr1000_serial.carga(p)[:1] == b"\x82"}
        import struct
        self.assertIn(struct.pack("<HHH", 118, 16, 9), lidos)

    def test_pad_no_hardware_vira_escrita(self):
        import mido
        m = motor_cru()
        nota_pad = m.nota_de("D", 0, 3)                       # direito: step 12
        m.lp_in["D"].fila = [mido.Message("note_on", note=nota_pad, velocity=100)]
        m._ler_pads()
        self.assertEqual([e[3] for e in _escritas(m.maquina)], [1249 + 44, 1249 + 45])

    def test_botoes(self):
        import mido
        m = motor_cru()
        m.lp_in["E"].fila = [mido.Message("control_change", control=79, value=127)]
        m.lp_in["D"].fila = [mido.Message("control_change", control=19, value=127),
                             mido.Message("control_change", control=95, value=127)]
        m._ler_pads()
        self.assertEqual((m.variacao, m.vel_idx, m.modo_layer), (1, 7, "B"))


class TesteControladorasMapear(unittest.TestCase):
    def test_rotulos_das_placas(self):
        # fotos de 09/10/2026: 24 + 50 knobs, sem id repetido
        self.assertEqual(len(controladoras.ROTULOS_MC24), 24)
        self.assertEqual(len(controladoras.ROTULOS_MC50), 50)
        ids = [i for rs in controladoras.ROTULOS.values() for i, _ in rs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(controladoras.ROTULOS_MC50[0], ("bd.gain", "BD GAIN"))
        self.assertEqual(controladoras.ROTULOS_MC50[-1], ("rc.lfo", "RC LFO DTH"))

    def test_tipo_do_knob(self):
        d = controladoras.detectar_tipo
        self.assertEqual(d(range(30, 90)), "absoluto")
        self.assertEqual(d([1, 1, 2, 1, 127, 127, 126]), "relativo")
        self.assertEqual(d([65, 65, 66, 65, 63, 63, 62]), "relativo")
        self.assertEqual(d([127, 127, 127]), "absoluto")       # potenciometro no fim

    def test_chave_dominante_e_recusa_o_ja_mapeado(self):
        evs = [("MC-24", 0, 20, v) for v in (10, 11, 12)] + [("MC-24", 0, 21, 5)]
        self.assertEqual(controladoras.chave_dominante(evs), ("MC-24", 0, 20))
        self.assertIsNone(controladoras.chave_dominante(evs, {("MC-24", 0, 20)}))
        self.assertIsNone(controladoras.chave_dominante(evs[:2]))   # pouco: ruido

    def test_sequencia_oferece_o_proximo_cc(self):
        ids = ["a", "b", "c", "d"]
        knobs = {i: dict(porta="MC-24", canal=0, cc=20 + n) for n, i in enumerate(ids)}
        self.assertEqual(controladoras.sequencia(knobs, ids), ("MC-24", 0, 24))
        knobs["d"]["cc"] = 40
        self.assertIsNone(controladoras.sequencia(knobs, ids))
        self.assertIsNone(controladoras.sequencia(knobs, ids[:3]))

    def test_resumo_do_giro(self):
        self.assertIn("faixa inteira", controladoras.resumo_do_giro([60, 0, 127, 30]))
        self.assertNotIn("faixa inteira", controladoras.resumo_do_giro([10, 90]))
        self.assertEqual(controladoras.resumo_do_giro([]), "nada")

    def test_mapa_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = os.path.join(tmp, "m", "controladoras.json")
            m = controladoras.carregar_mapa(c)
            m["knobs"]["bd.gain"] = dict(porta="CM-MC50", canal=0, cc=1,
                                         tipo="absoluto", palpite=False)
            controladoras.salvar_mapa(m, c)
            m2 = controladoras.carregar_mapa(c)
        self.assertEqual(controladoras.indice_reverso(m2), {("CM-MC50", 0, 1): "bd.gain"})


def _mapa_falso(faixa=(0, 127)):
    """Um knob por rotulo, canal 1, CC na ordem das placas (o real fica no
    mapas/, que e do hardware do Luan)."""
    knobs = {}
    for porta, rotulos in controladoras.ROTULOS.items():
        for cc, (i, _) in enumerate(rotulos):
            knobs[i] = dict(porta=porta, canal=0, cc=cc, tipo="absoluto",
                            palpite=False, faixa=list(faixa))
    return {"versao": 1, "knobs": knobs}


def motor_com_knobs(maq=None, faixa=(0, 127)):
    m = motor_cru(maq)
    m.x_kit = 0
    mapa = _mapa_falso(faixa)
    m.ctl = object.__new__(controladoras.Controladoras)
    m.ctl.mapa, m.ctl.rev = mapa, controladoras.indice_reverso(mapa)
    m.ctl.portas = {"MC-24": _PortaLP(), "CM-MC50": _PortaLP()}
    m.log_visto = []
    m.log = m.log_visto.append
    m.pickup = m.novo_pickup(mapa)
    m.agora = 100.0
    return m


def girar(m, id, *ccs, num_tick=False):
    """Os CCs de um knob, um por tick do motor (o relogio anda 1 s por tick),
    ou todos num tick so."""
    import mido
    k = m.ctl.mapa["knobs"][id]
    for lote in ([ccs] if num_tick else [[v] for v in ccs]):
        m.ctl.portas[k["porta"]].fila += [
            mido.Message("control_change", channel=k["canal"], control=k["cc"], value=v)
            for v in lote]
        m.agora += 1
        m._ler_controladoras(m.agora)


class TesteControladorasNoMotor(unittest.TestCase):
    """B5: os knobs escrevendo na maquina - pickup, juntar escritas, type."""

    def test_ler_entrega_so_o_ultimo_de_cada_knob(self):
        import mido
        m = motor_com_knobs()
        cc_pan = m.ctl.mapa["knobs"]["bd.pan"]["cc"]
        m.ctl.portas["CM-MC50"].fila = [
            mido.Message("control_change", channel=0, control=cc_pan, value=v)
            for v in (1, 2, 3)] + [
            mido.Message("control_change", channel=9, control=cc_pan, value=9),  # outro canal
            mido.Message("note_on", note=1)]
        self.assertEqual(m.ctl.ler(), {"bd.pan": 3})

    def test_pickup_so_escreve_depois_de_cruzar_o_valor_da_maquina(self):
        maq = _MaquinaFalsa()
        maq.valores[(13, 0, 0, 556)] = 500                 # BD PAN no meio
        m = motor_com_knobs(maq)
        girar(m, "bd.pan", 0)
        girar(m, "bd.pan", 30)                             # 236: ainda longe
        self.assertEqual(_escritas(maq), [])
        girar(m, "bd.pan", 70)                             # 551: passou do 500
        self.assertEqual(_escritas(maq), [(13, 0, 0, 556, 551)])

    def test_perto_do_valor_pega_de_cara(self):
        maq = _MaquinaFalsa()
        maq.valores[(13, 0, 9, 557)] = 500                 # RC RVB SND
        m = motor_com_knobs(maq)
        girar(m, "rc.rvb", 64)                             # 504: a um passo (8)
        self.assertEqual(_escritas(maq), [(13, 0, 9, 557, 504)])

    def test_cinquenta_mensagens_num_tick_viram_uma_escrita(self):
        maq = _MaquinaFalsa()
        m = motor_com_knobs(maq)                           # maquina em 0
        girar(m, "sd.dly", 0)                              # pega no 0, nada a escrever
        girar(m, "sd.dly", *range(50, 100), num_tick=True)
        self.assertEqual(_escritas(maq), [(13, 0, 1, 558, 780)])  # so o 99

    def test_escritas_no_maximo_a_cada_30_ms(self):
        maq = _MaquinaFalsa()
        m = motor_com_knobs(maq)
        girar(m, "bd.gain", 0, 10)
        m.agora += 0.01 - 1                                # o proximo tick: +10 ms
        girar(m, "bd.gain", 20)
        self.assertEqual(len(_escritas(maq)), 1)           # o 20 espera
        m._ler_controladoras(m.agora + 0.05)
        self.assertEqual(_escritas(maq)[-1], (116, 0, 0, 1014, 104))

    def test_troca_de_pattern_solta_os_knobs(self):
        maq = _MaquinaFalsa()
        b3 = [0] * 292
        maq.blocos = {(3, 0, 0): b3}
        m = motor_com_knobs(maq)
        girar(m, "bd.pan", 0, 64)
        self.assertTrue(m.pickup.estado["bd.pan"]["pego"])
        b3[2] = b3[3] = b3[4] = 16                         # o painel foi para 2-01
        m.reler()
        self.assertEqual((m.x_pattern, m.x_kit), (16, 16))
        self.assertEqual(m.pickup.estado, {})
        maq.valores[(13, 16, 0, 556)] = 1000
        n = len(_escritas(maq))
        girar(m, "bd.pan", 10)                             # longe do 1000 do kit novo
        self.assertEqual(len(_escritas(maq)), n)

    def test_pc_de_kit_muda_so_o_2_e_o_pattern_fica(self):
        # 15/10/2026: o PC de kit 40 no 1-01 deu [2..4] = [40, 0, 0], e o
        # painel ficou em 1-01 - o [2] e o kit, o [3] o pattern
        maq = _MaquinaFalsa()
        b3 = [0] * 292
        maq.blocos = {(3, 0, 0): b3}
        m = motor_com_knobs(maq)
        m.reler()
        b3[2] = 40
        m.reler()
        self.assertEqual((m.x_pattern, m.x_kit), (0, 40))
        b3[2] = 100                                        # kit sem nome: parado
        m.reler()
        self.assertIsNone(m.x_kit)
        b3[2] = 40
        m.reler()
        maq.valores[(13, 40, 0, 556)] = 64
        girar(m, "bd.pan", 0, 64)                          # o kit 40 e o enderecado
        self.assertTrue(_escritas(maq))
        self.assertEqual({x for _b, x, *_ in _escritas(maq)}, {40})

    def test_mfx_segue_o_type_e_o_sync_da_maquina(self):
        maq = _MaquinaFalsa()
        maq.valores[(7, 0, 0, 2512)] = 6                   # FLANGER
        maq.valores[(7, 0, 0, 2561)] = 1                   # SYNC ON
        m = motor_com_knobs(maq)
        girar(m, "mfx.p2", 0, 10)                          # STEP com SYNC ON
        self.assertEqual(_escritas(maq), [(7, 0, 0, 2564, 20)])
        maq.valores[(7, 0, 0, 2561)] = 0                   # SYNC OFF no painel
        m.pickup.reconferir()                              # (a releitura de 0,5 s)
        girar(m, "mfx.p2", 12)                             # outro indice: pickup de novo
        self.assertEqual(len(_escritas(maq)), 1)
        girar(m, "mfx.p2", 0)                              # cruzou o 0 do 2557
        girar(m, "mfx.p2", 30)
        self.assertEqual(_escritas(maq)[-1], (7, 0, 0, 2557, 60))

    def test_o_knob_de_type_muda_o_que_os_outros_escrevem(self):
        maq = _MaquinaFalsa()
        m = motor_com_knobs(maq)                           # MFX em BYPASS (0)
        girar(m, "mfx.type", 0, 20)                        # 20 * 18 / 127 = 3: LOOPER
        self.assertEqual(_escritas(maq), [(7, 0, 0, 2512, 3)])
        self.assertEqual(m.pickup.seletores["mfx.type"], 3)
        self.assertIn("mfx.type: DJFX LOOPER", m.log_visto)
        girar(m, "mfx.p2", 0, 64)                          # SPEED do LOOPER
        self.assertEqual(_escritas(maq)[-1], (7, 0, 0, 2546, 101))

    def test_type_sem_entrada_deixa_o_knob_parado(self):
        maq = _MaquinaFalsa()
        maq.valores[(7, 0, 0, 2512)] = 1                   # CRUSHER: 3 parametros
        m = motor_com_knobs(maq)
        girar(m, "mfx.p5", 0, 64)
        self.assertEqual(_escritas(maq), [])
        self.assertNotIn("mfx.p5", m.pickup.estado)

    def test_escrita_que_falha_solta_o_knob(self):
        maq = _MaquinaFalsa()
        maq.valores[(22, 0, 0, 606)] = 1000                # LFO DTH do BD no centro
        m = motor_com_knobs(maq)

        def recusa(*a):
            raise PermissionError("teste")
        m.pickup.escrever = recusa
        girar(m, "bd.lfo", 64)                             # 1004: pega, tenta, falha
        self.assertNotIn("bd.lfo", m.pickup.estado)

    def test_edicao_no_painel_solta_o_knob_pego(self):
        maq = _MaquinaFalsa()
        maq.valores[(5, 0, 0, 2371)] = 300                 # REVERB TIME
        m = motor_com_knobs(maq)
        girar(m, "reverb.time", 38)                        # 299: pega
        self.assertTrue(m.pickup.estado["reverb.time"]["pego"])
        maq.valores[(5, 0, 0, 2371)] = 800                 # o Luan mexeu no painel
        m.pickup.reconferir()                              # (a releitura de 0,5 s)
        n = len(_escritas(maq))
        girar(m, "reverb.time", 40)                        # 315: sem pular para ele
        self.assertEqual(len(_escritas(maq)), n)
        self.assertFalse(m.pickup.estado["reverb.time"]["pego"])
        girar(m, "reverb.time", 102, 104)                  # 803: cruzou o 800
        self.assertEqual(_escritas(maq)[-1], (5, 0, 0, 2371, 819))

    def test_sem_edicao_no_painel_o_knob_continua_pego(self):
        maq = _MaquinaFalsa()
        m = motor_com_knobs(maq)
        girar(m, "reverb.time", 0, 10)                     # pega no 0, escreve 79
        m.pickup.reconferir()
        girar(m, "reverb.time", 20)
        self.assertEqual(_escritas(maq)[-1], (5, 0, 0, 2371, 157))

    def test_maquina_que_nao_responde_para_os_knobs_um_tempo(self):
        m = motor_com_knobs()
        lidos = []

        def ler(*a):
            lidos.append(a)
            raise conexao_serial.ErroConexao("sem resposta")
        m.pickup.ler = ler
        girar(m, "bd.pan", 10)
        girar(m, "sd.pan", 10)                             # +1 s: ainda parado
        self.assertEqual(len(lidos), 1)                    # uma espera, nao uma por knob
        girar(m, "sd.pan", 10)                             # +2 s: tenta de novo
        self.assertEqual(len(lidos), 2)

    def test_mapa_corrompido_nao_derruba_o_grid(self):
        import unittest.mock as um
        logs = []
        with um.patch.object(motor, "EntradaMIDI", lambda *a: _PortaLP()), \
             um.patch.object(motor, "SaidaMIDI", lambda *a: _PortaLP()), \
             um.patch.object(controladoras, "carregar_mapa",
                             side_effect=ValueError("json truncado")):
            cfg = {lado: {"in_idx": 0, "out_idx": 0, **GEO[d]}
                   for d, lado in (("E", "esquerdo"), ("D", "direito"))}
            m = motor.Motor(cfg, log=logs.append)
        self.assertIsNone(m.ctl)
        self.assertIsNone(m.pickup)
        self.assertTrue(any("controladoras desligadas" in l for l in logs))

    def test_faixa_do_knob_que_para_em_125_cobre_a_faixa(self):
        maq = _MaquinaFalsa()
        m = motor_com_knobs(maq, faixa=(0, 125))
        girar(m, "reverb.type", 0, 125)
        self.assertEqual(_escritas(maq)[-1], (5, 0, 0, 2368, 5))

    def test_sem_controladoras_o_tick_roda(self):
        m = motor_cru()
        m.proxima_releitura = float("inf")
        m.tick()                                           # ctl None: nada quebra

    def test_leitura_dos_parametros_em_outro_kit(self):
        ok = conexao_serial.leitura_permitida
        self.assertTrue(ok(7, 5, 0, 2564, 1))              # STEP do FLANGER, kit 6
        self.assertTrue(ok(6, 16, 0, 2429, 1))             # DELAY: SYNC TIME
        self.assertTrue(ok(112, 3, 0, 606, 1))             # LFO DTH do RC
        self.assertFalse(ok(7, 5, 0, 2555, 1))             # o App nunca leu
        self.assertFalse(ok(7, 128, 0, 2564, 1))           # x fora de 0..127


class TesteManterViva(unittest.TestCase):
    """A maquina desiste da sessao em 1-3 s sem pedido (C5, 10/10/2026)."""

    def test_perguntar_le_o_bloco_3_enquanto_espera(self):
        import struct
        maq = _MaquinaFalsa()
        maq.zeros_ok = True

        class Teclado:
            def isatty(self): return True
            def readline(self): return "sim\n"
        rodadas = iter([([], [], []), ([], [], []), (["pronto"], [], [])])
        orig = conexao_serial.select.select
        conexao_serial.select.select = lambda r, w, x, t: (
            next(rodadas) if r and isinstance(r[0], Teclado) else orig(r, w, x, t))
        try:
            with conexao_serial.ConexaoTR1000(porta=maq) as c:
                c.aperto()
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(c.perguntar("? ", Teclado()), "sim")
        finally:
            conexao_serial.select.select = orig
        lidos = [struct.unpack_from("<HHHHH", tr1000_serial.carga(p), 1)
                 for p in maq.recebido if tr1000_serial.carga(p)[:1] == b"\x82"]
        self.assertEqual(len(lidos), 2)                    # um por segundo de espera
        self.assertEqual({l[0] for l in lidos}, {3})
        self.assertLessEqual(conexao_serial.MANTER_VIVA_A_CADA, 1.0)


class TesteFoto(unittest.TestCase):
    """Fase 2, passo 1: a foto (tudo que o App le no boot) e o diff."""

    def _lidos(self, maq):
        import struct
        return [struct.unpack_from("<HHHHH", tr1000_serial.carga(p), 1)
                for p in maq.recebido if tr1000_serial.carga(p)[:1] == b"\x82"]

    def test_foto_le_no_x_do_pattern_atual_e_o_sistema_no_0(self):
        import sessao_c4
        maq = _MaquinaFalsa()
        maq.zeros_ok = True
        b3 = [0] * 292
        b3[2] = b3[3] = b3[4] = 16                         # 2-01
        maq.blocos = {(3, 0, 0): b3}
        with conexao_serial.ConexaoTR1000(porta=maq) as c:  # o portao confere tudo
            c.aperto()
            nome, x, vals = sessao_c4.tirar_foto(c)
        self.assertEqual((nome, x), ("2-01", 16))
        lidos = self._lidos(maq)
        self.assertEqual(len(lidos), len(vals) + 1)
        xs = {b: x for b, x, y, i, k in lidos[1:]}
        self.assertEqual(xs[116], 16)                      # cabecalho do pattern
        self.assertEqual(xs[118], 16)                      # steps var A
        self.assertEqual(xs[5], 16)                        # reverb (kit)
        self.assertEqual(xs[3], 0)                         # o estado: sistema
        self.assertNotIn(b"\x01", {tr1000_serial.carga(p)[:1] for p in maq.recebido})
        self.assertEqual(len({(b, y) for b, x, y, i, k in lidos[1:]}), len(lidos) - 1)

    def test_piso_de_ruido_e_diff(self):
        import sessao_c4
        f1 = {(3, 0, 0): [1, 2, 3], (118, 0, 1): [0] * 80}
        f2 = {(3, 0, 0): [1, 9, 3], (118, 0, 1): [0] * 80}
        ruido = sessao_c4.piso_de_ruido([f1, f2])
        self.assertEqual(ruido, {(3, 0, 0, 1)})
        f3 = {(3, 0, 0): [1, 7, 3], (118, 0, 1): [0] * 64 + [50] + [0] * 15}
        linhas, n = tr1000_serial.linhas_do_diff(f2, f3, ruido)
        self.assertEqual(n, 1)                             # o [1] do bloco 3 e ruido
        self.assertIn("steps var A, SD", linhas[0])
        self.assertIn("[ 64] 0 -> 32", linhas[1])

    def test_gestos_tem_ida_e_volta(self):
        import sessao_c4
        for lista in (sessao_c4.GESTOS, sessao_c4.GESTOS_C5B, sessao_c4.GESTOS_C5C):
            ids = [g[0] for g in lista]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue(all(len(g) in (3, 4) and g[1] and g[2] for g in lista))
            self.assertTrue(all(g[3] == "serie" for g in lista if len(g) == 4))

    def test_mudancas_de(self):
        import sessao_c4
        a = {(118, 0, 1): [0] * 120}
        b = {(118, 0, 1): [0] * 82 + [7] + [0] * 37}
        self.assertEqual(sessao_c4.mudancas_de(a, b), [(118, 0, 1, 82, 0, 7)])
        self.assertEqual(sessao_c4.mudancas_de(a, b, {(118, 0, 1, 82)}), [])

    def test_nome_da_chave(self):
        n = tr1000_serial.nome_da_chave
        self.assertEqual(n(118, 1), "steps var A, SD")
        self.assertEqual(n(117 + 3 * 11 + 1, 9), "steps var Fill 4, RC")
        self.assertEqual(n(117, 0), "var A (bloco 1 de 3), BD")
        self.assertEqual(n(116, 0), "cabecalho do pattern")
        self.assertEqual(n(5, 0), "bloco 5")

    def test_diff_acha_a_foto_mais_recente(self):
        import sessao_c4, os, time
        antigo = conexao_serial.AQUI
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "capturas"))
            for dia, idade in (("10", 10), ("11", 0)):
                p = os.path.join(d, "capturas", f"2026-10-{dia}-x.serlog")
                open(p, "w").close()
                os.utime(p, (time.time() - idade,) * 2)
            try:
                conexao_serial.AQUI = d
                self.assertTrue(sessao_c4.captura_da_foto("x").endswith("2026-10-11-x.serlog"))
                with self.assertRaises(FileNotFoundError):
                    sessao_c4.captura_da_foto("nao-existe")
            finally:
                conexao_serial.AQUI = antigo


class TesteCampos(unittest.TestCase):
    """O que o painel mostrou (C5/C5b/C5c) - indices absolutos e faixas."""

    def test_indices_batem_com_a_faixa_do_app(self):
        fx = conexao_serial.faixa_do_bloco
        self.assertEqual(fx(116, 0, 0)[0], campos.INI_CAB)
        self.assertEqual(fx(3, 0, 0)[0], campos.INI_B3)
        self.assertEqual(fx(117, 0, 0)[0], campos.INI_ACC)
        self.assertEqual(fx(118, 0, 1)[0], campos.INI_STEPS)
        c = campos.campo_step("prob", 0, 1, 3)              # o PROB do SD step 4 (c5)
        self.assertEqual((c.bloco, c.y, c.indice), (118, 1, 1249 + 67))
        self.assertEqual(campos.campo_step("start", 0, 1, 3).indice, 1249 + 117)

    def test_mapas_do_visor(self):
        self.assertEqual(len(campos.SUB_NOMES), 14)
        self.assertEqual(campos.SUB_NOMES[4], "Flam")
        self.assertEqual(len(campos.CYCLE_NOMES), 38)
        self.assertEqual(campos.CYCLE_NOMES[3], "1/3")      # c5: 1/3 = 3
        self.assertEqual(campos.CYCLE_NOMES[37], "Except 1st")
        self.assertEqual(campos.u32(-100), 0xFFFFFF9C)      # c5c
        self.assertEqual(campos.com_sinal(0xFFFFFF9C), -100)
        self.assertEqual([i + 1 for i, a in enumerate(campos.acentos(0x1111)) if a], [1, 5, 9, 13])
        self.assertTrue(campos.eh_alt(0x8A503C))
        self.assertFalse(campos.eh_alt(0xA503C))

    def test_portao_aceita_so_o_medido(self):
        ok = conexao_serial.escrita_permitida
        self.assertTrue(ok(118, 5, 1, 1249 + 67, 50))          # PROB 50
        self.assertFalse(ok(118, 5, 1, 1249 + 67, 101))
        self.assertTrue(ok(118, 0, 1, 1249 + 83, 13))          # SUB Quad 5
        self.assertFalse(ok(118, 0, 1, 1249 + 83, 14))
        self.assertTrue(ok(118, 0, 1, 1249 + 117, 0xFFFFFF9C)) # START -100
        self.assertFalse(ok(118, 0, 1, 1249 + 117, 0xFFFFFF9B))  # -101
        self.assertTrue(ok(118, 0, 4, 1249 + 8, 0x8A503C))     # ALT no RS
        self.assertFalse(ok(118, 0, 0, 1249 + 8, 0x8A503C))    # ALT no BD: nao
        # o DIRECTION (liberado 15/10/2026): so FWD e R-L, os medidos
        self.assertTrue(ok(118, 0, 1, 1249 + 96, 0))           # FWD
        self.assertTrue(ok(151, 9, 1, 1249 + 96, 3))           # R-L (Fill 4)
        self.assertFalse(ok(118, 0, 1, 1249 + 96, 1))          # BWD: nao medido
        self.assertFalse(ok(118, 0, 1, 1249 + 96, 5))          # RND: nao medido
        self.assertFalse(ok(116, 0, 0, 1249 + 96, 0))          # fora do bloco de steps
        self.assertFalse(ok(3, 0, 0, 1249 + 96, 0))
        self.assertTrue(ok(116, 3, 0, 988 + 36, 3))            # Scale 32nd
        self.assertFalse(ok(116, 3, 0, 988 + 36, 4))
        self.assertTrue(ok(116, 0, 0, 988 + 18, 3))            # chain A+B
        self.assertFalse(ok(116, 0, 0, 988 + 18, 0))           # nenhuma variacao
        self.assertTrue(ok(116, 0, 0, 988 + 72, 11))           # LAST da var A = 12
        self.assertTrue(ok(116, 0, 0, 988 + 96, 7))            # LAST do SD = 8
        self.assertFalse(ok(116, 0, 0, 988 + 40, 0))           # posicao sem campo medido
        self.assertTrue(ok(3, 0, 0, 112 + 12, 2))              # MUTE do SD
        self.assertFalse(ok(3, 0, 0, 112 + 12, 1024))
        self.assertFalse(ok(3, 1, 0, 112 + 12, 2))             # bloco 3 so no x 0
        self.assertFalse(ok(3, 0, 0, 112 + 11, 1))             # o modo MUTE: nao
        self.assertTrue(ok(3, 0, 0, 112 + 155, 1))             # STEP LOOP no step 5
        self.assertFalse(ok(117, 0, 0, 1236, 0x1131))          # accent: pelo painel

    def test_side_chain_e_routing(self):
        ok, e = conexao_serial.escrita_permitida, parametros.entrada_para
        self.assertEqual(parametros.endereco(e("rota.sd"), 0, 1), (13, 0, 1, 559))
        self.assertTrue(ok(13, 0, 9, 559, 2))                   # RC em ANALOG
        self.assertFalse(ok(13, 0, 9, 559, 3))
        self.assertTrue(ok(12, 0, 0, 546, 18))                  # SOURCE RC
        self.assertTrue(ok(9, 0, 0, 517, 0))                    # EXT em THROUGH
        self.assertEqual(len(parametros.SC_FONTES), 19)
        self.assertNotIn("sc.source", controladoras.indice_reverso(_mapa_falso()).values())


class TesteController(unittest.TestCase):
    """Os contratos entre a pagina (web/js) e o servidor/motor - o mesmo
    guarda do tr8s-grid contra a regressao "a tela chama uma acao que nao
    existe" ou "le uma chave que ninguem produz"."""

    @staticmethod
    def _js():
        import glob, os
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "js")
        out = {}
        for p in glob.glob(os.path.join(base, "**", "*.mjs"), recursive=True):
            with open(p) as f:
                out[p] = f.read()
        return out

    def test_toda_acao_da_pagina_existe(self):
        import re, servidor
        usadas = set()
        for src in self._js().values():
            usadas |= set(re.findall(r'acao\(\s*"([a-z_]+)"', src))
        self.assertTrue(usadas)
        self.assertEqual(usadas - set(servidor.ACOES), set())
        exec_usados = set()
        for src in self._js().values():
            exec_usados |= set(re.findall(r'tipo:\s*"([a-z_]+)"', src))
        self.assertEqual(exec_usados - set(servidor.EXEC_OK), set())

    def test_toda_chave_lida_e_produzida(self):
        import re, servidor
        m = motor_cru()
        m.cab = [0] * 248
        produzidas = set(m.estado()) | {"servidor_ligado", "fresco", "log", "ligado"}
        lidas = set()
        for src in self._js().values():
            lidas |= set(re.findall(r"\bE\.([a-z_]+)", src))
        self.assertEqual(lidas - produzidas, set())
        dados = set(servidor.dados_estaticos())
        lidos = set()
        for src in self._js().values():
            lidos |= set(re.findall(r"\bD\.([a-z_]+)", src))
        self.assertEqual(lidos - dados, set())

    def test_ids_de_parametro_da_pagina_existem(self):
        import re, servidor
        ids = set(servidor.dados_estaticos()["params"]) | set(parametros.SELETORES)
        for src in self._js().values():
            for i in re.findall(r'"((?:reverb|delay|lfo|mfx|sc|rota)\.[a-z_.0-9]+)"', src):
                self.assertIn(i, ids, i)

    def test_acoes_conferem_a_faixa(self):
        import servidor
        servidor.HOST.motor = m = motor_cru()
        try:
            for nome, args in (("exec", {"tipo": "banco", "arg": 3}),
                               ("exec", {"tipo": "velocidade", "arg": 99}),
                               ("exec", {"tipo": "layer", "arg": "C"}),
                               ("campo_step", {"track": 1, "step": 20, "nome": "prob", "valor": 5}),
                               ("campo_step", {"track": 1, "step": 3, "nome": "prob", "valor": 101}),
                               ("campo_step", {"track": 1, "step": 3, "nome": "xx", "valor": 1}),
                               ("step", {"track": 10, "step": 0}),
                               ("fill", {"n": 2}),                      # FILL 3: nao medido
                               ("variacoes", {"mascara": 0}),
                               ("param", {"id": "os.system", "valor": 1})):
                with self.assertRaises((ValueError, KeyError), msg=f"{nome} {args}"):
                    servidor.ACOES[nome](args)
            self.assertTrue(m.fila_cmd.empty())                         # nada chegou no motor
            servidor.ACOES["exec"]({"tipo": "banco", "arg": 2})
            self.assertFalse(m.fila_cmd.empty())
        finally:
            servidor.HOST.motor = None

    def test_modulos_compilam(self):
        import shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("sem node para conferir a sintaxe")
        for p in self._js():
            r = subprocess.run([node, "--check", p], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{p}: {r.stderr}")

    def test_servidor_recusa_sem_token_e_de_fora(self):
        import http.server, json, threading, urllib.request, urllib.error, servidor
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        porta = srv.server_port
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{porta}"

            def post(cab, corpo):
                rq = urllib.request.Request(base + "/acao", data=json.dumps(corpo).encode(),
                                            headers={"Content-Type": "application/json", **cab})
                try:
                    return urllib.request.urlopen(rq).status
                except urllib.error.HTTPError as e:
                    return e.code
            self.assertEqual(post({}, {"acao": "step"}), 403)
            tok = servidor.TOKEN
            self.assertEqual(post({"X-TR1000-Token": tok, "Origin": "http://x.com"}, {"acao": "step"}), 403)
            self.assertEqual(post({"X-TR1000-Token": tok}, {"acao": "nao_existe"}), 400)
            self.assertEqual(post({"X-TR1000-Token": tok}, {"acao": "step"}), 409)   # desligado
            with urllib.request.urlopen(base + "/") as r:
                self.assertIn("default-src 'none'", r.headers["Content-Security-Policy"])
        finally:
            srv.shutdown()


class TesteFase2b(unittest.TestCase):
    """O que o F3 (12/10/2026) pediu: playhead com Scale e FIRST/LAST, o /passo,
    o STEP LOOP que nao deixa a maquina muda, a foto da sessao, o PTN."""

    @staticmethod
    def _tocar(m, n_clocks, start=True):
        import mido
        m.clk = _PortaLP(([mido.Message("start")] if start else [])
                         + [mido.Message("clock")] * n_clocks)
        m._ler_clock()

    def _cab(self, **campos_):
        cab = [0] * 248
        for t in range(10):
            cab[campos.CAB_LAST_TRK + t] = 15
        for v in range(campos.N_VARS):
            cab[campos.CAB_LAST_VAR + v] = 15
        cab[campos.CAB_SCALE] = 2
        for k, v in campos_.items():
            cab[k] = v
        return cab

    def test_scale_muda_os_pulsos_por_step(self):
        for scale, pulsos in ((0, 8), (1, 4), (2, 6), (3, 3)):
            m = motor_cru()
            m.cab = self._cab(**{})
            m.cab[campos.CAB_SCALE] = scale
            self._tocar(m, pulsos)                       # ainda o step 0
            self.assertEqual(m.passo, 0, scale)
            m.clk.fila = [__import__("mido").Message("clock")]
            m._ler_clock()
            self.assertEqual(m.passo, 1, scale)          # o pulso p+1 abre o step 1

    def test_da_a_volta_no_last_da_variacao(self):
        # F3.4.5: com LAST = 12 a maquina volta no 12; o playhead ia ate o 16
        m = motor_cru()
        m.cab = self._cab()
        m.cab[campos.CAB_LAST_VAR + 0] = 11
        self._tocar(m, 6 * 12 + 1)                       # o 13o step desde o start
        self.assertEqual(m.passo, 0)
        m.cab[campos.CAB_FIRST_VAR + 0] = 2              # FIRST 3, LAST 12: 10 steps
        m.clk.fila = [__import__("mido").Message("start")] + [__import__("mido").Message("clock")] * (6 * 10 + 1)
        m._ler_clock()
        self.assertEqual(m.passo, 2)

    def test_track_com_extremos_proprios_anda_sozinho(self):
        m = motor_cru()
        m.cab = self._cab()
        m.cab[campos.CAB_TRK_SW + 1] = 1                 # SD: steps 1..3
        m.cab[campos.CAB_LAST_TRK + 1] = 2
        self._tocar(m, 6 * 4 + 1)                        # o 5o step
        self.assertEqual(m.passo, 4)
        self.assertEqual(m.passos_trk[0], 4)
        self.assertEqual(m.passos_trk[1], 1)             # 4 % 3
        import launchpad as lp
        self.assertIn(m.cor_do_step(1, 1), (lp.COR_PLAY, lp.COR_PLAY_HIT))
        self.assertNotIn(m.cor_do_step(1, 4), (lp.COR_PLAY, lp.COR_PLAY_HIT))

    def test_scale_trocada_tocando_vale_do_proximo_step(self):
        import mido
        m = motor_cru()
        m.cab = self._cab()
        self._tocar(m, 6 * 3 + 1)                        # step 3
        self.assertEqual(m.passo, 3)
        m.cab[campos.CAB_SCALE] = 3                      # 32nd
        m.clk.fila = [mido.Message("clock")] * 5         # o fim do step 3 (16th)
        m._ler_clock()
        self.assertEqual(m.passo, 3)
        m.clk.fila = [mido.Message("clock")] * 3
        m._ler_clock()
        self.assertEqual(m.passo, 4)

    def test_o_motor_avisa_cada_step(self):
        import mido
        m = motor_cru()
        m.cab = self._cab()
        avisos = []
        m.ao_passo = avisos.append
        self._tocar(m, 0)
        for _ in range(2):                               # o clock chega aos poucos
            m.clk.fila = [mido.Message("clock")] * 6
            m._ler_clock()
        m.clk.fila = [mido.Message("clock")]
        m._ler_clock()
        self.assertEqual([a["passo"] for a in avisos], [0, 1, 2])
        m.clk.fila = [mido.Message("stop")]
        m._ler_clock()
        self.assertEqual(avisos[-1], {"tocando": False, "passo": -1, "passos_trk": None})

    def test_passo_por_sse(self):
        import io, servidor
        h = servidor.Host()
        h._novo_passo({"tocando": True, "passo": 5, "passos_trk": None})
        falso = object.__new__(servidor.Handler)
        falso.wfile = io.BytesIO()
        falso.request_version = "HTTP/1.1"
        falso.requestline = "GET /passo HTTP/1.1"
        falso.command = "GET"
        falso.client_address = ("127.0.0.1", 0)
        antes, servidor.HOST = servidor.HOST, h
        try:
            falso._servir_passo(max_eventos=1)
        finally:
            servidor.HOST = antes
        corpo = falso.wfile.getvalue().decode()
        self.assertIn("text/event-stream", corpo)
        self.assertIn('data: {"tocando": true, "passo": 5, "passos_trk": null}', corpo)

    def test_passo_recusa_host_de_fora(self):
        import http.client, http.server, threading, servidor
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
            c.request("GET", "/passo", headers={"Host": "evil.com", "Connection": "close"})
            r = c.getresponse()
            r.read()
            self.assertEqual(r.status, 403)
            c.close()
        finally:
            srv.shutdown()

    def test_continue_retoma_de_onde_parou(self):
        import mido
        m = motor_cru()
        m.cab = self._cab()
        self._tocar(m, 6 * 9 + 3)                        # step 9, 3 pulsos dentro
        m.clk.fila = [mido.Message("stop")]
        m._ler_clock()
        self.assertEqual(m.passo, -1)
        m.clk.fila = [mido.Message("continue")] + [mido.Message("clock")] * 3
        m._ler_clock()
        self.assertEqual(m.passo, 9)
        m.clk.fila = [mido.Message("clock")]
        m._ler_clock()
        self.assertEqual(m.passo, 10)

    def test_soltar_com_erro_nao_devolve_o_modo(self):
        m = motor_cru()
        modo = 112 + campos.B3_LOOP
        m.maquina.valores[(3, 0, 0, modo)] = 0
        m.definir_loop(True, 4)
        m.maquina.calada = True                          # a escrita de soltar falha
        m.conexao.relogio = _relogio_rapido()
        m.definir_loop(False, 4)
        self.assertEqual(m.loop_segurados, {4})
        self.assertEqual(m.loop_antes, 0)

    def test_first_depois_do_last_e_recusado(self):
        import servidor
        servidor.HOST.motor = m = motor_cru()
        try:
            with self.assertRaises(ValueError):
                servidor.ACOES["extremos_var"]({"v": 0, "first": 11, "last": 3})
            with self.assertRaises(ValueError):
                servidor.ACOES["extremos_track"]({"track": 0, "first": 11, "last": 3})
            self.assertTrue(m.fila_cmd.empty())
        finally:
            servidor.HOST.motor = None

    def test_foto_anda_aos_pedacos_e_espera_o_pattern_parar(self):
        m = motor_cru()
        m.cab, m.b3, m.kit_valores = self._cab(), [0] * 292, {"x": 1}
        with tempfile.TemporaryDirectory() as tmp:
            antes = motor.DIR_SESSOES
            motor.DIR_SESSOES = tmp
            try:
                m.pedir_foto("pattern", atraso=10.0)
                m._andar_foto(time.time())
                self.assertIsNone(m.foto_passos)         # ainda esperando
                m.pedir_foto("botao")
                for _ in range(len(tr1000_serial.VARIACOES_SERIAL)):
                    m._andar_foto(time.time())
                    self.assertIsNotNone(m.foto_motivo)  # uma variacao por tick
                m._andar_foto(time.time())
                self.assertIsNone(m.foto_motivo)
                self.assertTrue(m.ultima_sessao.endswith("-botao.json"))
                self.assertEqual(os.listdir(tmp), [m.ultima_sessao])
            finally:
                motor.DIR_SESSOES = antes

    def test_fotos_do_botao_nao_saem_na_limpeza(self):
        m = motor_cru()
        m.cab, m.b3, m.kit_valores = self._cab(), [0] * 292, {"x": 1}
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "2000-01-01-000000-1-01-botao.json"), "w").close()
            antes, maxi = motor.DIR_SESSOES, motor.MAX_SESSOES
            motor.DIR_SESSOES, motor.MAX_SESSOES = tmp, 1
            try:
                a = m.foto_sessao("pattern")
                b = m.foto_sessao("pattern")             # mesmo segundo: outro nome
            finally:
                motor.DIR_SESSOES, motor.MAX_SESSOES = antes, maxi
            ficaram = sorted(os.listdir(tmp))
        self.assertNotEqual(a, b)
        self.assertLess(a, b)                            # a ordem e a do tempo
        self.assertEqual(ficaram, sorted(["2000-01-01-000000-1-01-botao.json", b]))

    def test_segurar_step_liga_o_modo_e_devolve(self):
        # F3.4.6: com o [150] em 0, segurar um step deixava a maquina muda
        m = motor_cru()
        modo = 112 + campos.B3_LOOP
        m.maquina.valores[(3, 0, 0, modo)] = 0
        m.definir_loop(True, 4)
        self.assertEqual(_escritas(m.maquina), [(3, 0, 0, modo, 1), (3, 0, 0, 112 + 151 + 4, 1)])
        m.definir_loop(True, 6)                          # outro dedo: o modo ja esta
        m.maquina.recebido.clear()
        m.definir_loop(False, 4)
        self.assertEqual(_escritas(m.maquina), [(3, 0, 0, 112 + 151 + 4, 0)])
        m.maquina.recebido.clear()
        m.definir_loop(False, 6)                         # o ultimo: devolve o 0
        self.assertEqual(_escritas(m.maquina), [(3, 0, 0, 112 + 151 + 6, 0), (3, 0, 0, modo, 0)])

    def test_segurar_com_o_modo_ja_ligado_nao_mexe_nele(self):
        m = motor_cru()
        modo = 112 + campos.B3_LOOP
        m.maquina.valores[(3, 0, 0, modo)] = 1
        m.definir_loop(True, 2)
        m.definir_loop(False, 2)
        self.assertNotIn(modo, [e[3] for e in _escritas(m.maquina)])

    def test_foto_da_sessao_so_le_e_grava_no_app(self):
        import json
        m = motor_cru()
        m.cab, m.b3, m.x_kit, m.kit_valores = self._cab(), [0] * 292, 0, {"bd.pan": 500}
        m.b3[36] = 12800
        with tempfile.TemporaryDirectory() as tmp:
            antes = motor.DIR_SESSOES
            motor.DIR_SESSOES = tmp
            try:
                nome = m.foto_sessao("botao")
            finally:
                motor.DIR_SESSOES = antes
            with open(os.path.join(tmp, nome)) as f:
                foto = json.load(f)
        self.assertEqual(_escritas(m.maquina), [])       # nada escrito na maquina
        self.assertEqual(foto["pattern"], "1-01")
        self.assertEqual(foto["tempo"], 128.0)
        self.assertEqual(set(foto["steps"]["por_variacao"]), set(tr1000_serial.VARIACOES_SERIAL))
        self.assertEqual(len(foto["steps"]["por_variacao"]["A"]["BD"]), 131)
        self.assertEqual(foto["kit"], {"bd.pan": 500})
        self.assertEqual(m.ultima_sessao, nome)

    def test_fotos_antigas_saem(self):
        m = motor_cru()
        m.cab, m.b3, m.kit_valores = self._cab(), [0] * 292, {"x": 1}
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(5):
                open(os.path.join(tmp, f"2000-01-0{i + 1}-000000-1-01.json"), "w").close()
            antes, maxi = motor.DIR_SESSOES, motor.MAX_SESSOES
            motor.DIR_SESSOES, motor.MAX_SESSOES = tmp, 3
            try:
                nome = m.foto_sessao("pattern")
            finally:
                motor.DIR_SESSOES, motor.MAX_SESSOES = antes, maxi
            ficaram = sorted(os.listdir(tmp))
        self.assertEqual(len(ficaram), 3)
        self.assertIn(nome, ficaram)

    def test_troca_de_pattern_e_program_change_no_canal_10(self):
        m = motor_cru()
        saida = _PortaLP()
        saida.bytes = []
        saida.send_bytes = saida.bytes.append
        m.pc_out = saida
        m.trocar_pattern(4)                              # 1-05
        self.assertEqual(saida.bytes, [[0xC9, 4]])
        m.trocar_pattern(128)                            # fora: nada
        self.assertEqual(len(saida.bytes), 1)
        self.assertEqual(_escritas(m.maquina), [])       # nao passa pela serial

    def test_ptn_digitado_vira_x(self):
        import shutil, subprocess, json
        node = shutil.which("node")
        if not node:
            self.skipTest("sem node")
        casos = ["1-01", "1-05", "8-16", "2-1", "37", "128", "129", "9-01", "1-17", "x", ""]
        js = ('import {xDoPattern as f} from "./web/js/ptn.mjs";'
              f'console.log(JSON.stringify({json.dumps(casos)}.map(f)))')
        r = subprocess.run([node, "--input-type=module", "-e", js], cwd=AQUI,
                           capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout),
                         [0, 4, 127, 16, 36, 127, None, None, None, None, None])

    def test_acoes_novas_conferem_a_faixa(self):
        import servidor
        servidor.HOST.motor = m = motor_cru()
        try:
            for args in ({"x": 128}, {"x": -1}):
                with self.assertRaises(ValueError):
                    servidor.ACOES["ptn"](args)
            self.assertTrue(m.fila_cmd.empty())
            servidor.ACOES["ptn"]({"x": 4})
            servidor.ACOES["sessao"]({})
            self.assertEqual(m.fila_cmd.qsize(), 2)
        finally:
            servidor.HOST.motor = None

    def test_toda_frase_traduzida_existe_na_tela(self):
        # o dicionario EN so tem chaves que algum t("...") usa (sem lixo velho)
        import re, glob
        base = os.path.join(AQUI, "web")
        with open(os.path.join(base, "js", "i18n.mjs")) as f:
            i18n = f.read()
        fonte = ""
        for p in glob.glob(os.path.join(base, "**", "*.*"), recursive=True):
            if p.endswith((".mjs", ".html")) and not p.endswith("i18n.mjs"):
                with open(p) as f:
                    fonte += f.read()
        usadas = set(re.findall(r'\bt\(\s*"((?:[^"\\]|\\.)*)"', fonte)) | \
            set(re.findall(r"\bt\(\s*'((?:[^'\\]|\\.)*)'", fonte)) | \
            set(re.findall(r'data-t="([^"]+)"', fonte)) | {"Pattern", "Mixer", "Efeitos", "Guia"}
        en = i18n[i18n.index("const EN = {"):i18n.index("\n};")]
        chaves = set(re.findall(r'^  "((?:[^"\\]|\\.)*)":', en, re.M)) | \
            set(re.findall(r"^  '((?:[^'\\]|\\.)*)':", en, re.M)) | \
            set(re.findall(r"^  ([A-Za-zÀ-ú_]+):", en, re.M))
        self.assertEqual(usadas - chaves, set(), "frase sem traducao")


class TesteGuia(unittest.TestCase):
    """A aba Guia (web/js/abas/guia.mjs): uma simulacao dos Launchpads que
    NUNCA escreve na maquina, com os textos em pt e en e as constantes do
    motor copiadas sem divergir."""

    def _fonte(self, rel):
        with open(os.path.join(AQUI, "web", "js", rel)) as f:
            return f.read()

    def _node(self, js):
        import shutil, subprocess, json
        node = shutil.which("node")
        if not node:
            self.skipTest("sem node")
        r = subprocess.run([node, "--input-type=module", "-e", js], cwd=AQUI,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_o_guia_nunca_escreve(self):
        # nem importa o rede.mjs, nem chama acao/fetch: o import e a chamada,
        # nao a palavra (o comentario do guia.mjs fala do rede.mjs)
        import re
        for rel in ("abas/guia.mjs", "guia_textos.mjs"):
            src = self._fonte(rel)
            # qualquer import do rede.mjs (com from ou so de efeito, aspas
            # simples ou duplas) e qualquer import() dinamico
            self.assertNotRegex(src, r"""\bimport\b[^;]*?['"][^'"]*rede\.mjs['"]|\bimport\s*\(""", rel)
        # e o guia so importa dom.mjs, i18n.mjs e os proprios textos - nenhum
        # deles fala com o servidor
        imports = re.findall(r"""\bfrom\s+['"]([^'"]+)['"]""", self._fonte("abas/guia.mjs"))
        self.assertEqual(sorted(imports), ["../dom.mjs", "../guia_textos.mjs", "../i18n.mjs"])
        for rel in ("dom.mjs", "i18n.mjs"):
            self.assertNotRegex(self._fonte(rel), r"\bfetch\s*\(|rede\.mjs|EventSource", rel)
            self.assertNotRegex(src, r"\bacao\s*\(|\bfetch\s*\(|new\s+EventSource|XMLHttpRequest", rel)
            self.assertNotRegex(src, r"\bsendBeacon\b|\bWebSocket\b", rel)

    def test_todo_texto_tem_pt_e_en(self):
        js = ('import {T} from "./web/js/guia_textos.mjs";'
              'const ruins = [];'
              'const andar = (o, c) => { if (Array.isArray(o)) return o.forEach((x, i) => andar(x, c + "." + i));'
              '  if (!o || typeof o !== "object") return;'
              '  if ("pt" in o || "en" in o) for (const k of ["pt", "en"])'
              '    if (typeof o[k] !== "string" || !o[k].trim()) ruins.push(c + "." + k);'
              '  for (const [k, v] of Object.entries(o)) andar(v, c + "." + k); };'
              'andar(T, "T"); console.log(JSON.stringify(ruins));')
        self.assertEqual(self._node(js), [])

    def test_os_mesmos_placeholders_em_pt_e_en(self):
        js = ('import {T} from "./web/js/guia_textos.mjs";'
              'const ruins = []; const ph = (s) => (s.match(/\\{\\w+\\}/g) || []).sort().join();'
              'const andar = (o, c) => { if (!o || typeof o !== "object") return;'
              '  if (typeof o.pt === "string" && typeof o.en === "string" && ph(o.pt) !== ph(o.en)) ruins.push(c);'
              '  for (const [k, v] of Object.entries(o)) andar(v, c + "." + k); };'
              'andar(T, "T"); console.log(JSON.stringify(ruins));')
        self.assertEqual(self._node(js), [])

    def test_constantes_batem_com_o_motor(self):
        import launchpad as lp
        js = ('import * as G from "./web/js/guia_textos.mjs";'
              'console.log(JSON.stringify({par: G.PAR_PARAMS, niveis: G.NIVEIS_PAR, escolha: G.PAR_ESCOLHA,'
              '  perf: G.PERF, rout: G.ROUT, fontes: G.FONTES_ROTA, fraca: G.VEL_FRACA,'
              '  layer: G.TRACKS_LAYER, cena: G.CENA_CCS, func: G.FUNC_CCS}));')
        g = self._node(js)
        self.assertEqual(g["par"], list(campos.PAR_PARAMS))
        self.assertEqual(g["niveis"], {k: list(v) for k, v in campos.NIVEIS_PAR.items()})
        self.assertEqual(g["escolha"], list(campos.PAR_ESCOLHA))
        self.assertEqual(g["perf"], {"mute": motor.PERF_MUTE, "chain": motor.PERF_CHAIN,
                                     "loop": motor.PERF_LOOP, "last": motor.PERF_LAST,
                                     "scale": motor.PERF_SCALE, "fills": list(motor.PERF_FILLS)})
        self.assertEqual(g["rout"], {"sc1": motor.ROUT_SC1, "sc2": motor.ROUT_SC2,
                                     "chaves": motor.ROUT_CHAVES,
                                     "polarity": list(motor.ROUT_POLARITY), "hld": list(motor.ROUT_HLD)})
        self.assertEqual(g["fontes"], [f.upper() for f in motor.FONTES_ROTA])
        self.assertEqual((g["fraca"], g["layer"]), (motor.VEL_FRACA_ABAIXO, motor.TRACKS_LAYER))
        self.assertEqual(g["cena"], list(lp.CENA_CCS))
        self.assertEqual(g["func"], list(lp.FUNC_CCS))


class TesteStandby(unittest.TestCase):
    """Fase 2c: as ondas do tr8s nos Launchpads, com a serial solta."""

    def test_standby_solta_a_serial_e_apaga(self):
        m = motor_cru()
        self.assertTrue(m.definir_modo(motor.MODO_STANDBY, "ambiente"))
        self.assertIsNone(m.conexao)
        self.assertEqual((m.modo_geral, m.estilo_standby), (motor.MODO_STANDBY, "ambiente"))
        self.assertEqual(m.estado()["modo"], "ambiente")
        self.assertFalse(m.estado()["ligado"])
        self.assertTrue(m.maquina.fechada)

    def test_toque_no_standby_faz_onda_e_nao_escreve(self):
        import mido
        m = motor_cru()
        m.definir_modo(motor.MODO_STANDBY, "chuva")
        m.lp_in["E"].fila = [mido.Message("note_on", note=m.nota_de("E", 2, 3), velocity=100),
                             mido.Message("control_change", control=91, value=127)]
        m._ler_pads()
        self.assertEqual(len(m.ondas), 1)
        self.assertEqual((m.ondas[0]["lin"], m.ondas[0]["col"]), (2, 3))
        self.assertEqual(m.banco, 1)                     # o botao de cima nao age

    def test_onda_acende_o_anel_e_morre(self):
        m = motor_cru()
        m.ondas = []
        m._nova_onda(3, 8, agora=100.0)
        q = m.quadro_de_ondas(100.0 + 2.0 / motor.ONDA_VEL)   # anel no raio 2
        cores = dict(q["D"])
        no_anel = cores[m.nota_de("D", 3, 2)]            # step 10: distancia 2
        no_centro = cores[m.nota_de("D", 3, 0)]
        self.assertGreater(sum(no_anel), sum(no_centro))
        self.assertTrue(all(0 <= c <= 127 and isinstance(c, int) for _, rgb in q["E"] for c in rgb))
        self.assertIsNone(m.quadro_de_ondas(100.0 + motor.ONDA_ALCANCE / motor.ONDA_VEL + 0.1))
        self.assertEqual(m.ondas, [])

    def test_semear_respeita_o_intervalo_do_estilo(self):
        m = motor_cru()
        m.definir_modo(motor.MODO_STANDBY, "ambiente")
        m._semear(10.0)
        m._semear(10.5)                                  # ambiente: >= 2,5 s
        self.assertEqual(len(m.ondas), 1)
        self.assertLess(m.ondas[0]["rgb"][0], 128 * motor.STANDBY_ESTILOS["ambiente"]["brilho"])

    def test_animar_manda_quadro_e_apaga_no_fim(self):
        m = motor_cru()
        m.definir_modo(motor.MODO_STANDBY, "chuva")
        for p in m.lp_out.values():
            p.enviado.clear()
        m._nova_onda(0, 0, agora=50.0)
        m._animar(50.1)
        self.assertTrue(m.lp_out["E"].enviado and m.onda_suja)
        m._animar(50.0 + motor.ONDA_ALCANCE / motor.ONDA_VEL + 1)
        self.assertFalse(m.onda_suja)                    # o quadro final apagou

    def test_on_que_falha_solta_a_serial(self):
        m = motor_cru()
        m.conexao = None
        falsa = _MaquinaFalsa(calada=True)
        orig = conexao_serial.ConexaoTR1000

        class Quebra(orig):
            def aperto(self):
                raise conexao_serial.ErroConexao("sem resposta")
        conexao_serial.ConexaoTR1000 = lambda: Quebra(porta=falsa)
        try:
            self.assertFalse(m.definir_modo(motor.MODO_ON))
        finally:
            conexao_serial.ConexaoTR1000 = orig
        self.assertIsNone(m.conexao)
        self.assertTrue(falsa.fechada)

    def test_standby_esquece_o_step_loop_segurado(self):
        m = motor_cru()
        m.maquina.valores[(3, 0, 0, 112 + campos.B3_LOOP)] = 0
        m.definir_loop(True, 4)
        m.definir_modo(motor.MODO_STANDBY, "chuva")
        self.assertEqual((m.loop_antes, m.loop_segurados), (None, frozenset()))

    def test_standby_sem_launchpads_e_recusado(self):
        import servidor, launchpad
        h = servidor.Host()
        orig = launchpad.carregar_layout_resolvido
        launchpad.carregar_layout_resolvido = lambda: (None, [])
        try:
            with self.assertRaises(RuntimeError):
                h.definir_modo("chuva")
        finally:
            launchpad.carregar_layout_resolvido = orig
        self.assertIsNone(h.motor)                       # nao subiu motor nenhum

    def test_modos_da_tela(self):
        import servidor
        self.assertEqual(set(servidor.MODOS), {"on", "off", "chuva", "ambiente"})
        with self.assertRaises(ValueError):
            servidor.Host().definir_modo("disco")

    def test_post_modo_recusa_o_desconhecido(self):
        import http.server, json, threading, urllib.request, urllib.error, servidor
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            rq = urllib.request.Request(
                f"http://127.0.0.1:{srv.server_port}/modo", data=json.dumps({"modo": "disco"}).encode(),
                headers={"Content-Type": "application/json", "X-TR1000-Token": servidor.TOKEN})
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(rq)
            self.assertEqual(e.exception.code, 400)
        finally:
            srv.shutdown()


class TestePaginas(unittest.TestCase):
    """Fase 2d: as paginas PAR / PERF / ROUT do layout A, com pads falsos."""

    def _m(self):
        m = motor_cru()
        m.cab = [0] * 248
        for v in range(campos.N_VARS):
            m.cab[campos.CAB_LAST_VAR + v] = 15
        m.cab[campos.CAB_SCALE], m.cab[campos.CAB_VARIACOES] = 2, 1
        m.b3, m.x_kit = [0] * 292, 0
        return m

    def _pad(self, m, linha, step, solta=False):
        import mido
        dev, col = ("E", step) if step < 8 else ("D", step - 8)
        m.lp_in[dev].fila = [mido.Message("note_on", note=m.nota_de(dev, linha, col),
                                          velocity=0 if solta else 100)]
        m._ler_pads()

    def test_o_mesmo_botao_volta_aos_steps(self):
        m = self._m()
        m.executar("pagina", "par")
        self.assertEqual(m.pagina, "par")
        m.executar("pagina", "perf")
        self.assertEqual(m.pagina, "perf")
        m.executar("pagina", "perf")
        self.assertEqual(m.pagina, "steps")
        self.assertEqual(motor.BOTOES[("D", 96)], ("pagina", "par"))
        self.assertEqual(motor.BOTOES[("D", 98)], ("pagina", "rout"))

    def test_par_escolhe_track_e_parametro_e_escreve_o_nivel(self):
        m = self._m()
        m.executar("pagina", "par")
        m.executar("mudo", 1)                            # a lateral: SD (nao muta)
        m.executar("velocidade", 0)                      # a borda: PROB
        self.assertEqual((m.par_track, m.par_param), (1, 0))
        self.assertEqual(_escritas(m.maquina), [])
        self._pad(m, 0, 3)                               # linha de cima: 100 %
        self._pad(m, 7, 4)                               # de baixo: 0 %
        self.assertEqual(_escritas(m.maquina), [(118, 0, 1, 1249 + 64 + 3, 100),
                                                (118, 0, 1, 1249 + 64 + 4, 0)])
        m.maquina.recebido.clear()
        m.executar("velocidade", 3)                      # START
        self._pad(m, 7, 5)                               # -100
        self._pad(m, 4, 5)                               # o 0, no 4o nivel
        self.assertEqual([e[4] for e in _escritas(m.maquina)], [campos.u32(-100), 0])

    def test_par_velocity_reescreve_so_o_que_toca(self):
        m = self._m()
        n80 = tr1000_serial.nota(80)
        m.cache[(0, 0)][4 * 2 + 1] = n80                 # BD step 3, so o layer B
        m.executar("pagina", "par")
        m.executar("velocidade", 4)                      # VEL
        self._pad(m, 0, 2)                               # 127
        self.assertEqual(_escritas(m.maquina), [(118, 0, 0, 1249 + 9, tr1000_serial.nota(127))])

    def test_par_alt_alterna_no_track_simples(self):
        m = self._m()
        m.cache[(0, 4)][0] = tr1000_serial.nota(80)      # RS step 1
        m.executar("pagina", "par")
        m.executar("mudo", 4)                            # RS
        m.executar("velocidade", 5)                      # ALT
        self._pad(m, 3, 0)
        self.assertEqual(_escritas(m.maquina)[-1][4], tr1000_serial.nota(80) | campos.BIT_ALT)

    def test_par_step_vazio_fica_apagado(self):
        m = self._m()
        m.pagina = "par"
        self.assertTrue(all(m.cor_par(l, 1) in ((0, 0, 0), (2, 2, 2)) for l in range(8)))

    def test_par_mostra_a_barra(self):
        m = self._m()
        m.cache[(0, 0)][0] = tr1000_serial.nota(80)
        m.cache[(0, 0)][64] = 57                         # PROB 57 %: o 5o nivel
        m.pagina = "par"
        acesos = [m.cor_par(l, 0) != (0, 0, 0) for l in range(8)]
        self.assertEqual(acesos, [False, False, False, True, True, True, True, True])

    def test_perf_mute_chain_last_scale(self):
        m = self._m()
        m.executar("pagina", "perf")
        m.maquina.valores[(3, 0, 0, 112 + 12)] = 0
        self._pad(m, motor.PERF_MUTE, 3)                 # HT
        self._pad(m, motor.PERF_CHAIN, 1)                # so a B
        self._pad(m, motor.PERF_CHAIN, 1, solta=True)
        self._pad(m, motor.PERF_LAST, 11)                # LAST = 12
        self._pad(m, motor.PERF_SCALE, 3)                # 32nd
        cab = 988
        self.assertEqual(_escritas(m.maquina), [
            (3, 0, 0, 112 + 12, 1 << 3),
            (116, 0, 0, cab + campos.CAB_VARIACOES, 2),
            (116, 0, 0, cab + campos.CAB_LAST_VAR, 11),
            (116, 0, 0, cab + campos.CAB_SCALE, 3)])

    def test_perf_chain_segurando_soma(self):
        m = self._m()
        m.executar("pagina", "perf")
        self._pad(m, motor.PERF_CHAIN, 0)                # segura A (so a A)
        self._pad(m, motor.PERF_CHAIN, 2)                # e toca C: A+C
        self.assertEqual(_escritas(m.maquina)[-1][4], 0b101)

    def test_perf_loop_segura_e_solta(self):
        m = self._m()
        m.executar("pagina", "perf")
        modo = 112 + campos.B3_LOOP
        m.maquina.valores[(3, 0, 0, modo)] = 0
        self._pad(m, motor.PERF_LOOP, 5)
        self._pad(m, motor.PERF_LOOP, 5, solta=True)
        self.assertEqual(_escritas(m.maquina), [(3, 0, 0, modo, 1), (3, 0, 0, 112 + 151 + 5, 1),
                                                (3, 0, 0, 112 + 151 + 5, 0), (3, 0, 0, modo, 0)])

    def test_trocar_de_pagina_solta_o_loop(self):
        m = self._m()
        m.executar("pagina", "perf")
        m.maquina.valores[(3, 0, 0, 112 + campos.B3_LOOP)] = 0
        self._pad(m, motor.PERF_LOOP, 2)
        m.executar("pagina", "perf")                     # volta aos steps segurando
        self.assertEqual(_escritas(m.maquina)[-2:], [(3, 0, 0, 112 + 151 + 2, 0),
                                                     (3, 0, 0, 112 + campos.B3_LOOP, 0)])
        self.assertEqual(m.segurados, frozenset())

    def test_rout_matriz_sc_e_chaves(self):
        m = self._m()
        m.executar("pagina", "rout")
        self._pad(m, 2, 1)                               # SD -> ANALOG
        self._pad(m, motor.ROUT_SC2, 2)                  # SC SOURCE 18 = RC
        self._pad(m, motor.ROUT_CHAVES, 1)               # GATE
        self._pad(m, motor.ROUT_CHAVES, 4)               # HLD MODE STEP
        self.assertEqual(_escritas(m.maquina), [(13, 0, 1, 559, 2), (12, 0, 0, 546, 18),
                                                (12, 0, 0, 550, 1), (12, 0, 0, 553, 1)])
        self.assertEqual(m.cor_rout(2, 1), motor.COR_ROTA[2])

    def test_niveis_de_vel_sao_as_velocidades_da_borda(self):
        self.assertEqual(campos.NIVEIS_PAR["vel"], tuple(reversed(motor.VELOCIDADES)))

    def test_off_solta_o_loop_segurado_no_launchpad(self):
        m = self._m()
        m.executar("pagina", "perf")
        modo = 112 + campos.B3_LOOP
        m.maquina.valores[(3, 0, 0, modo)] = 0
        self._pad(m, motor.PERF_LOOP, 5)
        m.maquina.recebido.clear()
        m.soltar_maquina()
        self.assertEqual(_escritas(m.maquina), [(3, 0, 0, 112 + 151 + 5, 0), (3, 0, 0, modo, 0)])

    def test_last_nao_reescreve_o_first(self):
        m = self._m()
        m.executar("pagina", "perf")
        self._pad(m, motor.PERF_LAST, 9)
        self.assertEqual(_escritas(m.maquina), [(116, 0, 0, 988 + campos.CAB_LAST_VAR, 9)])

    def test_chain_soma_sobre_a_mascara_fresca(self):
        m = self._m()
        m.executar("pagina", "perf")
        m.maquina.valores[(116, 0, 0, 988 + campos.CAB_VARIACOES)] = 0b111   # o painel: A+B+C
        self._pad(m, motor.PERF_CHAIN, 0)                # segura A (escreve so A)
        m.maquina.valores[(116, 0, 0, 988 + campos.CAB_VARIACOES)] = 0b111   # painel de novo
        self._pad(m, motor.PERF_CHAIN, 3)                # + D
        self.assertEqual(_escritas(m.maquina)[-1][4], 0b1111)

    def test_rout_le_so_o_que_mostra(self):
        m = self._m()
        lidos = []
        orig = m._ler
        m._ler = lambda *a: (lidos.append(a), orig(*a))[1]
        m.ler_kit(motor.IDS_ROUT)
        self.assertLessEqual(len(lidos), len(motor.IDS_ROUT))

    def test_steps_continua_igual(self):
        m = self._m()
        self._pad(m, 0, 0)
        self.assertEqual([e[2:4] for e in _escritas(m.maquina)], [(0, 1249), (0, 1250)])


class TesteSideChain(unittest.TestCase):
    """Fase 2e: os presets e o grafico do SIDE CHAIN."""

    def test_presets_dentro_das_faixas(self):
        for nome, vals in parametros.PRESETS_SC.items():
            for id, v in vals.items():
                p = parametros.EXTRAS[id]
                self.assertTrue(p.minimo <= v <= p.maximo, f"{nome}: {id}={v}")

    def test_preset_vira_um_param_por_valor(self):
        import servidor
        servidor.HOST.motor = m = motor_cru()
        try:
            with self.assertRaises(ValueError):
                servidor.ACOES["preset_sc"]({"nome": "os.system"})
            self.assertTrue(m.fila_cmd.empty())
            servidor.ACOES["preset_sc"]({"nome": "Gate picotado"})
            itens = []
            while not m.fila_cmd.empty():
                fn, args, _kw = m.fila_cmd.get()
                self.assertEqual(fn.__name__, "definir_param")
                itens.append(args)
            self.assertEqual(dict(itens), parametros.PRESETS_SC["Gate picotado"])
        finally:
            servidor.HOST.motor = None

    def test_preset_escreve_no_side_chain(self):
        m = motor_cru()
        m.x_kit = 0
        for id, v in parametros.PRESETS_SC["Pump clássico"].items():
            m.definir_param(id, v)
        escritos = {(e[0], e[3]): e[4] for e in _escritas(m.maquina)}
        self.assertEqual(escritos[(12, 546)], 1)         # SOURCE BD A&B
        self.assertEqual(escritos[(12, 551)], 600)       # MSTR DEP


class TesteTocando(unittest.TestCase):
    """Fase 2f: qual variacao toca, pelas notas (tocando.py e o motor)."""

    N = None

    @staticmethod
    def _var(colunas_por_track):
        """{track: [colunas]} -> {track: [131 u32]} (PROB 100 em tudo)."""
        n = tr1000_serial.nota(80)
        out = {}
        for tr in range(10):
            v = [0] * 131
            for c in range(16):
                v[64 + c] = 100
                v[4 * c] = v[4 * c + 1] = n if c in colunas_por_track.get(tr, ()) else 0xFF
            out[tr] = v
        return out

    # A: BD nos tempos; B: BD em todo step par e SD no 4 e no 14
    A = {0: (0, 4, 8, 12)}
    B = {0: (0, 2, 4, 6, 8, 10, 12, 14), 1: (3, 13)}   # sem periodo menor que 16
    B_CHEIO = {0: (0, 2, 4, 6, 8, 10, 12, 14), 1: (3, 13),
               6: (0, 1, 2, 5, 7, 10, 11, 14), 7: (6, 15)}

    def _ouvido(self, var, coluna):
        return frozenset(tr for tr, cols in var.items() if coluna in cols)

    def test_nota_para_track(self):
        import tocando
        self.assertEqual([tocando.track_da_nota(n) for n in (36, 35, 99, 37, 56, 51, 84)],
                         [0, 0, 0, 4, 4, 9, None])

    def test_sequencia_anda_pela_chain_com_comprimentos_diferentes(self):
        # F4.1b: A com LAST 12 e B com 16 - a B comeca no step 1 dela
        import tocando
        ext = {0: (0, 11), 1: (0, 15)}
        chain = tocando.chain_de(0b11)
        e = tocando.inicio(chain, ext)
        visto = [e]
        for _ in range(12 + 16):
            e = tocando.proximo(e, chain, ext)
            visto.append(e)
        self.assertEqual(visto[11], (0, 11))
        self.assertEqual(visto[12], (1, 0))
        self.assertEqual(visto[27], (1, 15))
        self.assertEqual(visto[28], (0, 0))

    def test_last_trocado_tocando_vale_quando_a_coluna_chega(self):
        import tocando
        chain = [0]
        self.assertEqual(tocando.proximo((0, 10), chain, {0: (0, 11)}), (0, 11))
        self.assertEqual(tocando.proximo((0, 11), chain, {0: (0, 11)}), (0, 0))
        self.assertEqual(tocando.proximo((0, 13), chain, {0: (0, 11)}), (0, 0))   # ja passou

    def test_prob_e_mute_nao_contam(self):
        import tocando
        v = self._var({0: (0,), 6: (0,)})
        v[6][64] = 50                                    # o CH do step 1 com PROB 50
        certos, talvez = tocando.esperado(v, 0)
        self.assertEqual((certos, talvez), ({0}, {6}))
        self.assertTrue(tocando.bate({0}, certos, talvez))
        self.assertTrue(tocando.bate({0, 6}, certos, talvez))
        self.assertTrue(tocando.bate(set(), certos, talvez, mudos={0}))
        self.assertFalse(tocando.bate(set(), certos, talvez))

    def test_first_subido_tocando_nao_pula_de_variacao(self):
        import tocando
        self.assertEqual(tocando.proximo((0, 3), [0, 1], {0: (8, 15), 1: (0, 15)}), (0, 4))

    def test_estado_unico_e_periodico(self):
        import tocando
        vs = {0: self._var(self.A), 1: self._var(self.B)}
        ext = {0: (0, 11), 1: (0, 15)}
        chain = [0, 1]
        # a maquina estava na B, coluna 5 em diante
        janela = [(n, self._ouvido(self.B, 5 + n)) for n in range(8)]
        self.assertEqual(tocando.achar_estado(janela, vs, chain, ext), (1, 12))
        so_a = {0: self._var(self.A)}
        janela = [(n, self._ouvido(self.A, (n + 1) % 16)) for n in range(8)]
        self.assertIsNone(tocando.achar_estado(janela, so_a, [0], {0: (0, 15)}))

    def test_um_track_fora_da_grade_nao_derruba(self):
        # F4.1b: o SD do 1-01 soava deslocado; os outros tracks decidem
        import tocando
        vs = {1: self._var(self.B_CHEIO)}
        ext = {1: (0, 15)}
        janela = []
        for n in range(8):
            ouvido = set(self._ouvido(self.B_CHEIO, 5 + n)) - {1}
            if n % 3 == 0:
                ouvido.add(1)                            # o SD em outro lugar
            janela.append((n, frozenset(ouvido)))
        self.assertEqual(tocando.achar_estado(janela, vs, [1], ext), (1, 12))

    def test_pattern_de_um_track_deslocado_e_pego(self):
        # revisao do PR #15: so o BD tocando, o modelo 3 steps fora -> erra
        import tocando
        so_bd = {0: (0, 1, 3, 7, 8, 13)}
        vs = {0: self._var(so_bd)}
        janela = [(n, self._ouvido(so_bd, n)) for n in range(8)]
        cands = tocando.analisar(janela, vs, [0], {0: (0, 15)})
        self.assertTrue(tocando.modelo_bate(cands, (0, 7)))
        self.assertFalse(tocando.modelo_bate(cands, (0, 10)))
        self.assertEqual(tocando.decidir(cands), (0, 7))

    def test_estado_numa_variacao_de_8_steps(self):
        import tocando
        curta = {0: (0, 1, 5), 1: (6,)}
        vs = {0: self._var(curta)}
        janela = [(n, self._ouvido(curta, (n + 3) % 8)) for n in range(8)]
        self.assertEqual(tocando.achar_estado(janela, vs, [0], {0: (0, 7)}), (0, (3 + 7) % 8))

    def test_direction_como_no_manual(self):
        # manual RM p.18 (as tabelas); o SD do 1-01 em R-L, medido 12/10/2026
        import tocando
        um = lambda d: [tocando.coluna_tocada(d, p, 0, 15) + 1 for p in range(16)]
        self.assertEqual(um(1), list(range(16, 0, -1)))
        self.assertEqual(um(3), [2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11, 14, 13, 16, 15])
        self.assertEqual(um(4), [15, 16, 13, 14, 11, 12, 9, 10, 7, 8, 5, 6, 3, 4, 1, 2])
        for d in (2, 5, 6, 7):                           # P-P, RND, DNK, DNK2
            self.assertIsNone(tocando.coluna_tocada(d, 0, 0, 15))

    def test_esperado_segue_o_direction(self):
        import tocando
        v = self._var({1: (3,)})                         # SD no step 4
        v[1][campos.STEP_DIRECAO] = 3                    # R-L: na posicao 3 toca o 4
        self.assertEqual(tocando.esperado(v, 2)[0], {1})
        self.assertEqual(tocando.esperado(v, 3)[0], set())
        v[1][campos.STEP_DIRECAO] = 5                    # RND: nao da para saber
        self.assertEqual(tocando.esperado(v, 2), (set(), {1}))

    def test_playhead_do_track_segue_o_direction(self):
        m = self._motor(chain=0b01)
        m.cache[(0, 1)][campos.STEP_DIRECAO] = 3         # SD em R-L
        m.cache[(0, 2)][campos.STEP_DIRECAO] = 5         # LT em RND
        self._tocar(m, self.A, range(1), start=True)     # posicao 0
        self.assertEqual(m.passos_trk[0], 0)
        self.assertEqual(m.passos_trk[1], 1)             # o SD toca a coluna 2
        self.assertEqual(m.passos_trk[2], -1)            # o LT: sem playhead
        self.assertEqual(m.estado()["direcoes"][1], 3)

    def _motor(self, chain=0b11):
        m = motor_cru()
        m.cab = [0] * 248
        for v in range(campos.N_VARS):
            m.cab[campos.CAB_LAST_VAR + v] = 15
        m.cab[campos.CAB_SCALE], m.cab[campos.CAB_VARIACOES] = 2, chain
        for v, var in ((0, self.A), (1, self.B)):
            for tr, steps in self._var(var).items():
                m.cache[(v, tr)] = steps
        return m

    def _tocar(self, m, var, colunas, start=False):
        import mido
        notas = {0: 36, 1: 38, 6: 42, 7: 46}
        msgs = []
        for i, c in enumerate(colunas):
            msgs += [mido.Message("note_on", channel=9, note=notas[tr], velocity=80)
                     for tr, cols in var.items() if c in cols]
            if start and i == 0:
                msgs.append(mido.Message("start"))
            msgs += [mido.Message("clock")] * 6
        m.clk = _PortaLP(msgs)
        m._ler_clock()

    def test_motor_acha_a_variacao_que_toca(self):
        m = self._motor()
        self._tocar(m, self.A, range(8), start=True)
        self.assertEqual((m.tocando, m.tocando_var), (True, 0))
        self.assertEqual(m.estado()["tocando_var"], 0)

    def test_motor_segue_a_chain(self):
        m = self._motor()
        self._tocar(m, self.A, range(16), start=True)
        self.assertEqual(m.tocando_var, 0)
        import mido
        msgs = []
        for c in range(6):
            msgs += [mido.Message("note_on", channel=9, note={0: 36, 1: 38, 6: 42, 7: 46}[tr], velocity=80)
                     for tr, cols in self.B.items() if c in cols]
            msgs += [mido.Message("clock")] * 6
        m.clk.fila = msgs
        m._ler_clock()
        self.assertEqual(m.tocando_var, 1)

    def test_motor_adota_a_maquina_ja_tocando(self):
        m = self._motor(chain=0b10)                     # so a B
        self.assertFalse(m.tocando)
        self._tocar(m, self.B, [(c + 5) % 16 for c in range(12)])
        self.assertTrue(m.tocando)
        self.assertFalse(m.fase_incerta)
        self.assertEqual(m.tocando_var, 1)
        # o playhead esta na coluna da maquina (o ultimo step tocado foi o 16 = 5+11)
        self.assertEqual(m.passo, (5 + 11) % 16)

    def test_pads_fora_do_tempo_nao_adotam(self):
        import mido
        m = self._motor()
        msgs = []
        for espaco in (9, 4, 11, 7, 10, 5, 8, 13, 9, 4):   # batidas fora da grade de 16as
            msgs.append(mido.Message("note_on", channel=9, note=36, velocity=80))
            msgs += [mido.Message("clock")] * espaco
        m.clk = _PortaLP(msgs)
        m._ler_clock()
        self.assertFalse(m.tocando)

    def test_off_zera_o_detector(self):
        m = self._motor(chain=0b10)
        self._tocar(m, self.B, [(c + 5) % 16 for c in range(12)])
        self.assertTrue(m.adotado)
        m.soltar_maquina()
        self.assertEqual((m.adocao, m.ouvidos, m.tocando_var, m.fase_incerta, m.adotado),
                         (None, None, None, False, False))

    def test_motor_chain_a12_b16_com_start(self):
        m = self._motor()
        m.cab[campos.CAB_LAST_VAR + 0] = 11              # A com 12 steps
        cols = list(range(12))
        self._tocar(m, self.A, cols, start=True)         # a A inteira
        self.assertEqual((m.seq, m.passo), ((0, 11), 11))
        import mido
        m.clk.fila = [mido.Message("clock")]
        m._ler_clock()
        self.assertEqual((m.seq, m.passo, m.tocando_var), ((1, 0), 0, 1))

    def test_motor_last_trocado_tocando(self):
        import mido
        m = self._motor(chain=0b01)
        self._tocar(m, self.A, range(5), start=True)     # 5 steps de 6 pulsos: na coluna 4
        self.assertEqual(m.passo, 4)
        m.cab[campos.CAB_LAST_VAR + 0] = 6               # LAST = 7 com a coluna em 4 (0-based)
        m.clk.fila = [mido.Message("clock")] * (6 * 3)
        m._ler_clock()
        self.assertEqual(m.passo, 0)                     # 4 -> 5 -> 6 (o LAST) -> volta

    def test_pad_tocado_parado_nao_vira_playhead(self):
        import mido
        m = self._motor()
        m.clk = _PortaLP([mido.Message("note_on", channel=9, note=36, velocity=80)]
                         + [mido.Message("clock")] * (6 * 40))
        m._ler_clock()
        self.assertFalse(m.tocando)
        self.assertIsNone(m.adocao)


class TesteBpm(unittest.TestCase):
    """O TEMPO, liberado pelo Luan depois da c5d (12/10/2026)."""

    def test_portao_do_tempo(self):
        cab, b3 = 988 + campos.CAB_TEMPO, 112 + campos.B3_TEMPO
        self.assertTrue(campos.escrita_permitida(116, 0, 0, cab, 12450))
        self.assertTrue(campos.escrita_permitida(3, 0, 0, b3, 12450))
        for v in (3999, 30001):
            self.assertFalse(campos.escrita_permitida(116, 0, 0, cab, v))
            self.assertFalse(campos.escrita_permitida(3, 0, 0, b3, v))
        self.assertFalse(campos.escrita_permitida(3, 1, 0, b3, 12450))   # bloco 3 so x 0

    def test_motor_escreve_os_dois(self):
        m = motor_cru()
        m.cab, m.b3 = [0] * 248, [0] * 292
        m.definir_tempo(12450)
        self.assertEqual(_escritas(m.maquina), [(116, 0, 0, 988 + 16, 12450), (3, 0, 0, 112 + 36, 12450)])
        self.assertEqual(m.estado()["tempo"], 124.5)

    def test_acao_confere_a_faixa(self):
        import servidor
        servidor.HOST.motor = m = motor_cru()
        try:
            with self.assertRaises(ValueError):
                servidor.ACOES["tempo"]({"x100": 30001})
            self.assertTrue(m.fila_cmd.empty())
            servidor.ACOES["tempo"]({"x100": 12000})
            self.assertFalse(m.fila_cmd.empty())
        finally:
            servidor.HOST.motor = None

    def test_bpm_digitado(self):
        import shutil, subprocess, json
        node = shutil.which("node")
        if not node:
            self.skipTest("sem node")
        casos = ["124.5", "124,5", "128", "40", "300", "39.99", "300.01", "1245", "abc", ""]
        js = ('import {x100DoBpm as f} from "./web/js/ptn.mjs";'
              f'console.log(JSON.stringify({json.dumps(casos)}.map(f)))')
        r = subprocess.run([node, "--input-type=module", "-e", js], cwd=AQUI,
                           capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout),
                         [12450, 12450, 12800, 4000, 30000, None, None, None, None, None])


class TesteEmbalagem(unittest.TestCase):
    def test_post_merge_so_atualiza_o_que_a_copia_leva(self):
        import instalar_agente as ia
        self.assertEqual(ia.o_que_atualizar(["motor.py", "README.md"]), "tudo")
        self.assertEqual(ia.o_que_atualizar(["web/js/app.mjs", "REFERENCIA.md"]), "web")
        self.assertEqual(ia.o_que_atualizar(["mapas/controladoras.json"]), "tudo")
        self.assertIsNone(ia.o_que_atualizar(["README.md", "testes.py", "gen_adesivo.py", ""]))
        cap = os.path.relpath(conexao_serial.CAPTURAS_DE_REFERENCIA[0], AQUI)
        self.assertEqual(ia.o_que_atualizar([cap]), "tudo")

    def test_post_merge_executavel_e_ligado_pelo_instalar_hooks(self):
        import instalar_hooks
        self.assertIn("post-merge", instalar_hooks.HOOKS)
        self.assertTrue(os.access(os.path.join(AQUI, ".githooks", "post-merge"), os.X_OK))

    """O LaunchAgent e o .app rodam uma COPIA (o TCC nao deixa ler
    ~/Documents): se faltar um modulo ou uma captura de referencia, o
    Controller sobe quebrado longe dos olhos."""

    def test_arquivos_sao_tudo_que_o_servidor_importa(self):
        import subprocess, instalar_agente
        aqui = os.path.dirname(os.path.abspath(__file__))
        r = subprocess.run([sys.executable, "-c",
                            "import sys, os; import servidor; a = os.path.abspath('.'); "
                            "print(' '.join(sorted(os.path.basename(m.__file__) for m in list(sys.modules.values()) "
                            "if getattr(m, '__file__', None) and os.path.dirname(os.path.abspath(m.__file__)) == a)))"],
                           cwd=aqui, capture_output=True, text=True)
        self.assertEqual(set(r.stdout.split()), set(instalar_agente.ARQUIVOS), r.stderr[-300:])

    def test_a_copia_funciona_sozinha(self):
        import subprocess, instalar_agente
        with tempfile.TemporaryDirectory() as d:
            alvo = instalar_agente.copiar_projeto(d)
            self.assertTrue(os.path.exists(alvo))
            r = subprocess.run([sys.executable, "-c",
                                "import servidor, conexao_serial as c, controladoras as k; "
                                "print(len(c.leituras_do_app()), len(k.carregar_mapa()['knobs']), "
                                "len(servidor.dados_estaticos()['params']))"],
                               cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-400:])
            leituras, knobs, params = map(int, r.stdout.split())
            self.assertGreater(leituras, 100)
            self.assertEqual(knobs, 74)
            self.assertGreater(params, 90)
            self.assertTrue(os.path.exists(os.path.join(d, "web", "manifest.webmanifest")))
            self.assertTrue(os.path.exists(os.path.join(d, "web", "icon-512.png")))


class TesteParametros(unittest.TestCase):
    """A tabela decifrada em 09/10/2026 (mixer-bd/rc, kit-reverb)."""

    def test_enderecos_medidos(self):
        T = parametros.TABELA
        self.assertEqual(parametros.endereco(T["bd.gain"], 0), (116, 0, 0, 1014))
        self.assertEqual(parametros.endereco(T["rc.gain"], 0, 9), (116, 0, 0, 1023))
        self.assertEqual(parametros.endereco(T["rc.pan"], 0, 9), (13, 0, 9, 556))
        self.assertEqual(parametros.endereco(T["bd.dly"], 16, 0), (13, 16, 0, 558))
        self.assertEqual(parametros.endereco(T["reverb.type"], 1), (5, 1, 0, 2368))

    def test_todo_knob_das_placas_esta_na_tabela_ou_pendente(self):
        ids = {i for rs in controladoras.ROTULOS.values() for i, _ in rs}
        tem = set(parametros.TABELA) | set(parametros.POR_TIPO)
        self.assertEqual(ids, tem | set(parametros.PENDENTES))
        self.assertFalse(tem & set(parametros.PENDENTES))

    def test_lfo_dth_e_o_amount_do_lfo_do_inst(self):
        T, ok = parametros.TABELA, conexao_serial.escrita_permitida
        self.assertEqual(parametros.endereco(T["bd.lfo"], 0, 0), (22, 0, 0, 606))
        self.assertEqual(parametros.endereco(T["rc.lfo"], 0, 9), (112, 0, 0, 606))
        self.assertTrue(ok(112, 0, 0, 606, 1500))
        self.assertFalse(ok(112, 0, 0, 606, 499))
        self.assertFalse(ok(122, 0, 0, 606, 1000))              # nao ha track 11
        self.assertFalse(ok(27, 0, 0, 606, 1000))               # fora do passo de 10

    def test_lfo_do_kit(self):
        e = parametros.entrada_para
        self.assertEqual(e("lfo.waveform").indice, 519)
        self.assertEqual(e("lfo.rate", 0).maximo, 180)         # SYNC = TIME
        self.assertEqual(e("lfo.rate", 1).indice, 530)          # STEP
        self.assertEqual(e("lfo.rate", 2).maximo, 24)           # NOTE: 4/1 .. 1/64
        self.assertIsNone(e("lfo.rate", 3))
        self.assertFalse(conexao_serial.escrita_permitida(10, 0, 0, 532, 1))  # SYNC nao e knob

    def test_mfx_por_type(self):
        e, ok = parametros.entrada_para, conexao_serial.escrita_permitida
        self.assertEqual(e("mfx.type").indice, 2512)
        self.assertEqual(e("mfx.p1", 1).indice, 2536)             # CRUSHER: BALANCE
        self.assertEqual(e("mfx.p6", 2).maximo, 48)               # F+DRIVE: LOW GAIN
        self.assertEqual(e("mfx.p7", 6).indice, 2562)             # FLANGER: LOW CUT
        self.assertEqual(e("mfx.p7", 9).maximo, 80)               # COMPRESSOR: GAIN
        self.assertEqual(e("mfx.p4", 11).indice, 2594)            # SDD-320: LEVEL
        self.assertIsNone(e("mfx.p4", 1))                         # CRUSHER so tem 3
        self.assertEqual(e("mfx.p7", 13).indice, 2601)            # TRANSIENT2: Q
        self.assertEqual(e("mfx.p3", 14).maximo, 1)               # NOISE: DIRECTION
        self.assertEqual(e("mfx.p2", 18).indice, 2622)            # DJFX DELAY: TIME
        self.assertIsNone(e("mfx.p6", 18))                        # DJFX DELAY tem 5
        self.assertEqual(len(parametros.MFX_TIPOS), 19)

    def test_step_do_flanger_e_do_phaser_depende_do_sync(self):
        e, ok = parametros.entrada_para, conexao_serial.escrita_permitida
        self.assertEqual(e("mfx.p2", 6, {"mfx.sync.flanger": 1}).indice, 2564)
        self.assertEqual(e("mfx.p2", 6, {"mfx.sync.flanger": 0}).indice, 2557)
        self.assertEqual(e("mfx.p2", 7, {"mfx.sync.phaser": 0}).indice, 2566)
        self.assertEqual(e("mfx.p2", 7, {"mfx.sync.phaser": 1}).indice, 2572)
        self.assertIsNone(e("mfx.p2", 6))                         # SYNC nao lido: inativo
        self.assertIsNone(e("mfx.p2", 6, {"mfx.sync.phaser": 1}))   # o SYNC do outro
        self.assertEqual(e("mfx.p1", 6).indice, 2556)             # DEPTH nao depende
        self.assertTrue(ok(7, 0, 0, 2557, 255))                   # os dois sao escreviveis
        self.assertTrue(ok(7, 0, 0, 2572, 0))
        self.assertFalse(ok(7, 0, 0, 2570, 1))                    # o SYNC em si nao
        self.assertTrue(ok(7, 3, 0, 2546, 200))
        self.assertFalse(ok(7, 0, 0, 2546, 201))                  # SPEED vai a 200
        self.assertFalse(ok(7, 0, 0, 2514, 1))                    # FX ROUTE nao e knob
        self.assertFalse(ok(7, 0, 0, 2561, 1))                    # SYNC do FLANGER
        self.assertTrue(ok(7, 0, 0, 2512, 0))                     # BYPASS (mfx-3)
        self.assertFalse(ok(7, 0, 0, 2512, 19))
        self.assertTrue(ok(7, 0, 0, 2601, 7))                     # Q do TRANSIENT2
        self.assertFalse(ok(7, 0, 0, 2601, 8))
        self.assertFalse(ok(7, 0, 0, 2605, 3))                    # o BYPASS dele: fora

    def test_delay_por_type(self):
        e = parametros.entrada_para
        self.assertEqual(e("delay.p1").indice, 2409)              # LEVEL, sempre
        self.assertEqual(e("delay.p3", 1).indice, 2438)           # FEEDBACK no PAN
        self.assertEqual(e("delay.p3", 2).indice, 2447)           # ECHO: INTENSITY
        self.assertEqual(e("delay.p6", 3).indice, 2464)           # PITCH: COARSE
        self.assertEqual(e("delay.p2", 0).indice, 2429)           # DELAY: SYNC TIME
        self.assertIsNone(e("delay.p2", 4))                       # type que nao existe
        ok = conexao_serial.escrita_permitida
        self.assertTrue(ok(6, 0, 0, 2438, 999))
        self.assertFalse(ok(6, 0, 0, 2438, 1000))
        self.assertTrue(ok(6, 0, 0, 2407, 3))                     # PITCH
        self.assertFalse(ok(6, 0, 0, 2444, 50))                   # TAP: fora das placas

    def test_portao_aceita_so_dentro_da_faixa(self):
        ok = conexao_serial.escrita_permitida
        self.assertTrue(ok(116, 0, 0, 1023, 661))             # RC gain, max
        self.assertFalse(ok(116, 0, 0, 1023, 662))            # acima da faixa
        self.assertFalse(ok(116, 0, 0, 1024, 100))            # track 11
        self.assertTrue(ok(13, 5, 9, 556, 500))               # RC pan, kit 6
        self.assertFalse(ok(13, 0, 10, 556, 500))             # y fora
        self.assertFalse(ok(13, 0, 0, 559, 10))               # indice nao decifrado
        self.assertTrue(ok(5, 0, 0, 2368, 5))                 # reverb PLATE..MOD
        self.assertFalse(ok(5, 0, 0, 2368, 6))                # tipo que nao existe
        self.assertFalse(ok(5, 0, 1, 2368, 1))                # reverb nao e por track

    def test_conversao_do_knob(self):
        T = parametros.TABELA
        self.assertEqual(parametros.converter(T["bd.pan"], 0, 0, 125), 0)
        self.assertEqual(parametros.converter(T["bd.pan"], 125, 0, 125), 1000)  # para em 125
        self.assertEqual(parametros.converter(T["reverb.type"], 127), 5)
        self.assertEqual(parametros.converter(T["reverb.lowcut"], 64), 9)

    def test_leitura_dos_blocos_de_kit_para_qualquer_kit(self):
        ok = conexao_serial.leitura_permitida
        self.assertTrue(ok(13, 77, 9, 556, 9))
        self.assertTrue(ok(5, 100, 0, 2368, 14))
        self.assertFalse(ok(13, 128, 0, 556, 9))


def _relogio_rapido(passo=0.3):
    """Relogio que anda `passo` s por consulta: a espera de 1 s acaba logo.
    Passo grande demais estoura o prazo antes de a maquina falsa terminar de
    entregar uma resposta (ela entrega 5 bytes por leitura)."""
    t = [0.0]

    def agora():
        t[0] += passo
        return t[0]
    return agora


class TesteEspiaoPreparo(unittest.TestCase):
    """O App em /Applications nunca e escrito: ele so pode aparecer como
    ORIGEM do ditto. Todo o resto mira o cache (ou espiao/, onde mora o
    .dylib). Confere a lista de comandos sem rodar nada."""

    def test_nada_escreve_no_original(self):
        permitido = (espiao.CACHE, os.path.join(AQUI, "espiao"))
        for cmd in espiao.comandos_preparar():
            caminhos = [a for a in cmd[1:] if a.startswith("/")]
            if cmd[0] == "ditto":
                self.assertEqual(caminhos[0], espiao.ORIGINAL)
                caminhos = caminhos[1:]
            if cmd[0] == "clang":
                caminhos = [cmd[cmd.index("-o") + 1]]      # so a saida
            for c in caminhos:
                self.assertTrue(c.startswith(permitido), f"{cmd[0]} mira {c}")

    def test_copia_mora_no_cache(self):
        self.assertTrue(espiao.COPIA.startswith(espiao.CACHE + os.sep))
        self.assertFalse(espiao.COPIA.startswith("/Applications"))

    def test_assinatura_nova_nao_herda_o_runtime(self):
        cs = [c for c in espiao.comandos_preparar() if c[0] == "codesign"][0]
        self.assertIn("--force", cs)
        self.assertFalse(any(a.startswith("--preserve-metadata") or
                             a == "--options" for a in cs))

    def test_nome_da_captura(self):
        import datetime
        c = espiao.caminho_captura("boot-app", datetime.date(2026, 10, 8))
        self.assertTrue(c.endswith("capturas/2026-10-08-boot-app.serlog"))


class TesteFx(unittest.TestCase):
    def _rodar(self, msgs):
        import io, contextlib
        orig = tr1000_sysex.load
        tr1000_sysex.load = lambda *a, **k: msgs
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                tr1000_sysex.cmd_fx("x.mmon")
            return buf.getvalue()
        finally:
            tr1000_sysex.load = orig

    def test_escrita_curta_mostra_todos_os_bytes(self):
        saida = self._rodar([_m("TX", roland.DT1, (0x10, 0, 0, 0x20),
                                [0x01, 0x7F], 0)])
        self.assertIn("01, 7F", saida)
        self.assertIn("(2 bytes)", saida)

    def test_dt1_sem_dados_nao_quebra(self):
        saida = self._rodar([_m("TX", roland.DT1, (0x10, 0, 0, 0x20), [], 0)])
        self.assertIn("nenhuma MUDANCA", saida)


class TesteCatalogo(unittest.TestCase):
    def test_serie_comprime(self):
        self.assertEqual(catalogo_app.comprimir(["note0", "note1", "note2", "X"]),
                         [{"nome": "note", "de": 0, "ate": 2}, "X"])

    def test_ordem_alfabetica_nao_vira_serie(self):
        # existe no binario: QUANTIZE1, QUANTIZE10, QUANTIZE2... - comprimir
        # esconderia uma ordem que nao e de offset
        c = catalogo_app.comprimir(["QUANTIZE1", "QUANTIZE10", "QUANTIZE2"])
        self.assertEqual(c, ["QUANTIZE1", "QUANTIZE10", "QUANTIZE2"])

    def test_serie_de_um_vira_string(self):
        self.assertEqual(catalogo_app.comprimir(["CTRL3"]), ["CTRL3"])

    def test_segmentar_pelas_ancoras_em_ordem(self):
        nomes = ["lixo", "Bright", "a", "Device ID", "b", "KIT_NUM", "c"]
        blocos = dict(catalogo_app.segmentar(nomes))
        self.assertEqual(blocos["inicio"], ["lixo"])
        self.assertEqual(blocos["sistema"], ["Bright", "a"])
        self.assertEqual(blocos["performance"], ["KIT_NUM", "c"])

    def test_so_a_tabela_contigua_em_volta_da_ancora(self):
        dados = (b"\x00longe\x00" + b"\xff" * 64 +
                 b"\x00Bright\x00Device ID\x00KIT_NUM\x00PTN_NUM\x00\x00\x00"
                 + b"\xff" * 64 + b"\x00depois\x00")
        regiao, blocos = catalogo_app.extrair(dados)
        nomes = [s for _, s in regiao]
        self.assertEqual(nomes, ["Bright", "Device ID", "KIT_NUM", "PTN_NUM"])

    def test_lixo_nas_pontas_sai(self):
        # no App 1.10 a regiao terminava em "... ABS END MSB | 10"
        dados = (b"\xff" * 64 + b"\x009\x00Bright\x00KIT_NUM\x00ABS END MSB"
                 b"\x0010\x00" + b"\xff" * 64)
        nomes = [s for _, s in catalogo_app.extrair(dados)[0]]
        self.assertEqual(nomes, ["Bright", "KIT_NUM", "ABS END MSB"])

    def test_sem_ancora_nao_inventa(self):
        regiao, _ = catalogo_app.extrair(b"\x00nada\x00aqui\x00")
        self.assertEqual(regiao, [])


class TesteModeloDoManual(unittest.TestCase):
    def test_sessenta_e_seis_ccs(self):
        # "66 CCs, todos Tx e Rx" (manual MIC p.1) - se alguem apagar ou
        # duplicar uma linha da tabela, isto pega
        self.assertEqual(len(tr1000.CC), 66)

    def test_notas_padrao_sem_colisao(self):
        todas = [n for t in tr1000.NOTAS_PADRAO.values() for n in t if n]
        self.assertEqual(len(todas), len(set(todas)))

    def test_nome_da_nota(self):
        self.assertEqual(tr1000.nome_da_nota(36), "BD")
        self.assertEqual(tr1000.nome_da_nota(35), "BD (A)")
        self.assertEqual(tr1000.nome_da_nota(99), "BD (B)")
        self.assertEqual(tr1000.nome_da_nota(56), "RS (ALT)")
        self.assertIsNone(tr1000.nome_da_nota(0))

    def test_doze_linhas(self):
        self.assertEqual(len(tr1000.LINHAS), 12)


class _EntradaFalsa:
    """Porta de entrada de mentira: nada chega. Depois de muitas leituras
    levanta KeyboardInterrupt, que e como o Luan sai do sniff."""
    abertas = []

    def __init__(self, idx, nome=None, **k):
        self.idx, self.name, self.fechada, self.leituras = idx, nome, False, 0
        _EntradaFalsa.abertas.append(self)

    def iter_pending(self):
        self.leituras += 1
        if self.leituras > 300:
            raise KeyboardInterrupt
        return []

    def close(self):
        self.fechada = True

    def __enter__(self): return self
    def __exit__(self, *e): self.close()


class _SaidaFalsa:
    enviados = []

    def __init__(self, idx, nome=None):
        self.idx, self.name = idx, nome

    def send(self, msg):
        _SaidaFalsa.enviados.append(list(msg.bytes()))

    def send_bytes(self, b):
        _SaidaFalsa.enviados.append(list(b))

    def close(self): pass
    def __enter__(self): return self
    def __exit__(self, *e): self.close()


class TestePortaoDaFase0(unittest.TestCase):
    """Nada escreve no mapa de enderecos antes de a fase 0 terminar
    (REFERENCIA 3.1). Quando a sessao C3 provar a primeira escrita, este teste
    muda junto com o PR que a usar - nao antes.

    Comportamental, nao textual (revisao de 07/10/2026): procurar a palavra
    "montar_rq1" no fonte deixava passar um RQ1 montado na mao. Aqui as portas
    sao falsas, cada comando da CLI roda, e o que SAIU e conferido byte a byte:
    o unico SysEx permitido e o Identity Request universal."""

    PORTAS_IN = [(4, "TR-1000"), (5, "TR-1000 CTRL"), (6, "TR-1000 MIDI IN")]
    PORTAS_OUT = [(4, "TR-1000"), (5, "TR-1000 CTRL"), (6, "TR-1000 MIDI OUT 1")]

    def setUp(self):
        try:
            import lp_tr1000
        except ImportError as e:            # mido/rtmidi ausentes
            self.skipTest(f"lp_tr1000 nao importa aqui: {e}")
        self.lp = lp_tr1000
        self._orig = {k: getattr(lp_tr1000, k) for k in
                      ("EntradaMIDI", "SaidaMIDI", "listar_portas",
                       "porta_exata", "AUTOTESTE_S")}
        _EntradaFalsa.abertas, _SaidaFalsa.enviados = [], []
        listar = lambda entradas=True: list(
            self.PORTAS_IN if entradas else self.PORTAS_OUT)
        lp_tr1000.EntradaMIDI = _EntradaFalsa
        lp_tr1000.SaidaMIDI = _SaidaFalsa
        lp_tr1000.listar_portas = listar
        lp_tr1000.porta_exata = lambda nome, entradas=True, portas=None: next(
            ((i, n) for i, n in listar(entradas) if n == nome), None)
        lp_tr1000.AUTOTESTE_S = 0.01

    def tearDown(self):
        for k, v in self._orig.items():
            setattr(self.lp, k, v)

    def _rodar(self, comando, argv):
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            self.lp.COMANDOS[comando](argv)

    def _so_identidade(self):
        self.assertTrue(_SaidaFalsa.enviados)          # o autoteste rodou
        for b in _SaidaFalsa.enviados:
            self.assertEqual(b, roland.IDENTITY_REQUEST)

    def _tudo_fechado(self):
        self.assertTrue(_EntradaFalsa.abertas)
        for p in _EntradaFalsa.abertas:
            self.assertTrue(p.fechada, f"porta {p.name} ficou aberta")

    def test_identidade(self):
        self._rodar("identidade", [])
        self._so_identidade(); self._tudo_fechado()

    def test_escutar(self):
        self._rodar("escutar", ["--segundos", "0.05"])
        self._so_identidade(); self._tudo_fechado()

    def test_sniff_sai_no_ctrl_c_fechando_tudo(self):
        self._rodar("sniff", [])
        self._so_identidade(); self._tudo_fechado()

    def test_ports_nao_manda_nada(self):
        import mido
        orig = (mido.get_input_names, mido.get_output_names)
        mido.get_input_names = mido.get_output_names = lambda: []
        try:
            self._rodar("ports", [])
        finally:
            mido.get_input_names, mido.get_output_names = orig
        self.assertEqual(_SaidaFalsa.enviados, [])


def _rodar_ritmo(m, maximo=10000):
    """Anda o gerador do ritmo (escrita ou desfazer) ate o fim."""
    for _ in range(maximo):
        if m.ritmo_passos is None:
            return
        m._andar_ritmo()
    raise AssertionError("o gerador do ritmo nao acabou")


def _bloco_do_ritmo(r, v):
    """{track: [131]} como ficaria a variacao v depois do ritmo r escrito."""
    import ritmos
    grade = ritmos.expandir(r)[v]
    out = {}
    for tr, passos in grade.items():
        b = [0] * 131
        for s, p in enumerate(passos):
            if p is None:
                continue
            for slot in p.slots:
                b[4 * s + slot] = ritmos.valor_do_slot(p, slot)
            for nome in ("prob", "sub", "cycle", "start"):
                pos, mn, _mx = campos.CAMPOS_STEP[nome]
                b[pos + s] = campos.u32(getattr(p, nome)) if mn < 0 else getattr(p, nome)
        out[tr] = b
    return out


class TesteRitmos(unittest.TestCase):
    """A biblioteca da aba Ritmos (biblioteca.py + ritmos.py), sem hardware."""

    def test_todos_validam_e_ids_unicos(self):
        import ritmos
        for r in ritmos.RITMOS:
            with self.subTest(id=r.get("id")):
                ritmos.validar(r)
        ids = [r["id"] for r in ritmos.RITMOS]
        self.assertEqual(len(ids), len(set(ids)))

    def test_pelo_menos_duas_variacoes_e_kit_com_nome(self):
        import ritmos
        for r in ritmos.RITMOS:
            ah = [v for v in r["variacoes"] if v in ritmos.VARIACOES[:8]]
            self.assertGreaterEqual(len(ah), 2, r["id"])
            self.assertTrue(ritmos.KITS[ritmos.KIT_POR_NOME[r["kit"]]], r["id"])

    def test_kits_sao_os_da_captura(self):
        # a lista 0c que a maquina mandou ao App (S0, 08/10/2026)
        import ritmos
        regs = tr1000_serial.ler_serlog(os.path.join(AQUI, "capturas", "2026-10-08-s0-autoteste.serlog"))
        nomes = {}
        for d, _t, p in tr1000_serial.pacotes(regs):
            c = tr1000_serial.carga(p)
            if d == "RX" and c[:1] == b"\x0c" and len(c) >= 19:
                nomes[c[1] | c[2] << 8] = c[3:19].decode("ascii").rstrip()
        self.assertEqual(len(nomes), 128)
        self.assertEqual([nomes[i] for i in range(len(ritmos.KITS_122))], ritmos.KITS_122)
        self.assertEqual({nomes[i] for i in range(len(ritmos.KITS_122), 128)}, {""})

    def test_toda_escrita_de_todo_ritmo_passa_no_portao(self):
        # contra um pattern vazio (escreve tudo) e contra um cheio de outra
        # coisa (escreve FF e devolve campos ao neutro), em x 0 e 127; e o
        # desfazer de cada. Os enderecos repetidos sao conferidos uma vez so
        # (o portao dos parametros e lento: ~0,1 ms por consulta)
        import ritmos
        cheio = [ts_nota(1)] * 64 + [50] * 16 + [5] * 16 + [0] * 2 + [3] * 16 + [campos.u32(-40)] * 16 + [0]
        vistas, ruins = set(), []
        for r in ritmos.RITMOS:
            for x, base in ((0, [0] * 131), (127, cheio)):
                lidos = {v: {tr: list(base) for tr in range(10)} for v in ritmos.expandir(r)}
                es = ritmos.escritas_do_ritmo(r, x, lidos, [1] * 248)
                for e in es + ritmos.desfazer(es):
                    chave = (e.bloco, e.x, e.y, e.indice, e.valor)
                    if chave not in vistas:
                        vistas.add(chave)
                        if not conexao_serial.escrita_permitida(*chave):
                            ruins.append((r["id"], chave))
        self.assertEqual(ruins, [])
        self.assertGreater(len(vistas), 1000)

    def test_so_a_diferenca(self):
        import ritmos
        r = ritmos.POR_ID["one_drop"]
        lidos = {v: _bloco_do_ritmo(r, v) for v in ritmos.expandir(r)}
        cab = [0] * 248
        cab[campos.CAB_SCALE], cab[campos.CAB_VARIACOES] = 2, ritmos.chain_de(r)
        for v in ritmos.expandir(r):
            cab[campos.CAB_LAST_VAR + v] = 15
        self.assertEqual(ritmos.escritas_do_ritmo(r, 0, lidos, cab), [])

    def test_step_que_toca_e_sai_vira_ff_e_campo_volta_ao_neutro(self):
        import ritmos
        r = ritmos.POR_ID["one_drop"]
        lidos = {v: _bloco_do_ritmo(r, v) for v in ritmos.expandir(r)}
        lidos[0][0][0] = ts_nota(100)                     # BD step 1: o ritmo nao toca
        lidos[0][0][80 + 4] = 3                           # BD step 5 (toca) com SUB 1/4
        lidos[0][2][4] = 0xFF                             # LT pausa: ja e pausa, nada
        cab = [0] * 248
        cab[campos.CAB_SCALE], cab[campos.CAB_VARIACOES] = 2, ritmos.chain_de(r)
        for v in ritmos.expandir(r):
            cab[campos.CAB_LAST_VAR + v] = 15
        es = ritmos.escritas_do_ritmo(r, 0, lidos, cab)
        self.assertEqual([(e.y, e.indice, e.valor, e.antigo) for e in es],
                         [(0, 1249, 0xFF, ts_nota(100)), (0, 1249 + 80 + 4, 0, 3)])

    def test_cabecalho_scale_chain_last_e_track_sw(self):
        import ritmos
        r = ritmos.POR_ID["one_drop_barrett"]               # 16th(T), last 12
        lidos = {v: {tr: [0] * 131 for tr in range(10)} for v in ritmos.expandir(r)}
        cab = [0] * 248
        cab[campos.CAB_TRK_SW + 1] = 1                      # o SD tinha FIRST/LAST proprio
        es = [e for e in ritmos.escritas_do_ritmo(r, 3, lidos, cab) if e.bloco == campos.CAB]
        quer = {(e.indice - campos.INI_CAB): e.valor for e in es}
        self.assertEqual(quer[campos.CAB_SCALE], 1)
        self.assertEqual(quer[campos.CAB_VARIACOES], 0b11)
        self.assertEqual(quer[campos.CAB_LAST_VAR + 0], 11)
        self.assertEqual(quer[campos.CAB_LAST_VAR + 1], 11)
        self.assertEqual(quer[campos.CAB_TRK_SW + 1], 0)
        self.assertNotIn(campos.CAB_FIRST_VAR, quer)        # ja era 0
        self.assertNotIn(campos.CAB_FILL, quer)             # ja era 0 (Fill 1)
        self.assertTrue(all(e.x == 3 for e in es))

    def test_desfazer_inverte_e_00_vira_ff(self):
        import ritmos
        es = [ritmos.Escrita(118, 0, 0, 1249, ts_nota(80), 0x00),
              ritmos.Escrita(118, 0, 0, 1249 + 64, 100, 37),
              ritmos.Escrita(campos.CAB, 0, 0, campos.INI_CAB + campos.CAB_SCALE, 1, 0)]
        d = ritmos.desfazer(es)
        self.assertEqual([(e.indice, e.valor) for e in d],
                         [(campos.INI_CAB + campos.CAB_SCALE, 0), (1249 + 64, 37), (1249, 0xFF)])

    def test_direcao_so_o_que_nao_e_fwd_e_o_desfazer_volta(self):
        import ritmos
        es = ritmos.escritas_da_direcao(4, {(0, 1): 3, (0, 0): 0, (11, 1): 3})
        self.assertEqual([(e.bloco, e.x, e.y, e.indice, e.valor, e.antigo) for e in es],
                         [(118, 4, 1, 1345, 0, 3), (151, 4, 1, 1345, 0, 3)])
        self.assertEqual({(e.indice, e.valor) for e in ritmos.desfazer(es)}, {(1345, 3)})
        for e in es + ritmos.desfazer(es):
            self.assertTrue(conexao_serial.escrita_permitida(e.bloco, e.x, e.y, e.indice, e.valor))

    def test_linha_detalhada_e_erros(self):
        import ritmos
        ps = ritmos.linha(("x...", {1: {"sub": "1/3"}, 3: {"vel": 66, "alt": True}}), 4, 4)
        self.assertEqual((ps[0].vel, ps[0].sub), (80, 2))
        self.assertTrue(ps[2].alt and ps[2].vel == 66)
        self.assertEqual(ps[0].slots, (0,))                 # RS: so o slot 0
        for ruim in (("x..", 0, 4), ("x..z", 0, 4)):
            with self.assertRaises(ValueError):
                ritmos.linha(*ruim)
        with self.assertRaises(ValueError):
            ritmos.linha(("x...", {1: {"alt": True}}), 0, 4)   # ALT no BD
        with self.assertRaises(ValueError):
            ritmos.linha(("x...", {1: {"layer": "B"}}), 4, 4)  # layer no RS

    def test_pagina_recebe_o_preview(self):
        import ritmos
        p = ritmos.para_pagina(ritmos.POR_ID["one_drop_barrett"])
        self.assertEqual(p["last"], 12)
        self.assertEqual(len(p["variacoes"]["A"]), 10)
        self.assertTrue(all(len(l) == 12 for l in p["variacoes"]["A"]))
        self.assertEqual(p["kit"], ritmos.KITS[p["kit_n"]])


def ritmos_mod():
    import ritmos
    return ritmos


def ts_nota(vel):
    return tr1000_serial.nota(vel)


class TesteEscritaRitmo(unittest.TestCase):
    """O motor escrevendo um ritmo: foto antes, so a diferenca, aos pedacos."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.antes = motor.DIR_SESSOES
        motor.DIR_SESSOES = self.tmp.name

    def tearDown(self):
        motor.DIR_SESSOES = self.antes
        self.tmp.cleanup()

    def _motor(self, obedece=True):
        """A maquina falsa obedece ao PC do kit (o bloco 3 [2] muda) ou o
        ignora."""
        m = motor_cru()
        m.ESPERA_KIT = 0.0
        m.reler = lambda forcar=False: False

        def pc(b):
            m.pc_out.bytes.append(b)
            if obedece:
                m.x_kit = b[1]
        m.pc_out.send_bytes = pc
        return m

    def test_escreve_o_one_drop_num_pattern_vazio(self):
        import ritmos
        m = self._motor()
        m.tocar_ritmo("one_drop")
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "pronto")
        w = {(b, y, i): v for b, x, y, i, v in _escritas(m.maquina)}
        nota80 = ts_nota(80)
        for v in (0, 1):                                    # A e B
            b = tr1000_serial.bloco_de_steps(v)
            self.assertEqual(w[(b, 0, 1249 + 16)], nota80)  # BD no step 5, layer A
            self.assertEqual(w[(b, 0, 1249 + 17)], nota80)  # e layer B
            self.assertEqual(w[(b, 4, 1249 + 16)], nota80)  # RS no step 5
            self.assertNotIn((b, 4, 1249 + 17), w)          # RS: so o slot 0
            self.assertEqual(w[(b, 0, 1249 + 64 + 4)], 100) # PROB do BD 5: 0 -> 100
        self.assertEqual(w[(campos.CAB, 0, campos.INI_CAB + campos.CAB_SCALE)], 2)
        self.assertEqual(w[(campos.CAB, 0, campos.INI_CAB + campos.CAB_VARIACOES)], 0b11)
        self.assertEqual(w[(campos.CAB, 0, campos.INI_CAB + campos.CAB_LAST_VAR + 8)], 15)
        self.assertIn("ritmo", m.estado())
        self.assertEqual(m.estado()["ritmo_desfazer"], ritmos.POR_ID["one_drop"]["nome"])
        self.assertTrue(os.listdir(self.tmp.name))          # a foto foi antes

    def test_tudo_passa_pelo_portao(self):
        m = self._motor()
        visto = []
        orig = conexao_serial.conferir_pacote

        def espia(pac):
            visto.append(pac)
            return orig(pac)
        conexao_serial.conferir_pacote = espia
        try:
            m.tocar_ritmo("dub_roots")
            _rodar_ritmo(m)
        finally:
            conexao_serial.conferir_pacote = orig
        conferidas = {bytes(tr1000_serial.carga(p)) for p in visto
                      if tr1000_serial.carga(p)[:1] == b"\x01"}
        enviadas = {bytes(tr1000_serial.carga(p)) for p in m.maquina.recebido
                    if tr1000_serial.carga(p)[:1] == b"\x01"}
        self.assertTrue(enviadas)
        self.assertEqual(enviadas - conferidas, set())

    def test_aos_pedacos(self):
        m = self._motor()
        m.ESCRITAS_POR_TICK = 3
        m.tocar_ritmo("steppers")
        while m.ritmo_estado["fase"] != "escrevendo":
            m._andar_ritmo()
        antes = len(_escritas(m.maquina))
        m._andar_ritmo()
        self.assertLessEqual(len(_escritas(m.maquina)) - antes, 3)
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "pronto")
        self.assertEqual(m.ritmo_estado["feito"], m.ritmo_estado["total"])

    def test_foto_e_leitura_uma_variacao_por_tick(self):
        m = self._motor()
        m.tocar_ritmo("one_drop")
        lidas = []
        orig = m._ler_variacao
        m._ler_variacao = lambda x, v: lidas.append(v) or orig(x, v)
        while m.ritmo_estado["fase"] in ("foto", "lendo"):
            antes = len(lidas)
            m._andar_ritmo()
            self.assertLessEqual(len(lidas) - antes, 1)
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "pronto")

    def test_pattern_trocado_no_meio_para(self):
        m = self._motor()
        m.ESCRITAS_POR_TICK = 1
        m.tocar_ritmo("steppers")
        while m.ritmo_estado["fase"] != "escrevendo" or m.ritmo_estado["feito"] < 5:
            m._andar_ritmo()
        m.x_pattern = 9
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "falhou")
        self.assertEqual({x for _b, x, *_ in _escritas(m.maquina)}, {0})
        self.assertEqual(len(m.ritmo_diario["escritas"]), 5)   # o Desfazer sabe o que foi

    def test_sem_foto_nada_escrito(self):
        m = self._motor()
        m._passos_da_foto = lambda motivo: iter([""])
        m.tocar_ritmo("one_drop")
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "falhou")
        self.assertEqual(_escritas(m.maquina), [])

    def _sd_em_rl(self, m):
        """O SD em R-L nas 12 variacoes, como o 1-01 de fabrica: no bloco
        inteiro (as variacoes do ritmo) e no [96] sozinho (as outras)."""
        sd = [0] * 131
        sd[campos.STEP_DIRECAO] = 3
        blocos = [tr1000_serial.bloco_de_steps(v) for v in range(12)]
        m.maquina.blocos = {(b, 0, 1): list(sd) for b in blocos}
        for b in blocos:
            m.maquina.valores[(b, 0, 1, 1249 + campos.STEP_DIRECAO)] = 3
        return blocos

    def test_direction_vira_fwd_nas_12_e_o_accent_avisa(self):
        m = self._motor()
        blocos = self._sd_em_rl(m)
        m.maquina.valores[(117, 0, 0, campos.INI_ACC)] = 0x1111
        m.tocar_ritmo("one_drop")
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "pronto")
        avisos = " | ".join(m.ritmo_estado["avisos"])
        self.assertIn("SD: R-L -> FWD", avisos)
        self.assertEqual(avisos.count("-> FWD"), 1)          # uma linha por track
        self.assertIn("a A tem accent", avisos)
        w = {(b, y, i): v for b, x, y, i, v in _escritas(m.maquina)}
        for b in blocos:
            self.assertEqual(w[(b, 1, 1249 + campos.STEP_DIRECAO)], 0)
        self.assertNotIn((118, 0, 1249 + campos.STEP_DIRECAO), w)   # o BD ja era FWD

    def test_restaurar_volta_o_direction(self):
        m = self._motor()
        blocos = self._sd_em_rl(m)
        m.tocar_ritmo("one_drop")
        _rodar_ritmo(m)
        m.maquina.recebido.clear()
        m.desfazer_ritmo()
        _rodar_ritmo(m)
        w = {(b, y, i): v for b, x, y, i, v in _escritas(m.maquina)}
        for b in blocos:
            self.assertEqual(w[(b, 1, 1249 + campos.STEP_DIRECAO)], 3)

    def test_play_pelo_reler_de_verdade(self):
        # o bug de 15/10: o PC de kit muda o [2]; o motor nao pode achar que o
        # pattern mudou (o reler real, sem atalho)
        m = motor_cru()
        m.ESPERA_KIT = 0.0
        b3 = [0] * 292
        m.maquina.blocos = {(3, 0, 0): b3}
        m.pc_out.send_bytes = lambda b: (m.pc_out.bytes.append(b), b3.__setitem__(2, b[1]))
        m.reler()
        self.assertEqual((m.x_pattern, m.x_kit), (0, 0))
        m.tocar_ritmo("one_drop", 40)
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "pronto", m.ritmo_estado["avisos"])
        self.assertEqual((m.x_pattern, m.x_kit), (0, 40))
        self.assertEqual(m.pc_out.bytes, [[0xC0, 40]])
        self.assertEqual({x for b, x, *_ in _escritas(m.maquina) if b != campos.B3}, {0})

    def test_restaurar_com_outro_pattern_nao_volta_o_kit(self):
        m = self._motor()
        m.x_kit = 0
        m.tocar_ritmo("one_drop", 7)
        _rodar_ritmo(m)
        m.x_pattern = 5                                          # o painel trocou
        m.desfazer_ritmo()
        _rodar_ritmo(m)
        self.assertEqual(m.pc_out.bytes, [[0xC0, 7]])            # nenhum PC de volta
        self.assertIn("o kit de antes nao voltou", " ".join(m.ritmo_estado["avisos"]))

    def test_o_tempo_vai_sempre_nos_dois(self):
        m = self._motor()
        m.tocar_ritmo("one_drop")
        _rodar_ritmo(m)
        w = {(b, x, i): v for b, x, _y, i, v in _escritas(m.maquina)}
        self.assertEqual(w[(campos.CAB, 0, campos.INI_CAB + campos.CAB_TEMPO)], 7600)
        self.assertEqual(w[(campos.B3, 0, campos.INI_B3 + campos.B3_TEMPO)], 7600)

    def test_pc_que_nao_sai_nao_escreve_o_mix(self):
        m = self._motor()
        m.trocar_kit = lambda n: False                            # sem a porta 'TR-1000'
        m.tocar_ritmo("dub_roots")
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "pronto")
        self.assertIn("o Program Change do kit nao saiu", " ".join(m.ritmo_estado["avisos"]))
        self.assertFalse(any(b == 156 or b < 100 and b != 3 for b, *_ in _escritas(m.maquina)))

    def test_kit_do_menu_e_o_que_sai(self):
        m = self._motor()
        m.x_kit = 0
        m.tocar_ritmo("one_drop", 7)
        _rodar_ritmo(m)
        self.assertEqual(m.pc_out.bytes, [[0xC0, 7]])
        self.assertEqual(m.ritmo_diario["kit"], 0)

    def test_kit_que_ja_toca_nao_manda_pc(self):
        m = self._motor()
        m.x_kit = 7
        m.tocar_ritmo("one_drop", 7)
        _rodar_ritmo(m)
        self.assertEqual(m.pc_out.bytes, [])
        self.assertEqual(m.ritmo_estado["fase"], "pronto")

    def test_desfazer_devolve_o_que_estava(self):
        import ritmos
        m = self._motor()
        bd = [0] * 131
        bd[0] = ts_nota(127)                                 # um BD no step 1 (o one drop nao tem)
        bd[64] = 100
        cab = [0] * 248
        cab[campos.CAB_TEMPO], cab[campos.CAB_VARIACOES] = 12000, 1
        m.maquina.blocos = {(118, 0, 0): bd, (campos.CAB, 0, 0): cab}
        m.maquina.valores[(campos.B3, 0, 0, campos.INI_B3 + campos.B3_TEMPO)] = 12000
        m.tocar_ritmo("one_drop")
        _rodar_ritmo(m)
        escritas = [ritmos.Escrita(b, x, y, i, v, None) for b, x, y, i, v in _escritas(m.maquina)]
        diario = list(m.ritmo_diario["escritas"])
        self.assertEqual(len(diario), len(escritas))
        m.maquina.recebido.clear()
        m.desfazer_ritmo()
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "desfeito")
        volta = _escritas(m.maquina)
        self.assertEqual(volta, [(e.bloco, e.x, e.y, e.indice, e.valor)
                                 for e in ritmos.desfazer(diario)])
        w = {(b, y, i): v for b, x, y, i, v in volta}
        self.assertEqual(w[(118, 0, 1249)], ts_nota(127))    # o BD do step 1 voltou
        self.assertEqual(w[(118, 0, 1249 + 16)], 0xFF)       # o que era 00 volta FF
        self.assertIsNone(m.ritmo_diario)
        self.assertIsNone(m.estado()["ritmo_desfazer"])
        self.assertEqual(w[(campos.B3, 0, campos.INI_B3 + campos.B3_TEMPO)], 12000)

    def test_valor_antigo_fora_do_portao_nao_volta_e_avisa(self):
        m = self._motor()
        m.tocar_ritmo("one_drop")          # o tempo antigo (falso) e 0
        _rodar_ritmo(m)
        m.desfazer_ritmo()
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "desfeito")
        self.assertIn("fora do portao nao voltaram", " ".join(m.ritmo_estado["avisos"]))

    def test_erro_inesperado_nao_deixa_a_tela_ocupada(self):
        m = self._motor()
        m.tocar_ritmo("one_drop")
        m._ler_variacao = lambda x, v: {}[("boom", v)]          # KeyError, nao ErroConexao
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "falhou")
        self.assertIsNone(m.ritmo_passos)

    def test_ritmo_que_falha_no_comeco_nao_apaga_o_desfazer_do_anterior(self):
        m = self._motor()
        m.tocar_ritmo("one_drop")
        _rodar_ritmo(m)
        anterior = m.ritmo_diario
        m.maquina.calada = True                                  # a primeira escrita falha
        m.tocar_ritmo("steppers")
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "falhou")
        self.assertIs(m.ritmo_diario, anterior)

    def test_mix_que_falha_avisa_e_nao_conta(self):
        import controladoras
        m = self._motor()
        m.x_kit = 5
        orig = controladoras.resolver
        mix = ritmos_mod().POR_ID["dub_roots"]["mix"]
        controladoras.resolver = lambda id, xp, xk, ler: (
            (parametros.TABELA[id], (156, 5, 0, 900)) if id in mix else orig(id, xp, xk, ler))
        escrever = m._escrever
        m._escrever = lambda b, x, y, i, v: False if b == 156 else escrever(b, x, y, i, v)
        try:
            m.tocar_ritmo("dub_roots", 5)
            _rodar_ritmo(m)
        finally:
            controladoras.resolver = orig
        avisos = " ".join(m.ritmo_estado["avisos"])
        self.assertIn("rs.dly: escrita recusada", avisos)
        self.assertEqual(m.ritmo_diario["params"], [])

    def test_kit_que_nao_troca_avisa_e_nao_escreve_o_mix(self):
        m = self._motor(obedece=False)                           # a maquina ignorou o PC
        m.x_kit = 12
        m.tocar_ritmo("dub_roots")
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "pronto")
        self.assertIn("o kit nao trocou", " ".join(m.ritmo_estado["avisos"]))
        self.assertEqual(m.ritmo_diario["params"], [])
        self.assertEqual(m.ritmo_diario["kit"], 12)

    def test_desfazer_com_send_que_nao_volta_guarda_o_send(self):
        m = self._motor()
        m.tocar_ritmo("one_drop")
        _rodar_ritmo(m)
        m.ritmo_diario["params"] = [("sd.dly", (156, 5, 1, 900), 0)]
        escrever = m._escrever
        m._escrever = lambda b, x, y, i, v: False if b == 156 else escrever(b, x, y, i, v)
        m.desfazer_ritmo()
        _rodar_ritmo(m)
        self.assertEqual(m.ritmo_estado["fase"], "falhou")
        self.assertIn("sd.dly: o valor de antes (0) nao voltou", " ".join(m.ritmo_estado["avisos"]))
        self.assertEqual(m.ritmo_diario["escritas"], [])         # o pattern ja voltou
        self.assertEqual(len(m.ritmo_diario["params"]), 1)

    def test_desligar_no_meio_guarda_o_diario(self):
        m = self._motor()
        m.ESCRITAS_POR_TICK = 1
        m.tocar_ritmo("steppers")
        while m.ritmo_estado["fase"] != "escrevendo" or m.ritmo_estado["feito"] < 3:
            m._andar_ritmo()
        m.soltar_maquina()
        self.assertIsNone(m.ritmo_passos)
        self.assertEqual(m.ritmo_estado["fase"], "falhou")
        self.assertEqual(len(m.ritmo_diario["escritas"]), 3)


class TesteKitPC(unittest.TestCase):
    """O kit por Program Change no Kit Ch. 1 (aprovado pelo Luan 13/10/2026)."""

    def _saida(self, m):
        saida = _PortaLP()
        saida.bytes = []
        saida.send_bytes = saida.bytes.append
        m.pc_out = saida
        return saida

    def test_pc_no_canal_1_so_kit_com_nome(self):
        m = motor_cru()
        saida = self._saida(m)
        m.trocar_kit(40)                                     # TR-808-1000
        self.assertEqual(saida.bytes, [[0xC0, 40]])
        for ruim in (64, 127, 128, -1):                      # sem nome / fora
            m.trocar_kit(ruim)
        self.assertEqual(len(saida.bytes), 1)
        self.assertEqual(_escritas(m.maquina), [])           # nao passa pela serial

    def test_play_manda_o_pc_do_kit_sugerido_e_o_desfazer_volta(self):
        import ritmos
        tmp = tempfile.TemporaryDirectory()
        antes, motor.DIR_SESSOES = motor.DIR_SESSOES, tmp.name
        try:
            m = motor_cru()
            m.ESPERA_KIT = 0.0
            saida = self._saida(m)
            m.x_kit = 44
            m.reler = lambda forcar=False: False             # sem o bloco 3 falso
            m.tocar_ritmo("one_drop")
            _rodar_ritmo(m)
            sugerido = ritmos.KIT_POR_NOME[ritmos.POR_ID["one_drop"]["kit"]]
            self.assertEqual(saida.bytes, [[0xC0, sugerido]])
            m.desfazer_ritmo()
            _rodar_ritmo(m)
            self.assertEqual(saida.bytes[-1], [0xC0, 44])
        finally:
            motor.DIR_SESSOES = antes
            tmp.cleanup()

    def test_servidor_confere_os_argumentos(self):
        import servidor
        servidor.HOST.motor = m = motor_cru()
        try:
            for nome, args in (("ritmo", {"id": "one_drop", "kit": 64}),
                               ("ritmo", {"id": "one_drop", "kit": 128}),
                               ("ritmo", {"id": "one_drop", "kit": -1}),
                               ("ritmo", {"id": "nao_existe", "kit": 0})):
                with self.subTest(nome=nome, args=args):
                    with self.assertRaises(ValueError):
                        servidor.ACOES[nome](args)
            self.assertTrue(m.fila_cmd.empty())
            servidor.ACOES["ritmo"]({"id": "one_drop", "kit": 40})
            servidor.ACOES["desfazer_ritmo"]({})
            self.assertEqual(m.fila_cmd.qsize(), 2)
            self.assertNotIn("kit", servidor.ACOES)
        finally:
            servidor.HOST.motor = None


class TesteShow(unittest.TestCase):
    """O show (set/show.yaml -> show.py; desde 07/12/2026 o de ~1 h, 6 songs no
    banco 1): synthwave + techno, o Sub 37 e o GM-800 no EXT IN. Nada abre porta: o que se prova de mesa e que
    a fonte compila, que os gerados estao em dia com ela, que TODA escrita que
    o Play faria passa no portao e que a ordem do set so troca de kit numa
    ponte de pad. Que soa certo, so o Luan diz (DOMINGO.md)."""

    @classmethod
    def setUpClass(cls):
        try:
            import yaml  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("sem PyYAML (o CI instala; aqui: pip3 install pyyaml)")
        import show
        cls.show = show
        cls.fonte = show.carregar()
        cls.pats, cls.songs, cls.presets = show.validar_tudo(cls.fonte)

    def test_a_fonte_compila_inteira(self):
        self.assertEqual(len(self.pats), 7)                  # 6 do show + o TESTE
        self.assertEqual(len(self.songs), 7)                 # 6 + a de seguranca
        self.assertEqual(len(self.presets), 13)              # 7 no banco 16, 6 no 15
        self.assertEqual(sum(p.startswith("16-") for p in self.presets), 7)
        self.assertEqual(len(self.show.cenas_gm800(self.fonte)), 7)
        self.assertEqual([p["slot"] for p in self.pats if p["nome"] != "TESTE"],
                         [f"1-{n:02d}" for n in range(1, 7)])
        # o song n usa o pattern 1-0n, e os dois mundos meio a meio
        for so in self.songs[:6]:
            self.assertEqual(so["_pat"]["slot"], f"1-{so['n']:02d}")
        self.assertEqual(sum(so["_pat"]["mundo"] == "synth" for so in self.songs[:6]), 3)

    def test_os_gerados_estao_em_dia_com_o_yaml(self):
        # quem muda o show.yaml roda `python3 show.py tudo` antes do commit
        sh = self.show
        meta = self.fonte["show"]
        quer = {ritmos_mod().SHOW_JSON: sh.json_ritmos(self.pats)}
        h, m = sh.gerar_grades(self.pats, meta)
        quer[os.path.join(sh.SAIDA, "grades.html")], quer[os.path.join(sh.SAIDA, "grades.md")] = h, m
        h, m = sh.gerar_folha(self.pats, self.songs, self.presets, meta, self.fonte["kits"])
        quer[os.path.join(sh.SAIDA, "folha.html")], quer[os.path.join(sh.SAIDA, "folha.md")] = h, m
        quer[os.path.join(sh.SAIDA, "sub37.md")] = sh.gerar_sub37_md(self.presets, meta)
        h, m = sh.gerar_gm800(sh.cenas_gm800(self.fonte), self.songs, meta, self.fonte["gm800"]["geral"])
        quer[os.path.join(sh.SAIDA, "gm800.html")], quer[os.path.join(sh.SAIDA, "gm800.md")] = h, m
        for p in self.pats:
            quer[os.path.join(sh.SAIDA, "escritas", f"{p['slot']}-{p['nome']}.txt")] = sh.texto_escritas(p)[0]
        for caminho, texto in quer.items():
            with self.subTest(arquivo=os.path.relpath(caminho, AQUI)):
                with open(caminho, encoding="utf-8") as f:
                    self.assertEqual(f.read(), texto, "rode: python3 show.py tudo")

    def test_a_aba_ritmos_recebe_o_show(self):
        import ritmos
        show_ids = [r["id"] for r in ritmos.RITMOS if r["id"].startswith(self.show.ID_PREFIXO)]
        self.assertEqual(len(show_ids), 7)
        self.assertEqual(ritmos.RITMOS[0]["estilo"], "SHOW")    # o grupo no topo da aba
        self.assertEqual(ritmos.carregar_show(os.path.join(AQUI, "nao-existe.json")), [])

    def test_toda_escrita_do_show_passa_no_portao(self):
        # texto_escritas confere no portao contra um pattern vazio e contra um
        # cheio de outra coisa; aqui, tambem o desfazer (o Restaurar)
        import ritmos
        total = 0
        for p in self.pats:
            _txt, n = self.show.texto_escritas(p)
            total += n
            lidos = {v: {tr: [0] * 131 for tr in range(10)} for v in ritmos.expandir(p["ritmo"])}
            # o cabecalho INIT (chain A): um cabecalho todo zero teria a chain 0,
            # que nenhum pattern tem e o portao recusa (minimo 1)
            es = ritmos.escritas_do_ritmo(p["ritmo"], p["x"], lidos, self.show._cab_vazio())
            for e in ritmos.desfazer(es):
                self.assertTrue(conexao_serial.escrita_permitida(e.bloco, e.x, e.y, e.indice, e.valor), e)
        self.assertGreater(total, 1000)

    def test_last_trk_liga_o_proprio_e_desliga_os_outros(self):
        import ritmos
        p2 = dict(next(p for p in self.pats if p["nome"] == "T1")["ritmo"],
                  last_trk={"RS": 12, "LT": 7, "HT": 10})   # o T2 do show de 3 h
        lidos = {v: {tr: [0] * 131 for tr in range(10)} for v in ritmos.expandir(p2)}
        cab = [0] * 248
        cab[campos.CAB_TRK_SW + 6] = 1                       # o CH tinha FIRST/LAST proprio
        cab[campos.CAB_FIRST_TRK + 4] = 3                    # e o RS comecava no step 4
        quer = {e.indice - campos.INI_CAB: e.valor
                for e in ritmos.escritas_do_ritmo(p2, 2, lidos, cab) if e.bloco == campos.CAB}
        self.assertEqual(quer[campos.CAB_LAST_TRK + 4], 11)
        self.assertEqual(quer[campos.CAB_LAST_TRK + 2], 6)
        self.assertEqual(quer[campos.CAB_LAST_TRK + 3], 9)
        self.assertEqual(quer[campos.CAB_FIRST_TRK + 4], 0)
        for t in (2, 3, 4):
            self.assertEqual(quer[campos.CAB_TRK_SW + t], 1)
        self.assertEqual(quer[campos.CAB_TRK_SW + 6], 0)
        r = dict(p2, last_trk={"RS": 3})                     # o RS toca no 4, 7, 10
        with self.assertRaises(ValueError):
            ritmos.validar(r)
        with self.assertRaises(ValueError):
            ritmos.validar(dict(p2, last_trk={"MT": 8}))

    def test_heranca_da_irma(self):
        # o show de 1 h nao tem irma; a heranca (`base:`) continua valendo
        f = copy.deepcopy(self.fonte)
        f["padroes"]["S1b"] = {"base": "S1", "nome": "irma", "slot": "1-12", "bpm": 90}
        s1b = next(p for p in self.show.compilar(f) if p["slot"] == "1-12")
        s1 = next(p for p in self.pats if p["nome"] == "S1")
        self.assertEqual(s1b["ritmo"]["variacoes"], s1["ritmo"]["variacoes"])   # a mesma bateria
        self.assertEqual((s1b["bpm"], s1b["mundo"], s1b["shuffle"], s1b["kit_id"]), (90, "synth", 30, "KS"))
        self.assertEqual(s1b["tom"], "Ré menor")

    def test_template_por_mundo(self):
        tpl = self.fonte["template_secoes"]
        for so in self.songs:
            if so.get("secoes"):
                continue
            self.assertIs(so["_secoes"], tpl[so["_pat"]["mundo"]], so["n"])
        s1 = next(so for so in self.songs if so["n"] == 1)
        self.assertEqual(s1["_secoes"][0]["modo"], "WAIT")    # synthwave: intro so bateria, WAIT
        s2 = next(so for so in self.songs if so["n"] == 2)
        self.assertEqual(s2["_secoes"][0]["modo"], "LOOP 16x")

    def test_o_shuffle_vai_no_ritmo(self):
        # desde 07/12/2026 o shuffle e escrito pelo Play (cabecalho [48], medido);
        # so 0..100, o lado medido
        sh = self.show
        s1 = next(p for p in self.pats if p["nome"] == "S1")
        self.assertEqual(s1["shuffle"], 30)
        self.assertEqual(s1["ritmo"]["shuffle"], 30)
        self.assertIn("Shuffle +30", s1["ritmo"]["obs"])
        t1 = next(p for p in self.pats if p["nome"] == "T1")
        self.assertNotIn("shuffle", t1["ritmo"])
        for ruim in (101, -1, 1.5, True, "30"):
            f = copy.deepcopy(self.fonte)
            f["padroes"]["S1"]["shuffle"] = ruim
            with self.assertRaises(sh.ErroShow):
                sh.compilar(f)

    def test_transicoes_toda_troca_de_kit_numa_ponte_de_pad(self):
        sh = self.show
        antes = None
        for so in self.songs:
            if so.get("seguranca"):
                continue
            if antes is not None and so["_pat"]["kit_id"] != antes["_pat"]["kit_id"]:
                self.assertEqual(so["transicao"], "pad", so["n"])
            antes = so
        s4 = next(so for so in self.songs if so["n"] == 4)
        s3 = next(so for so in self.songs if so["n"] == 3)
        self.assertEqual(s4["transicao"], "half-time")
        self.assertEqual((s4["_pat"]["kit_id"], s4["_pat"]["bpm"]), (s3["_pat"]["kit_id"], s3["_pat"]["bpm"]))

        def com(n, **mud):
            f = copy.deepcopy(self.fonte)
            next(so for so in f["songs"] if so["n"] == n).update(mud)
            return f
        for f in (com(2, transicao="direta"),          # troca de kit sem stop
                  com(3, transicao="half-time"),       # 120 -> 128 nao e half-time
                  com(1, transicao="pad"),             # a primeira e 'inicio'
                  com(4, transicao="inicio"),
                  com(4, transicao="voa")):
            with self.assertRaises(sh.ErroShow):
                sh.validar_tudo(f)

    def test_gm800_cenas_e_referencias(self):
        sh = self.show
        cenas = sh.cenas_gm800(self.fonte)
        for so in self.songs:
            if so["_cena"]:
                self.assertIn(so["n"], so["_cena"]["songs"])
        self.assertEqual(sum(1 for so in self.songs if so["_cena"]), 7)
        for c in cenas.values():
            self.assertEqual(c["partes"][0]["papel"] in ("pad", "textura"), True, c["id"])

        def com(mexe):
            f = copy.deepcopy(self.fonte)
            mexe(f)
            return f
        ruins = [
            lambda f: f["gm800"]["cenas"][0]["partes"][0].update(tone="1001"),
            lambda f: f["gm800"]["cenas"][0]["partes"][0].update(papel="baixo"),
            lambda f: f["gm800"]["cenas"][0].update(partes=[]),
            lambda f: f["gm800"]["cenas"][1].update(id="G01"),
            lambda f: f["songs"][3].update(gm800="G99"),
            lambda f: f["songs"][3].update(gm800="G01"),        # a G01 nao lista a song 4
        ]
        for mexe in ruins:
            with self.assertRaises(sh.ErroShow):
                sh.validar_tudo(com(mexe))
        _h, m = sh.gerar_gm800(cenas, self.songs, self.fonte["show"], self.fonte["gm800"]["geral"])
        self.assertIn("NÃO foram conferidos", m)            # os numeros da Sound List

    def test_linha_campos_por_char_e_erros(self):
        sh = self.show
        l = sh.compilar_linha({"grade": "x.g.|....|....|...g", "prob": {"g": 60}, "sub": {1: "1/2"}}, "t")
        self.assertEqual(l[0], {"vel": 80, "sub": "1/2"})
        self.assertEqual(l[2], {"vel": 30, "prob": 60})
        self.assertEqual(l[15], {"vel": 30, "prob": 60})
        self.assertIsNone(l[1])
        self.assertEqual(sh.compilar_linha({"grade": "x" * 16, "prob": 50}, "t")[5]["prob"], 50)
        for ruim in ("x" * 15, "x" * 15 + "z", {"grade": "x" + "." * 15, "prob": {2: 50}},
                     {"grade": "x" * 16, "cor": 1}):
            with self.assertRaises(sh.ErroShow):
                sh.compilar_linha(ruim, "t")
        self.assertEqual((sh.x_do_slot("1-01"), sh.x_do_slot("2-01"), sh.x_do_slot("8-16")), (0, 16, 127))
        with self.assertRaises(sh.ErroShow):
            sh.x_do_slot("9-01")

    def test_set_de_uma_hora_e_tres_trocas_de_kit(self):
        total, kit_antes, trocas = 0.0, None, 0
        for so in self.songs:
            if so.get("seguranca"):
                continue
            total += self.show.plano_da_song(so)[1]
            k = so["_pat"]["kit_id"]
            trocas += kit_antes is not None and k != kit_antes
            kit_antes = k
        self.assertLessEqual(total, 65 * 60)                 # o show de ~1 h
        self.assertGreater(total, 50 * 60)
        self.assertEqual(trocas, 3)                          # entrada das songs 2, 5 e 6

    def test_sub37_passos_e_a_entrada_com_porta_falsa(self):
        sh = self.show
        self.assertEqual(sh._passos_sub37("F2 ~ . C4", "t"),
                         [("nota", 41, "F2"), ("tie",), ("rest",), ("nota", 60, "C4")])
        for ruim in (". ~ F2", "~ F2", "H2", "F1", "C6", " ".join(["F2"] * 65)):
            with self.assertRaises(sh.ErroShow):
                sh._passos_sub37(ruim, "t")

        class Porta:
            def __init__(self): self.msgs = []
            def send_bytes(self, b): self.msgs.append(list(b))
        porta, perguntas = Porta(), []
        s = {"preset": "16-99", "nome": "t", "song": 0, "rate": "1/16",
             "_passos": sh._passos_sub37("C3 . Eb3 C3 . G2 Bb2", "t")}
        sh.entrar_sub37(s, 1, porta, entrada=perguntas.append, dormir=lambda t: None, log=lambda *a: None)
        self.assertEqual(porta.msgs[:2], [[0x90, 48, 100], [0x80, 48, 0]])
        self.assertEqual(len(porta.msgs), 2 * 5)             # 5 notas
        self.assertEqual(len(perguntas), 2 + 2)              # pronto, 2 rests, salvou
        porta2 = Porta()
        sh.entrar_sub37(s, 1, porta2, dry=True, entrada=perguntas.append, log=lambda *a: None)
        self.assertEqual(porta2.msgs, [])                    # o dry-run nao manda nada

    def test_backup_do_sub37_quadros_e_restaurar_so_com_sim(self):
        sh = self.show
        dados = bytes([0xF0, 0x04, 0x01, 0xF7, 0xF0, 0x7E, 0xF7])
        self.assertEqual(sh.quadros_sysex(dados), [dados[:4], dados[4:]])
        for ruim in (bytes([0x90, 0x40]), bytes([0xF0, 0x01])):
            with self.assertRaises(sh.ErroShow):
                sh.quadros_sysex(ruim)

        class Porta:
            def __init__(self): self.msgs = []
            def send_bytes(self, b): self.msgs.append(bytes(b))
        with tempfile.TemporaryDirectory() as d:
            arq = os.path.join(d, "b.syx")
            with open(arq, "wb") as f:
                f.write(dados)
            p = Porta()
            self.assertEqual(sh.restaurar_sub37(arq, p, sim=False, log=lambda *a: None), 0)
            self.assertEqual(p.msgs, [])                     # sem --sim nada sai
            self.assertEqual(sh.restaurar_sub37(arq, p, sim=True, dormir=lambda t: None,
                                                log=lambda *a: None), 2)
            self.assertEqual(p.msgs, [dados[:4], dados[4:]])

    def test_a_copia_do_agente_leva_o_show(self):
        import subprocess, instalar_agente
        self.assertEqual(instalar_agente.o_que_atualizar(["set/gerado/ritmos_show.json"]), "tudo")
        self.assertIsNone(instalar_agente.o_que_atualizar(["set/show.yaml", "show.py", "DOMINGO.md"]))
        with tempfile.TemporaryDirectory() as d:
            instalar_agente.copiar_projeto(d)
            r = subprocess.run([sys.executable, "-c", "import ritmos; print(sum(r['estilo'] == 'SHOW' "
                                "for r in ritmos.RITMOS))"], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.stdout.strip(), "7", r.stderr[-300:])


class TesteFirmware150(unittest.TestCase):
    """O firmware 1.50 (07/12/2026): os blocos de pattern andaram 25 u32. O
    codigo fala no endereco da 1.22; a conexao soma, o portao confere o
    logico, e os blocos de kit (nao remedidos) nao se escrevem."""

    def setUp(self):
        self.antes = conexao_serial.FIRMWARE["versao"]

    def tearDown(self):
        conexao_serial.FIRMWARE["versao"] = self.antes

    def pac_w(self, b, x, y, i, v):
        return tr1000_serial.pacote_dados(tr1000_serial.CAB_ESCRITA,
                                          tr1000_serial.carga_escrever(b, x, y, i, v))

    def test_deslocamento_so_na_150_e_so_nos_blocos_de_pattern(self):
        cs = conexao_serial
        cs.FIRMWARE["versao"] = "1.22"
        self.assertEqual(cs.deslocamento(118), 0)
        cs.FIRMWARE["versao"] = "1.50"
        self.assertEqual([cs.deslocamento(b) for b in (3, 13, 5, 6, 24, 114, 116, 118, 152, 153, 22)],
                         [0, 24, 25, 25, 25, 25, 25, 25, 25, 0, 0])
        self.assertTrue(cs.escrevivel_na_150(13, 557))            # o RVB SEND
        self.assertFalse(cs.escrevivel_na_150(13, 600))
        self.assertFalse(cs.escrevivel_na_150(22, 602))           # o LFO: cresceu, nao remedido
        self.assertTrue(cs.escrevivel_na_150(64, 624 + 30))       # a KNOB ASSIGN do RS

    def test_o_nome_do_pattern_so_ascii_imprimivel(self):
        cs = conexao_serial
        ok = cs.escrita_permitida
        self.assertTrue(ok(116, 0, 0, campos.INI_CAB + 0, ord("S")))
        self.assertTrue(ok(116, 127, 0, campos.INI_CAB + 15, 0x20))
        self.assertFalse(ok(116, 0, 0, campos.INI_CAB + 0, 0xE9))       # e com acento
        self.assertFalse(ok(116, 0, 0, campos.INI_CAB + 0, 0x0A))
        self.assertFalse(ok(116, 0, 1, campos.INI_CAB + 0, ord("S")))   # so y 0

    def test_o_overwrite_e_o_pacote_exato_da_captura(self):
        cs, ts = conexao_serial, tr1000_serial
        cs.conferir_pacote(ts.OVERWRITE_PTN_KIT)
        self.assertEqual(ts.OVERWRITE_PTN_KIT[4], 0x22)
        for outro in (bytes.fromhex("14 08 41 F2 27 00 00 00 00 22 56 05"),   # o Write Kit
                      bytes.fromhex("14 08 41 F2 22 00 00 00 00 10 56 06")):
            with self.assertRaises(PermissionError):
                cs.conferir_pacote(outro)
        resp = bytes.fromhex("14 08 F0 00 22 00 00 00 00 80 00 02")
        self.assertTrue(ts.resposta_comando(resp, 0x22))
        self.assertIsNone(ts.resposta_comando(resp, 0x27))
        self.assertIsNone(ts.resposta_comando(ts.OVERWRITE_PTN_KIT, 0x22))   # o nosso, nao o dela

    def test_ptn_setting_e_knob_assign_no_portao(self):
        cs = conexao_serial
        ok = cs.escrita_permitida
        cab = campos.INI_CAB
        self.assertTrue(ok(116, 0, 0, cab + campos.CAB_KIT, 56))
        self.assertTrue(ok(116, 0, 0, cab + campos.CAB_KIT_REF, 1))
        self.assertTrue(ok(116, 0, 0, cab + campos.CAB_SHUFFLE, 37))
        self.assertFalse(ok(116, 0, 0, cab + campos.CAB_SHUFFLE, campos.u32(-10)))   # negativo
        self.assertFalse(ok(116, 0, 0, cab + campos.CAB_KIT_REF, 2))
        k = campos.KNOB_INI
        self.assertTrue(ok(24, 56, 3, k + campos.KNOB_PARAM, campos.KP_RVB))
        self.assertTrue(ok(64, 56, 3, k + campos.KNOB_MAX + 1, 1000))
        self.assertTrue(ok(24, 56, 5, k + campos.KNOB_SW + 1, 1))
        self.assertFalse(ok(24, 56, 0, k + campos.KNOB_PARAM, campos.KP_RVB))   # o TUNE fica
        self.assertFalse(ok(24, 56, 3, k + campos.KNOB_PARAM, 38))              # GEN A DECAY: fora
        self.assertFalse(ok(25, 56, 3, k + campos.KNOB_PARAM, campos.KP_RVB))   # bloco errado
        self.assertFalse(ok(24, 56, 3, k + 12, 0))                              # campo nao medido

    def test_o_plano_dos_knobs(self):
        m = motor.Motor.__new__(motor.Motor)
        p = m.plano_dos_knobs()
        self.assertEqual([a[0] for a in p[(0, campos.KNOB_CTRL1)]], [campos.KP_RVB])
        self.assertEqual([a[0] for a in p[(0, campos.KNOB_CTRL3)]], [campos.KP_CUTOFF, campos.KP_DECAY])
        self.assertEqual([a[0] for a in p[(4, campos.KNOB_CTRL1)]], [campos.KP_RVB, campos.KP_DLY])
        self.assertNotIn((4, campos.KNOB_CTRL2), p)
        for (t, y), atribs in p.items():
            for par, mn, mx in atribs:
                k = campos.KNOB_INI
                for pos, v in ((campos.KNOB_PARAM, par), (campos.KNOB_MIN, mn), (campos.KNOB_MAX, mx)):
                    self.assertTrue(conexao_serial.escrita_permitida(24 + 10 * t, 0, y, k + pos, v))

    def test_o_portao_confere_o_logico(self):
        cs = conexao_serial
        cs.FIRMWARE["versao"] = "1.50"
        nota = 0xA503C
        cs.conferir_pacote(self.pac_w(118, 79, 0, 1249 + 25, nota))   # BD step 1, layer A
        with self.assertRaises(PermissionError):                      # o 1249 fisico e outro campo
            cs.conferir_pacote(self.pac_w(118, 79, 0, 1249, nota))
        with self.assertRaises(PermissionError):                      # kit: nao remedido
            cs.conferir_pacote(self.pac_w(13, 0, 0, 0, 0))
        cs.FIRMWARE["versao"] = "1.22"
        cs.conferir_pacote(self.pac_w(118, 79, 0, 1249, nota))


class TesteSintaxe(unittest.TestCase):
    def test_todo_py_compila(self):
        with tempfile.TemporaryDirectory() as tmp:
            for nome in sorted(os.listdir(AQUI)):
                if nome.endswith(".py"):
                    py_compile.compile(os.path.join(AQUI, nome),
                                       cfile=os.path.join(tmp, nome + "c"),
                                       doraise=True)


if __name__ == "__main__":
    unittest.main(verbosity=1)
