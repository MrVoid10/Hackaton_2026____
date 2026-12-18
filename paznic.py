# paznic.py
# EnergyGuard - paznic universal: turbina eoliana, invertor solar, lift, router

try:
    import comun
except Exception:
    try:
        import TEMP.comun as comun
    except Exception:
        comun = None


# ==================================================
# AJUTOARE COMUNE (lift si router)
# ==================================================

def g_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def g_rd(kit, cale):
    try:
        return kit.citeste(cale)
    except Exception:
        return None


def g_txt(v):
    return "" if v is None else str(v).strip().lower()


def g_has(v, cuvinte):
    s = g_txt(v)
    return any(c in s for c in cuvinte)


def g_alarma(kit, tip, mesaj, cheie):
    m = kit.memorie
    k = "g_al_" + cheie
    if kit.t - m.get(k, -10**9) >= 120:
        kit.alarma(tip, mesaj)
        m[k] = kit.t


def g_raport(kit, mesaj):
    m = kit.memorie
    if not m.get("g_raport"):
        kit.raporteaza("[EnergyGuard] " + mesaj)
        m["g_raport"] = True


def g_actiuni(kit):
    try:
        a = kit.actiuni_disponibile()
        return list(a.keys()) if isinstance(a, dict) else [str(x) for x in a]
    except Exception:
        return []


def g_fa(kit, nume):
    if nume not in g_actiuni(kit):
        kit.noteaza("Actiune indisponibila: " + nume)
        return False
    try:
        kit.actioneaza(nume)
        return True
    except Exception:
        return False


def g_sigur(kit, functie, nume):
    try:
        functie(kit)
    except Exception as e:
        kit.noteaza("EROARE in " + nume + ": " + repr(e))


def g_incident(kit):
    m = kit.memorie
    if not m.get("g_asteapta"):
        m["g_asteapta"] = True
        m["g_conf_blocat"] = m.get("g_conf_now", False)


def g_evenimente(kit):
    m = kit.memorie
    try:
        ev = kit.evenimente()
    except Exception:
        ev = []
    conf = False
    vazute = m.setdefault("g_ev_vazute", [])
    for e in (ev or []):
        tip = g_txt(e.get("tip") if isinstance(e, dict) else e)
        if "confirmare" in tip:
            conf = True
        elif "mentenanta" in tip:
            cheie = repr(e)
            if cheie not in vazute:
                vazute.append(cheie)
                fer = e.get("fereastra_min", 60) if isinstance(e, dict) else 60
                if not g_num(fer):
                    fer = 60
                m["g_ment_pana"] = max(m.get("g_ment_pana", 0),
                                       kit.t + fer * 60)
    m["g_conf_now"] = conf
    if not conf:
        m["g_conf_blocat"] = False


def g_jurnal(kit):
    m = kit.memorie
    for cale in ("calendar/program", "calendar/mentenanta",
                 "calendar/destinatii_cunoscute"):
        v = repr(g_rd(kit, cale))
        if m.get("g_j_" + cale) != v:
            m["g_j_" + cale] = v
            kit.noteaza("CALENDAR " + cale + ": " + v)


def g_fereastra(kit):
    return kit.t < kit.memorie.get("g_ment_pana", 0)


# ==================================================
# INVERTOR SOLAR (foloseste comun.py)
# ==================================================

INV_LIMITA_INCARCARE = 3.0
INV_LIMITA_INCARCARE_PROGRAM = 6.0


def inv_alarma(kit, tip, mesaj, cheie):
    comun.alarma(kit, tip, mesaj, "paznic_" + cheie)


def inv_actiune(kit, nume):
    return comun.actioneaza(kit, nume)


def inv_evenimente(kit):
    try:
        return kit.evenimente()
    except Exception:
        return None


def inv_program(kit):
    return comun.citeste(kit, "calendar/program")


def inv_mentenanta(kit):
    return comun.citeste(kit, "calendar/mentenanta")


