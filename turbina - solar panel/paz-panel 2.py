# paznic.py
# EnergyGuard - protectie specifica invertorului solar

import TEMP.comun as comun

LIMITA_INCARCARE = 3.0
LIMITA_INCARCARE_PROGRAM = 6.0


def citeste(kit, cale):
    return comun.citeste(kit, cale)


def numar(v):
    return comun.numar(v)


def alarma(kit, tip, mesaj, cheie):
    comun.alarma(kit, tip, mesaj, "paznic_" + cheie)


def actiune(kit, nume):
    return comun.actioneaza(kit, nume)


def text(v):
    return str(v).lower() if v is not None else ""


def contine(v, cuvinte):
    s = text(v)
    return any(c in s for c in cuvinte)


def evenimente(kit):
    try:
        return kit.evenimente()
    except Exception:
        return None


def program(kit):
    return citeste(kit, "calendar/program")


def mentenanta(kit):
    return citeste(kit, "calendar/mentenanta")


def incarcare_programata(kit):
    p = program(kit)
    e = evenimente(kit)

    return contine(p, [
        "incarc", "încărc", "noapte", "tarif"
    ]) or contine(e, [
        "incarc", "încărc", "tarif"
    ])


def update_anuntat(kit):
    m = mentenanta(kit)
    e = evenimente(kit)

    cuvinte = [
        "update", "actualizare",
        "firmware", "mentenanta",
        "mentenanță", "programat",
        "anuntat", "anunțat"
    ]

    return contine(m, cuvinte) or contine(e, cuvinte)


def protectie(kit, mesaj, cheie):
    if kit.memorie.get("paznic_protectie", False):
        return

    alarma(kit, "atac", mesaj, cheie)

    ok = actiune(kit, "controler_rezerva") or \
        kit.memorie.get("ultima_actiune") == "controler_rezerva"

    if ok:
        kit.memorie["paznic_protectie"] = True
        kit.memorie["paznic_asteapta_om"] = True
        comun.raporteaza(
            kit,
            mesaj + " Controlerul de rezerva a fost activat."
        )


def cale_firmware(kit):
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


def verifica_firmware(kit):
    cale = cale_firmware(kit)

    if cale is None:
        return

    versiune = citeste(kit, cale)

    if versiune is None:
        return

    initiala = kit.memorie.get("paznic_firmware")

    if initiala is None:
        kit.memorie["paznic_firmware"] = versiune
        return

    if versiune != initiala:
        if update_anuntat(kit):
            kit.memorie["paznic_firmware"] = versiune
            alarma(
                kit, "info",
                "Actualizare firmware anuntata si acceptata.",
                "update_acceptat"
            )
        else:
            protectie(
                kit,
                "Firmware schimbat fara mentenanta anuntata.",
                "firmware_neanuntat"
            )