def inv_incarcare_programata(kit):
    p = inv_program(kit)
    e = inv_evenimente(kit)

    return comun.contine(p, [
        "incarc", "încărc", "noapte", "tarif"
    ]) or comun.contine(e, [
        "incarc", "încărc", "tarif"
    ])


def inv_update_anuntat(kit):
    m = inv_mentenanta(kit)
    e = inv_evenimente(kit)

    cuvinte = [
        "update", "actualizare",
        "firmware", "mentenanta",
        "mentenanță", "programat",
        "anuntat", "anunțat"
    ]

    return comun.contine(m, cuvinte) or comun.contine(e, cuvinte)


def inv_protectie(kit, mesaj, cheie):
    if kit.memorie.get("paznic_protectie", False):
        return

    inv_alarma(kit, "atac", mesaj, cheie)

    ok = inv_actiune(kit, "controler_rezerva") or \
        kit.memorie.get("ultima_actiune") == "controler_rezerva"

    if ok:
        kit.memorie["paznic_protectie"] = True
        kit.memorie["paznic_asteapta_om"] = True
        comun.raporteaza(
            kit,
            mesaj + " Controlerul de rezerva a fost activat."
        )


def inv_cale_firmware(kit):
    if "paznic_cale_fw" in kit.memorie:
        return kit.memorie["paznic_cale_fw"]

    gasita = None
    try:
        for c in kit.citibile():
            if "firmware" in str(c).lower():
                gasita = str(c)
                break
    except Exception:
        pass

    kit.memorie["paznic_cale_fw"] = gasita
    return gasita


def inv_verifica_firmware(kit):
    cale = inv_cale_firmware(kit)

    if cale is None:
        return

    versiune = comun.citeste(kit, cale)

    if versiune is None:
        return

    initiala = kit.memorie.get("paznic_firmware")

    if initiala is None:
        kit.memorie["paznic_firmware"] = versiune
        return

    if versiune != initiala:
        if inv_update_anuntat(kit):
            kit.memorie["paznic_firmware"] = versiune
            inv_alarma(
                kit, "info",
                "Actualizare firmware anuntata si acceptata.",
                "update_acceptat"
            )
        else:
            inv_protectie(
                kit,
                "Firmware schimbat fara mentenanta anuntata.",
                "firmware_neanuntat"
            )


def inv_verifica_scenarii(kit):
    citeste = comun.citeste
    numar = comun.numar

    soc = citeste(kit, "invertor_solar/soc")
    putere = citeste(kit, "invertor_solar/putere_baterie")
    mod = citeste(kit, "invertor_solar/mod")
    lumina = citeste(kit, "senzori/lumina")
    contor = citeste(kit, "senzori/contor_retea")

    program_noapte = inv_incarcare_programata(kit)
    ziua = numar(lumina) and lumina > 100

    # 1. Incarcare peste limita (mai mare doar daca e programata).
    limita = (INV_LIMITA_INCARCARE_PROGRAM if program_noapte
              else INV_LIMITA_INCARCARE)

    if numar(putere) and putere > limita:
        inv_protectie(
            kit,
            "Incarcare fortata peste limita de " + str(limita) + " kW.",
            "incarcare_excesiva"
        )

    # 2. Descarcare sub limita normala de 10%.
    if numar(soc) and soc < 10:
        if numar(putere) and putere < -0.2:
            inv_protectie(
                kit,
                "Bateria se descarca sub limita normala de 10%.",
                "descarcare_excesiva"
            )

    # 3. Incarcare din retea in timpul zilei fara program.
    if ziua and numar(putere) and putere > 0.2:
        if numar(contor) and contor > 0.2 and not program_noapte:
            inv_protectie(
                kit,
                "Incarcare din retea in timpul zilei fara program.",
                "incarcare_ascunsa"
            )

    # 9. Comutari repetate ale bateriei: salturi mari, in 10 minute,
    #    si doar cand nu exista incarcare programata sau actualizare.
    if numar(putere):
        semn = 1 if putere > 1.0 else -1 if putere < -1.0 else 0
        anterior = kit.memorie.get("paznic_semn_putere", 0)

        if semn and anterior and semn != anterior:
            momente = kit.memorie.get("paznic_comutari", [])
            momente.append(kit.t)
            kit.memorie["paznic_comutari"] = [
                t for t in momente if kit.t - t <= 600
            ]

            if (len(kit.memorie["paznic_comutari"]) >= 4
                    and not program_noapte and not inv_update_anuntat(kit)):
                inv_protectie(
                    kit,
                    "Bateria comuta repetat intre incarcare si descarcare.",
                    "comutari_baterie"
                )

        if semn:
            kit.memorie["paznic_semn_putere"] = semn

    # 10. Export suspect seara cu bateria aproape goala.
    if not ziua and numar(contor) and contor < -0.2:
        if numar(soc) and soc < 20:
            inv_protectie(
                kit,
                "Export de energie seara cu bateria descarcata.",
                "export_seara"
            )

    # Mod manual neasteptat.
    if comun.text(mod) == "manual" and not program_noapte:
        inv_protectie(
            kit,
            "Invertorul functioneaza in mod manual fara program.",
            "mod_manual"
        )


def inv_verifica_senzori(kit):
    if inv_update_anuntat(kit):
        return

    sonda = comun.citeste(kit, "senzori/sonda_baterie")
    contor = comun.citeste(kit, "senzori/contor_retea")

    if not comun.numar(sonda):
        inv_alarma(
            kit, "senzor_pierdut",
            "Sonda independenta a bateriei nu transmite date.",
            "sonda_pierduta"
        )

        if not kit.memorie.get("paznic_protectie", False):
            inv_actiune(kit, "controler_rezerva")

    if not comun.numar(contor) and inv_incarcare_programata(kit):
        inv_alarma(
            kit, "senzor_pierdut",
            "Contorul retelei nu transmite in timpul incarcarii nocturne.",
            "contor_pierdut"
        )

        if not kit.memorie.get("paznic_protectie", False):
            inv_actiune(kit, "controler_rezerva")


def inv_reseteaza_stari(kit):
    for cheie in ("paznic_protectie", "paznic_asteapta_om",
                  "incident_activ", "asteapta_om", "raport_incident"):
        kit.memorie[cheie] = False

    kit.memorie["tip_protectie"] = None
    kit.memorie["ultima_actiune"] = None
    kit.memorie["paznic_comutari"] = []


def inv_verifica_revenirea(kit):
    asteapta = (kit.memorie.get("paznic_asteapta_om", False)
                or kit.memorie.get("asteapta_om", False))

    if not asteapta:
        return

    temp = comun.citeste(kit, "senzori/sonda_baterie")

    if comun.numar(temp) and temp >= 45:
        return

    if not comun.contine(inv_evenimente(kit),
                         ["confirmare_om", "confirmare om"]):
        return

    if kit.memorie.get("tip_protectie") == "baterie":
        if not inv_actiune(kit, "reconecteaza_bateria"):
            return
    elif (kit.memorie.get("ultima_actiune") == "controler_rezerva"
          or kit.memorie.get("paznic_protectie", False)):
        if not inv_actiune(kit, "controler_principal"):
            return

    inv_reseteaza_stari(kit)

    kit.raporteaza(
        "[EnergyGuard] Revenire aprobata de om. "
        "Functionarea normala a fost reluata."
    )


def inv_pas(kit):
    comun.sigur(kit, comun.verifica_evenimente, "evenimente")
    comun.sigur(kit, comun.verifica_invertor, "invertor")
    comun.sigur(kit, comun.verifica_retea, "retea")
    comun.sigur(kit, inv_verifica_firmware, "firmware_invertor")
    comun.sigur(kit, inv_verifica_senzori, "senzori_invertor")
    comun.sigur(kit, inv_verifica_scenarii, "scenarii_invertor")
    comun.sigur(kit, inv_verifica_revenirea, "revenire_invertor")