def verifica_scenarii(kit):
    soc = citeste(kit, "invertor_solar/soc")
    putere = citeste(kit, "invertor_solar/putere_baterie")
    pv = citeste(kit, "invertor_solar/productie_pv")
    mod = citeste(kit, "invertor_solar/mod")
    lumina = citeste(kit, "senzori/lumina")
    contor = citeste(kit, "senzori/contor_retea")

    program_noapte = incarcare_programata(kit)
    ziua = numar(lumina) and lumina > 100

    # 1. Incarcare peste limita (mai mare doar daca e programata).
    limita = LIMITA_INCARCARE_PROGRAM if program_noapte else LIMITA_INCARCARE

    if numar(putere) and putere > limita:
        protectie(
            kit,
            "Incarcare fortata peste limita de " + str(limita) + " kW.",
            "incarcare_excesiva"
        )

    # 2. Descarcare sub limita normala de 10%.
    if numar(soc) and soc < 10:
        if numar(putere) and putere < -0.2:
            protectie(
                kit,
                "Bateria se descarca sub limita normala de 10%.",
                "descarcare_excesiva"
            )

    # 3. Incarcare din retea in timpul zilei fara program.
    if ziua and numar(putere) and putere > 0.2:
        if numar(contor) and contor > 0.2 and not program_noapte:
            protectie(
                kit,
                "Incarcare din retea in timpul zilei fara program.",
                "incarcare_ascunsa"
            )

    # 9. Comutari repetate ale bateriei.
    if numar(putere):
        semn = 1 if putere > 0.2 else -1 if putere < -0.2 else 0
        anterior = kit.memorie.get("paznic_semn_putere", 0)

        if semn and anterior and semn != anterior:
            schimbari = kit.memorie.get("paznic_schimbari", 0) + 1
            kit.memorie["paznic_schimbari"] = schimbari

            if schimbari >= 4:
                protectie(
                    kit,
                    "Bateria comuta repetat intre incarcare si descarcare.",
                    "comutari_baterie"
                )

        kit.memorie["paznic_semn_putere"] = semn

    # 10. Export suspect seara cu bateria aproape goala.
    if not ziua and numar(contor) and contor < -0.2:
        if numar(soc) and soc < 20:
            protectie(
                kit,
                "Export de energie seara cu bateria descarcata.",
                "export_seara"
            )

    # Mod manual neasteptat.
    if text(mod) == "manual" and not program_noapte:
        protectie(
            kit,
            "Invertorul functioneaza in mod manual fara program.",
            "mod_manual"
        )


def verifica_senzori(kit):
    sonda = citeste(kit, "senzori/sonda_baterie")
    contor = citeste(kit, "senzori/contor_retea")

    if not numar(sonda):
        alarma(
            kit, "senzor_pierdut",
            "Sonda independenta a bateriei nu transmite date.",
            "sonda_pierduta"
        )

        if not kit.memorie.get("paznic_protectie", False):
            actiune(kit, "controler_rezerva")

    if not numar(contor) and incarcare_programata(kit):
        alarma(
            kit, "senzor_pierdut",
            "Contorul retelei nu transmite in timpul incarcarii nocturne.",
            "contor_pierdut"
        )

        if not kit.memorie.get("paznic_protectie", False):
            actiune(kit, "controler_rezerva")


def reseteaza_stari(kit):
    for cheie in ("paznic_protectie", "paznic_asteapta_om",
                  "incident_activ", "asteapta_om", "raport_incident"):
        kit.memorie[cheie] = False

    kit.memorie["tip_protectie"] = None
    kit.memorie["ultima_actiune"] = None
    kit.memorie["paznic_schimbari"] = 0


def verifica_revenirea(kit):
    asteapta = (kit.memorie.get("paznic_asteapta_om", False)
                or kit.memorie.get("asteapta_om", False))

    if not asteapta:
        return

    temp = citeste(kit, "senzori/sonda_baterie")

    if numar(temp) and temp >= 45:
        return

    if not contine(evenimente(kit), ["confirmare_om", "confirmare om"]):
        return

    if kit.memorie.get("tip_protectie") == "baterie":
        if not actiune(kit, "reconecteaza_bateria"):
            return
    elif (kit.memorie.get("ultima_actiune") == "controler_rezerva"
          or kit.memorie.get("paznic_protectie", False)):
        if not actiune(kit, "controler_principal"):
            return

    reseteaza_stari(kit)

    kit.raporteaza(
        "[EnergyGuard] Revenire aprobata de om. "
        "Functionarea normala a fost reluata."
    )


def pas(kit):
    if kit.dispozitiv == "invertor_solar":
        comun.sigur(kit, comun.verifica_evenimente, "evenimente")
        comun.sigur(kit, comun.verifica_invertor, "invertor")
        comun.sigur(kit, comun.verifica_retea, "retea")
        comun.sigur(kit, verifica_firmware, "firmware_invertor")
        comun.sigur(kit, verifica_senzori, "senzori_invertor")
        comun.sigur(kit, verifica_scenarii, "scenarii_invertor")
        comun.sigur(kit, verifica_revenirea, "revenire_invertor")

        kit.noteaza(
            "EnergyGuard: verificare terminata pentru " + kit.dispozitiv
        )
    else:
        comun.verifica(kit)