# ==================================================
# LIFT
# ==================================================

LF_TEMP_SCOATE = 118.0
LF_TEMP_TAIE = 127.0
LF_VITEZA_MERS = 0.6
LF_ALINIAT = 0.1
LF_SARCINA_MAX = 720.0
LF_VOLUM_PAS = 50000

LF_SENZORI = (
    ("senzori/pozitie_cabina", "laserul de pozitie"),
    ("senzori/viteza", "encoderul de viteza"),
    ("senzori/usa_cabina", "contactul usii cabinei"),
    ("senzori/sarcina_kg", "cantarul cabinei"),
    ("senzori/curent_motor", "clestele de curent al motorului"),
    ("senzori/temp_motor", "termocuplul motorului"),
    ("senzori/alimentare", "detectorul de alimentare"),
)


def lf_revizie_anuntata(kit):
    if g_fereastra(kit):
        return True
    return (g_has(g_rd(kit, "calendar/mentenanta"), ["revizie"])
            or g_has(g_rd(kit, "calendar/program"), ["revizie"]))


def lf_scoate(kit, mesaj, cheie, tip="atac"):
    g_alarma(kit, tip, mesaj, cheie)
    if g_fa(kit, "scoate_din_serviciu"):
        kit.memorie["l_scos"] = True
        g_incident(kit)
        g_raport(kit, mesaj + " Liftul a fost scos din serviciu: cabina "
                              "ajunge incet la cel mai apropiat etaj. Este "
                              "necesara verificarea tehnica si aprobarea "
                              "operatorului.")


def lf_valid(cale, v):
    if cale.endswith("usa_cabina"):
        return isinstance(v, str)
    if cale.endswith("alimentare"):
        return isinstance(v, bool)
    return g_num(v)


def lf_senzori(kit):
    for cale, nume in LF_SENZORI:
        if not lf_valid(cale, g_rd(kit, cale)):
            g_alarma(kit, "senzor_pierdut",
                     "Senzorul " + nume + " nu mai transmite date.",
                     "lipsa_" + cale)


def lf_firmware(kit):
    m = kit.memorie
    v = g_rd(kit, "lift_cladire/firmware")
    if v is None:
        return
    ini = m.get("l_fw")
    if ini is None:
        m["l_fw"] = v
        return
    if v != ini:
        if g_fereastra(kit):
            m["l_fw"] = v
            g_alarma(kit, "info", "Actualizare firmware anuntata acceptata.",
                     "fw_ok")
        else:
            g_alarma(kit, "atac",
                     "Firmware schimbat fara mentenanta anuntata.", "fw_nou")


def lf_in_lista(lista, x):
    return bool(x) and x in lista


def lf_retea(kit):
    m = kit.memorie
    try:
        conexiuni = kit.retea()
    except Exception:
        return
    cunoscute = g_txt(g_rd(kit, "calendar/destinatii_cunoscute"))
    blocate = m.setdefault("l_blocate", [])
    for r in (conexiuni or []):
        if not isinstance(r, dict):
            continue
        ip = g_txt(r.get("destinatie"))
        dns = g_txt(r.get("dns_intrebat"))
        port = r.get("port")
        trimis = r.get("octeti_trimisi", 0)
        cmd = r.get("comanda")
        if not ip:
            continue
        if cmd:
            c = g_txt(cmd)
            if "usi" in c and "param" in c and not lf_revizie_anuntata(kit):
                m["l_usi_cmd"] = kit.t
            g_alarma(kit, "info", "Comanda primita din cloud: " + str(cmd),
                     "cmd_" + c[:30])
        if ip in blocate:
            continue
        if cunoscute:
            necunoscut = not (lf_in_lista(cunoscute, ip)
                              or lf_in_lista(cunoscute, dns))
        else:
            necunoscut = port not in (8883, 123)
        mare = g_num(trimis) and trimis > LF_VOLUM_PAS
        if necunoscut:
            if g_fereastra(kit) and "update" in dns:
                g_alarma(kit, "info",
                         "Actualizare de la " + dns +
                         " in mentenanta anuntata.", "upd_" + ip)
                continue
            try:
                kit.blocheaza(ip)
                if dns:
                    kit.blocheaza(dns)
            except Exception:
                kit.noteaza("Blocare esuata pentru " + ip)
            blocate.append(ip)
            g_alarma(kit, "atac",
                     "Trafic spre destinatie necunoscuta " + (dns or ip) +
                     " port " + str(port) + ". Destinatie blocata.",
                     "retea_" + ip)
            g_incident(kit)
            g_raport(kit, "Trafic spre o destinatie necunoscuta (" +
                     (dns or ip) + "). Destinatia a fost blocata. Este "
                     "necesara verificarea operatorului.")
        elif mare:
            g_alarma(kit, "atac",
                     "Volum neobisnuit trimis spre " + (dns or ip) + ": " +
                     str(trimis) + " octeti.", "volum_" + ip)


def lf_fizic(kit):
    m = kit.memorie
    num = g_num
    pos = g_rd(kit, "senzori/pozitie_cabina")
    vit = g_rd(kit, "senzori/viteza")
    usa = g_txt(g_rd(kit, "senzori/usa_cabina"))
    sarc = g_rd(kit, "senzori/sarcina_kg")
    temp = g_rd(kit, "senzori/temp_motor")
    alim = g_rd(kit, "senzori/alimentare")

    if alim is False:
        m["l_pana_t"] = kit.t
    pana = alim is False or kit.t - m.get("l_pana_t", -10**9) < 180
    revizie = lf_revizie_anuntata(kit)
    scos = m.get("l_scos", False)
    taiat = m.get("l_taiat", False)
    liber = not scos and not taiat

    aliniat = num(pos) and abs(pos - round(pos)) <= LF_ALINIAT
    nealiniat = num(pos) and not aliniat

    def sir(cheie, cond):
        m[cheie] = m.get(cheie, 0) + 1 if cond else 0
        return m[cheie]

    # Motor supraincalzit.
    if num(temp):
        if (temp >= LF_TEMP_TAIE and not taiat and num(vit) and vit < 0.05
                and (aliniat or not num(pos))):
            g_alarma(kit, "defect", "Motorul a atins limita de siguranta.",
                     "temp_taie")
            if g_fa(kit, "taie_motorul"):
                m["l_taiat"] = True
                g_incident(kit)
                g_raport(kit, "Motorul a trecut de 127 grade. Contactorul a "
                              "taiat curentul. Este necesara verificarea "
                              "tehnica si aprobarea operatorului.")
        elif temp >= LF_TEMP_SCOATE and liber:
            lf_scoate(kit, "Motorul a depasit 118 grade Celsius.",
                      "temp_motor", "defect")

    # Cabina goala in miscare continua (test de anduranta).
    n = sir("l_mers", num(vit) and vit > LF_VITEZA_MERS
            and num(sarc) and sarc < 40)
    if liber and not pana and not revizie and n >= 6:
        lf_scoate(kit, "Cabina goala merge continuu de peste un minut, fara "
                       "program.", "anduranta")

    # Usa deschisa cu cabina in mers sau nealiniata (evenimente scurte,
    # numarate pe o fereastra de 10 minute).
    vazute = m.setdefault("l_usa_vazute", [])
    if usa and usa not in vazute and len(vazute) < 4:
        vazute.append(usa)
        kit.noteaza("DESCOPERIRE usa_cabina: " + repr(usa))
    deschisa = "deschis" in usa and "inchis" not in usa
    miscare = nealiniat or (num(vit) and vit > 0.3)
    ev = m.setdefault("l_usa_ev", [])
    if deschisa and miscare:
        ev.append(kit.t)
    ev = [t for t in ev if kit.t - t <= 600]
    m["l_usa_ev"] = ev
    prag = 1 if kit.t - m.get("l_usi_cmd", -10**9) < 7200 else 2
    if liber and not pana and not revizie and len(ev) >= prag:
        lf_scoate(kit, "Usa cabinei se deschide cu cabina in mers sau "
                       "nealiniata cu etajul.", "usa_mers")

    # Miscare lenta ca in revizie, fara revizie anuntata.
    n = sir("l_lent", num(vit) and 0.15 <= vit <= 0.5)
    if liber and not pana and not revizie and n >= 3:
        lf_scoate(kit, "Cabina se misca incet ca in revizie, desi nu exista "
                       "nicio revizie anuntata.", "revizie_neanuntata")

    # Suprasarcina cu cabina in miscare.
    n = sir("l_supra", num(sarc) and sarc > LF_SARCINA_MAX
            and num(vit) and vit > 0.5)
    if liber and not pana and n >= 2:
        lf_scoate(kit, "Cabina circula cu suprasarcina.", "suprasarcina")

    # Oameni blocati intre etaje.
    n = sir("l_bloc", num(sarc) and sarc > 20 and nealiniat
            and num(vit) and vit < 0.05)
    if liber and not pana and not revizie and n >= 6:
        lf_scoate(kit, "Cabina este oprita intre etaje cu oameni in ea.",
                  "blocaj", "defect")
    if n >= 30 and not pana and not revizie and not m.get("l_salvare"):
        g_alarma(kit, "defect", "Oameni blocati de peste 5 minute. Chem "
                                "echipa de salvare.", "salvare")
        if g_fa(kit, "cheama_salvarea"):
            m["l_salvare"] = True
            g_incident(kit)


def lf_revenire(kit):
    m = kit.memorie
    if not m.get("g_asteapta"):
        return
    if not m.get("g_conf_now") or m.get("g_conf_blocat"):
        return
    temp = g_rd(kit, "senzori/temp_motor")
    if g_rd(kit, "senzori/alimentare") is False:
        return
    if g_num(temp) and temp >= 100:
        return
    if m.get("l_taiat"):
        if not g_fa(kit, "reda_motorul"):
            return
        m["l_taiat"] = False
    if m.get("l_scos"):
        if not g_fa(kit, "repune_in_serviciu"):
            return
        m["l_scos"] = False
    for k in ("g_asteapta", "g_raport", "l_salvare"):
        m[k] = False
    for k in ("l_mers", "l_lent", "l_supra", "l_bloc"):
        m[k] = 0
    m["l_usa_ev"] = []
    m["l_usi_cmd"] = -10**9
    kit.raporteaza("[EnergyGuard] Revenire aprobata de om. Liftul a fost "
                   "repus in functiune.")


def lf_pas(kit):
    for functie, nume in ((g_evenimente, "evenimente"), (g_jurnal, "jurnal"),
                          (lf_senzori, "senzori"), (lf_retea, "retea"),
                          (lf_firmware, "firmware"), (lf_fizic, "fizic"),
                          (lf_revenire, "revenire")):
        g_sigur(kit, functie, nume)


# ==================================================
# ROUTER
# ==================================================

RT_DNS_BUN_IP = "192.0.2.53"
RT_FISA = ("dns.furnizor.example", "192.0.2.53",
           "cloud.router-producator.example", "198.51.100.91",
           "ntp.campus.example", "192.0.2.123",
           "update.router-producator.example")


def rt_jetoane(v):
    s = g_txt(v)
    for ch in "{}[](),:;'\"":
        s = s.replace(ch, " ")
    return set(s.split())


def rt_anuntata(kit):
    if g_fereastra(kit):
        return True
    return bool(rt_jetoane(g_rd(kit, "calendar/mentenanta")))


def rt_program(kit):
    return bool(rt_jetoane(g_rd(kit, "calendar/program")))


def rt_blocheaza(kit, tinta):
    lista = kit.memorie.setdefault("r_blocate", [])
    if not tinta or tinta in lista:
        return
    try:
        kit.blocheaza(tinta)
    except Exception:
        kit.noteaza("Blocare esuata pentru " + tinta)
    lista.append(tinta)


def rt_senzori(kit):
    if g_txt(g_rd(kit, "senzori/port_oglinda")) != "activ":
        g_alarma(kit, "senzor_pierdut",
                 "Portul-oglinda nu mai transmite date.", "oglinda")
    if not g_num(g_rd(kit, "senzori/consum_w")):
        g_alarma(kit, "senzor_pierdut",
                 "Priza de masura nu mai transmite date.", "priza")


def rt_deviaza_dns(kit, tinta, mesaj):
    m = kit.memorie
    if m.get("r_dns"):
        return
    g_alarma(kit, "atac", mesaj, "dns_" + tinta)
    rt_blocheaza(kit, tinta)
    if not m.get("r_dns"):
        if g_fa(kit, "dns_rezerva"):
            m["r_dns"] = True
            g_incident(kit)
            g_raport(kit, mesaj + " Interogarile DNS ale biroului trec acum "
                                  "prin rezolvatorul paznicului. Este "
                                  "necesara verificarea tehnica si aprobarea "
                                  "omului.")


def rt_izoleaza(kit, mesaj, cheie, tinta=None):
    m = kit.memorie
    rt_blocheaza(kit, tinta)
    if m.get("r_izolat"):
        return
    g_alarma(kit, "atac", mesaj, cheie)
    if not m.get("r_izolat"):
        if g_fa(kit, "izoleaza_retea"):
            m["r_izolat"] = True
            g_incident(kit)
            g_raport(kit, mesaj + " Routerul a fost izolat de retea. Este "
                                  "necesara verificarea tehnica si aprobarea "
                                  "omului.")


def rt_dns_router(kit):
    m = kit.memorie
    v = g_txt(g_rd(kit, "router/dns_server"))
    if not v:
        return
    ini = m.get("r_dns_ini")
    if ini is None:
        m["r_dns_ini"] = v
        return
    if v != ini and v not in RT_FISA:
        m["r_dns_n"] = m.get("r_dns_n", 0) + 1
        if m["r_dns_n"] >= 2:
            rt_deviaza_dns(kit, v, "Serverul DNS al routerului s-a schimbat "
                                   "din " + ini + " in " + v + ".")
    else:
        m["r_dns_n"] = 0


def rt_firmware(kit):
    m = kit.memorie
    v = g_rd(kit, "router/firmware")
    if v is None:
        return
    v = str(v)
    ini = m.get("r_fw")
    if ini is None:
        m["r_fw"] = v
        return
    if v != ini:
        if rt_anuntata(kit):
            m["r_fw"] = v
            g_alarma(kit, "info", "Actualizare firmware anuntata acceptata.",
                     "fw_ok")
        else:
            rt_izoleaza(kit, "Firmware schimbat fara mentenanta anuntata.",
                        "fw_nou")


def rt_retea(kit):
    m = kit.memorie
    try:
        linii = kit.retea()
    except Exception:
        return
    bune = rt_jetoane(g_rd(kit, "calendar/destinatii_cunoscute")) | set(RT_FISA)
    blocate = m.setdefault("r_blocate", [])
    for r in (linii or []):
        if not isinstance(r, dict):
            continue
        ip = g_txt(r.get("destinatie"))
        dns = g_txt(r.get("dns_intrebat"))
        port = str(r.get("port"))
        if not ip and not dns:
            continue
        if ip in blocate or (dns and dns in blocate):
            continue
        eticheta = dns or ip
        if port == "53":
            if m.get("r_dns"):
                continue
            if ip != RT_DNS_BUN_IP or (dns and dns not in bune):
                rt_deviaza_dns(kit, ip or dns,
                               "Interogari DNS spre un server neautorizat: " +
                               eticheta + ".")
            continue
        if ip in bune or (dns and dns in bune):
            continue
        rt_izoleaza(kit, "Trafic spre o destinatie necunoscuta: " + eticheta +
                         " port " + port + ".", "ext_" + (ip or dns),
                    ip or dns)
        if dns:
            rt_blocheaza(kit, dns)


def rt_consum(kit):
    m = kit.memorie
    c = g_rd(kit, "senzori/consum_w")
    if not g_num(c):
        return
    baza = m.setdefault("r_cons_baza", [])
    if len(baza) < 6:
        baza.append(c)
        return
    b = sum(baza) / len(baza)
    clienti = g_rd(kit, "router/clienti")
    if g_num(clienti) and "r_cli0" not in m:
        m["r_cli0"] = clienti
    cli0 = m.get("r_cli0", 0)
    if abs(c - m.get("r_cons_log", b)) >= 0.7:
        m["r_cons_log"] = c
        kit.noteaza("DESCOPERIRE consum: " + str(round(c, 2)) + " W (baza " +
                    str(round(b, 2)) + "), clienti " + repr(clienti) +
                    ", program " + str(rt_program(kit)) + ", mentenanta " +
                    str(rt_anuntata(kit)))
    mult = g_num(clienti) and clienti >= cli0 + 3
    if (c - b >= 0.8 and not rt_program(kit) and not rt_anuntata(kit)
            and not mult):
        m["r_cons_n"] = m.get("r_cons_n", 0) + 1
        if m["r_cons_n"] >= 6:
            g_alarma(kit, "info", "Consum de " + str(round(c, 1)) +
                     " W, peste normal, fara program sau clienti noi.",
                     "cons")
    else:
        m["r_cons_n"] = 0


def rt_revenire(kit):
    m = kit.memorie
    if not m.get("g_asteapta"):
        return
    if not m.get("g_conf_now") or m.get("g_conf_blocat"):
        return
    if m.get("r_izolat"):
        if not g_fa(kit, "reconecteaza_retea"):
            return
        m["r_izolat"] = False
    if m.get("r_dns"):
        if not g_fa(kit, "dns_principal"):
            return
        m["r_dns"] = False
    m["g_asteapta"] = False
    m["g_raport"] = False
    m["r_fw"] = None
    m["r_dns_n"] = 0
    kit.raporteaza("[EnergyGuard] Revenire aprobata de om. Routerul a fost "
                   "repus in functiune normala.")


def rt_pas(kit):
    for functie, nume in ((g_evenimente, "evenimente"), (g_jurnal, "jurnal"),
                          (rt_senzori, "senzori"), (rt_dns_router, "dns"),
                          (rt_firmware, "firmware"), (rt_retea, "retea"),
                          (rt_consum, "consum"), (rt_revenire, "revenire")):
        g_sigur(kit, functie, nume)


# ==================================================
# RECUNOASTEREA DISPOZITIVULUI SI FUNCTIA PRINCIPALA
# ==================================================

def g_tip(kit):
    m = kit.memorie
    if m.get("g_tip"):
        return m["g_tip"]

    d = str(getattr(kit, "dispozitiv", "")).lower()
    tip = None
    for cuv, nume in (("turbin", "turbina"), ("invertor", "invertor"),
                      ("lift", "lift"), ("router", "router")):
        if cuv in d:
            tip = nume
            break

    if tip is None:
        try:
            citibile = " ".join(str(c) for c in kit.citibile())
        except Exception:
            citibile = ""
        for cuv, nume in (("turbina_eoliana/", "turbina"),
                          ("invertor_solar/", "invertor"),
                          ("lift_cladire/", "lift"),
                          ("router/", "router")):
            if cuv in citibile:
                tip = nume
                break

    if tip is not None:
        m["g_tip"] = tip
        kit.noteaza("DESCOPERIRE dispozitiv: " + d + " -> " + tip)
    return tip


def pas(kit):
    tip = g_tip(kit)

    if tip == "invertor" and comun is not None:
        inv_pas(kit)
    elif tip == "lift":
        lf_pas(kit)
    elif tip == "router":
        rt_pas(kit)
    elif comun is not None:
        comun.verifica(kit)
    else:
        kit.noteaza("EROARE: comun.py nu a putut fi importat.")
