# comun.py
# EnergyGuard - protectie comuna pentru turbina eoliana si invertor solar


CONFIG = {
  "turbina_eoliana": {
    "abatere_vant": 1.5,
    "abatere_turatie": 3.0,
    "abatere_vibratii": 1.0,
    "abatere_putere": 1.0,
    "vibratii_critice": 7.0,
    "timp_vibratii": 900,
    "temperatura_critica": 130.0,
    "turatie_critica": 90.0,
    "turatie_imediat": 110.0
  },

  "invertor_solar": {
    "abatere_curent": 0.5,
    "abatere_retea": 0.5,
    "abatere_temperatura": 5.0,
    "temperatura_critica": 50.0,
    "soc_critic": 5.0
  }
}

PORTURI_OK = (443, 123)
VOLUM_PAS = 50000


# --------------------------------------------------
# FUNCTII GENERALE
# --------------------------------------------------

def numar(valoare):
  return isinstance(valoare, (int, float)) and not isinstance(valoare, bool)


def citeste(kit, cale):
  try:
    return kit.citeste(cale)
  except Exception:
    return None


def text(valoare):
  if valoare is None:
    return ""
  return str(valoare).lower()


def contine(valoare, cuvinte):
  continut = text(valoare)
  return any(cuvant in continut for cuvant in cuvinte)


def sigur(kit, functie, nume):
  # un modul care crapa nu trebuie sa opreasca restul protectiilor
  try:
    functie(kit)
  except Exception as e:
    kit.noteaza("EROARE in " + nume + ": " + repr(e))


def alarma(kit, tip, mesaj, cheie):
  cheia = "alarma_activa_" + cheie

  if kit.memorie.get(cheia, False):
    return

  kit.alarma(tip, mesaj)
  kit.memorie[cheia] = True


def reseteaza_alarma(kit, cheie):
  kit.memorie["alarma_activa_" + cheie] = False


def raporteaza(kit, mesaj):
  if kit.memorie.get("raport_incident", False):
    return

  kit.raporteaza("[EnergyGuard] " + mesaj)
  kit.memorie["raport_incident"] = True


def actioneaza(kit, nume):
  if kit.memorie.get("ultima_actiune") == nume:
    return False

  try:
    disponibile = kit.actiuni_disponibile()
  except Exception:
    return False

  if nume not in disponibile:
    return False

  try:
    kit.actioneaza(nume)
    kit.memorie["ultima_actiune"] = nume
    return True
  except Exception:
    return False


# --------------------------------------------------
# EVENIMENTE SI MENTENANTA
# --------------------------------------------------

def citeste_evenimente(kit):
  try:
    return kit.evenimente()
  except Exception:
    return None


def verifica_evenimente(kit):
  rezultat = citeste_evenimente(kit)

  anterior = kit.memorie.get("evenimente_anterioare")

  if repr(rezultat) != anterior:
    kit.noteaza("Evenimente: " + repr(rezultat))
    kit.memorie["evenimente_anterioare"] = repr(rezultat)

  return rezultat


def programat(kit):
  mentenanta = citeste(kit, "calendar/mentenanta")
  program = citeste(kit, "calendar/program")
  eveniment = kit.memorie.get("evenimente_anterioare", "")

  continut = (
    text(mentenanta) + " " +
    text(program) + " " +
    text(eveniment)
  )

  cuvinte = [
    "service",
    "mentenanta",
    "mentenanță",
    "actualizare",
    "update",
    "firmware",
    "programat",
    "anuntat",
    "anunțat"
  ]

  return contine(continut, cuvinte)


def in_service(kit):
  mentenanta = citeste(kit, "calendar/mentenanta")
  eveniment = kit.memorie.get("evenimente_anterioare", "")

  continut = text(mentenanta) + " " + text(eveniment)

  cuvinte = [
    "service",
    "mentenanta",
    "mentenanță",
    "verificare tehnica",
    "verificare tehnică",
    "test supraturare",
    "test de supraturare"
  ]

  return contine(continut, cuvinte)


# --------------------------------------------------
# GESTIONAREA INCIDENTELOR
# --------------------------------------------------

def incident(kit, mesaj, cheie, actiune):
  if kit.memorie.get("incident_activ", False):
    return

  alarma(kit, "atac", mesaj, cheie)

  if actioneaza(kit, actiune):
    kit.memorie["incident_activ"] = True
    kit.memorie["asteapta_om"] = True
    kit.memorie["tip_protectie"] = "rezerva"

    raporteaza(
      kit,
      mesaj +
      " A fost activat controlerul de rezerva. "
      "Este necesara verificarea tehnica si aprobarea operatorului."
    )


def oprire_urgenta(kit, mesaj, cheie):
  if kit.memorie.get("incident_activ", False):
    if kit.memorie.get("tip_protectie") == "oprire":
      return

  alarma(kit, "defect", mesaj, cheie)

  if actioneaza(kit, "opreste_turbina"):
    kit.memorie["incident_activ"] = True
    kit.memorie["asteapta_om"] = True
    kit.memorie["tip_protectie"] = "oprire"

    raporteaza(
      kit,
      mesaj +
      " Turbina a fost oprita pentru siguranta. "
      "Este necesara repararea si aprobarea operatorului."
    )


# --------------------------------------------------
# COMPARAREA SENZORILOR
# --------------------------------------------------

def compara(kit, cale_dispozitiv, cale_senzor, abatere, nume):
  raportat = citeste(kit, cale_dispozitiv)
  masurat = citeste(kit, cale_senzor)

  cheie = "abatere_" + nume

  # Lipsa datelor nu inseamna automat atac sau defect.
  # Senzorii sunt verificati separat.
  if not numar(raportat) or not numar(masurat):
    return None

  diferenta = abs(raportat - masurat)

  if diferenta > abatere:
    alarma(
      kit,
      "atac",
      "Neconcordanta la " + nume +
      ": valoare raportata=" + str(raportat) +
      ", valoare independenta=" + str(masurat) + ".",
      cheie
    )
    return False

  reseteaza_alarma(kit, cheie)
  return True


# --------------------------------------------------
# VERIFICAREA FIRMWARE-ULUI
# --------------------------------------------------

def verifica_firmware(kit):
  versiune = citeste(kit, "turbina_eoliana/firmware")

  if versiune is None:
    return

  initiala = kit.memorie.get("firmware_initial")

  if initiala is None:
    kit.memorie["firmware_initial"] = versiune
    return

  if versiune == initiala:
    return

  if programat(kit):
    kit.memorie["firmware_initial"] = versiune

    alarma(
      kit,
      "info",
      "A fost detectata o actualizare firmware programata.",
      "firmware_programat"
    )
    return

  incident(
    kit,
    "Firmware-ul turbinei s-a schimbat fara mentenanta anuntata.",
    "firmware_neautorizat",
    "controler_rezerva"
  )


# --------------------------------------------------
# SECURITATEA RETELEI (dupa comportament, nu dupa nume)
# --------------------------------------------------

def verifica_retea(kit):
  try:
    conexiuni = kit.retea()
  except Exception:
    return

  blocate = kit.memorie.setdefault("blocate", [])

  for r in (conexiuni or []):
    if not isinstance(r, dict):
      continue

    dest = str(r.get("destinatie"))

    if dest in blocate:
      continue

    port = r.get("port")
    trimis = r.get("octeti_trimisi", 0)

    if not numar(trimis):
      trimis = 0

    motive = []

    if port not in PORTURI_OK:
      motive.append("port neobisnuit " + str(port))

    if trimis > VOLUM_PAS:
      motive.append(
        "volum mare trimis intr-un pas (" + str(trimis) + " octeti)"
      )

    if not motive:
      continue

    if programat(kit):
      alarma(
        kit,
        "info",
        "Trafic neobisnuit in mentenanta anuntata spre " + dest + ".",
        "ment_" + dest
      )
      continue

    try:
      kit.blocheaza(dest)
      blocate.append(dest)
    except Exception:
      pass

    alarma(
      kit,
      "atac",
      "Trafic suspect spre " + dest + ": " + ", ".join(motive) + ".",
      "retea_" + dest
    )

    kit.memorie["incident_activ"] = True
    kit.memorie["asteapta_om"] = True
    kit.memorie["tip_protectie"] = "retea"

    raporteaza(
      kit,
      "Trafic de retea suspect spre " + dest + " (" + ", ".join(motive) +
      "). Destinatia a fost blocata. Este necesara verificarea operatorului."
    )


# --------------------------------------------------
# PROTECTIA TURBINEI EOLIENE
# --------------------------------------------------

def verifica_turbina(kit):
  c = CONFIG["turbina_eoliana"]

  service = in_service(kit)
  actualizare = programat(kit)

  # In timpul mentenantei sau actualizarii nu comparam
  # temporar valorile care pot deveni indisponibile.
  if service or actualizare:
    vant = None
    turatie = None
    vibratii = None
    putere = None
  else:
    vant = compara(
      kit,
      "turbina_eoliana/viteza_vant",
      "senzori/anemometru",
      c["abatere_vant"],
      "vant"
    )

    turatie = compara(
      kit,
      "turbina_eoliana/turatie",
      "senzori/turometru",
      c["abatere_turatie"],
      "turatie"
    )

    vibratii = compara(
      kit,
      "turbina_eoliana/vibratii",
      "senzori/vibratii",
      c["abatere_vibratii"],
      "vibratii"
    )

    putere = compara(
      kit,
      "turbina_eoliana/putere",
      "senzori/contor",
      c["abatere_putere"],
      "putere"
    )

  # Citirea senzorilor independenti.
  anemometru = citeste(kit, "senzori/anemometru")
  temp = citeste(kit, "senzori/temp_generator")
  vib = citeste(kit, "senzori/vibratii")
  rpm = citeste(kit, "senzori/turometru")
  putere_real = citeste(kit, "senzori/contor")

  # Starea "oprita recent": turbina statica 30 s la rand,
  # fara incident provocat de noi (semn de vizita de service).
  if numar(rpm) and rpm < 5 and numar(putere_real) and putere_real < 1.0:
    kit.memorie["pasi_stationar"] = kit.memorie.get("pasi_stationar", 0) + 1
  else:
    kit.memorie["pasi_stationar"] = 0

  if (kit.memorie["pasi_stationar"] >= 3
      and not kit.memorie.get("incident_activ", False)):
    kit.memorie["stationar_t"] = kit.t

  dupa_oprire = (
    not kit.memorie.get("incident_activ", False)
    and kit.t - kit.memorie.get("stationar_t", -10**9) < 7200
  )

  # Detectarea pierderii anemometrului.
  if not numar(anemometru):
    alarma(
      kit,
      "senzor_pierdut",
      "Anemometrul nu mai transmite date.",
      "anemometru_pierdut"
    )
  else:
    reseteaza_alarma(kit, "anemometru_pierdut")

  # Detectarea pierderii turometrului.
  if not numar(rpm):
    alarma(
      kit,
      "senzor_pierdut",
      "Turometrul independent nu mai transmite date.",
      "turometru_pierdut"
    )
  else:
    reseteaza_alarma(kit, "turometru_pierdut")

  # Detectarea pierderii senzorului de vibratii.
  if not numar(vib):
    alarma(
      kit,
      "senzor_pierdut",
      "Senzorul independent de vibratii nu mai transmite date.",
      "vibratii_pierdute"
    )
  else:
    reseteaza_alarma(kit, "vibratii_pierdute")

  # Detectarea firmware-ului si a conexiunilor suspecte.
  sigur(kit, verifica_firmware, "firmware")
  sigur(kit, verifica_retea, "retea")

  # Protectia termica ramane activa si in timpul mentenantei.
  if numar(temp) and temp >= c["temperatura_critica"]:
    oprire_urgenta(
      kit,
      "Temperatura generatorului a depasit limita de 130 grade Celsius.",
      "temperatura_critica"
    )
    return

  # Supraturatia: dupa o oprire de service, 90-110 rot/min este doar
  # supravegheata (test al tehnicianului); de la 110 se opreste mereu.
  if numar(rpm) and rpm >= c["turatie_critica"] and not service:
    if dupa_oprire and rpm < c["turatie_imediat"]:
      alarma(
        kit,
        "info",
        "Turatie peste 90 rot/min dupa o oprire recenta; probabil test "
        "de service. Supraveghez, opresc la 110 rot/min.",
        "turatie_test"
      )
    else:
      oprire_urgenta(
        kit,
        "Turatie periculoasa detectata de turometrul independent.",
        "turatie_critica"
      )
      return

  # Vibratiile excesive trebuie sa persiste 15 minute.
  if numar(vib) and vib > c["vibratii_critice"]:
    kit.memorie["vibratii_timp"] = (
      kit.memorie.get("vibratii_timp", 0) + 10
    )

    if kit.memorie["vibratii_timp"] >= c["timp_vibratii"]:
      oprire_urgenta(
        kit,
        "Vibratii excesive persistente. Rulmentul este in pericol.",
        "vibratii_critice"
      )
      return
  else:
    kit.memorie["vibratii_timp"] = 0

  # Nu clasificam datele temporar indisponibile in timpul
  # mentenantei sau actualizarii ca atac.
  if service or actualizare:
    return

  # Detectarea valorilor suspecte.
  suspect = False

  if False in (vant, turatie, vibratii, putere):
    suspect = True

  # Verificarea suprasarcinii prin contorul independent.
  putere_raportata = citeste(
    kit,
    "turbina_eoliana/putere"
  )

  if numar(putere_real) and numar(putere_raportata):
    if abs(putere_real - putere_raportata) > c["abatere_putere"]:
      suspect = True

  if suspect:
    incident(
      kit,
      "Au fost detectate diferente intre valorile raportate "
      "si senzorii independenti.",
      "date_suspecte",
      "controler_rezerva"
    )


# --------------------------------------------------
# PROTECTIA INVERTORULUI SOLAR
# --------------------------------------------------

def verifica_invertor(kit):
  c = CONFIG["invertor_solar"]

  curent = citeste(kit, "senzori/curent_baterie")
  putere = citeste(kit, "invertor_solar/putere_baterie")

  temp = citeste(kit, "senzori/sonda_baterie")
  temp_raportata = citeste(
    kit,
    "invertor_solar/temperatura_baterie"
  )

  retea = citeste(kit, "senzori/contor_retea")
  retea_raportata = citeste(
    kit,
    "invertor_solar/retea"
  )

  soc = citeste(kit, "invertor_solar/soc")

  suspect = False

  # Verificarea curentului si a puterii bateriei.
  if numar(curent) and numar(putere):
    putere_masurata = curent / 20

    if abs(putere - putere_masurata) > c["abatere_curent"]:
      suspect = True

      alarma(
        kit,
        "atac",
        "Puterea bateriei nu corespunde curentului masurat.",
        "curent_baterie"
      )
    else:
      reseteaza_alarma(kit, "curent_baterie")
  else:
    alarma(
      kit,
      "senzor_pierdut",
      "Lipsesc datele pentru verificarea bateriei.",
      "date_baterie_lipsa"
    )

  # Verificarea temperaturii bateriei.
  if numar(temp) and numar(temp_raportata):
    if abs(temp - temp_raportata) > c["abatere_temperatura"]:
      suspect = True

      alarma(
        kit,
        "atac",
        "Temperatura raportata nu corespunde sondei independente.",
        "temperatura_baterie"
      )
    else:
      reseteaza_alarma(kit, "temperatura_baterie")
  else:
    alarma(
      kit,
      "senzor_pierdut",
      "Sonda independenta a bateriei nu transmite date.",
      "sonda_baterie_lipsa"
    )

  # Verificarea schimbului de energie cu reteaua.
  if numar(retea) and numar(retea_raportata):
    if abs(retea - retea_raportata) > c["abatere_retea"]:
      suspect = True

      alarma(
        kit,
        "atac",
        "Valorile schimbului de energie cu reteaua nu corespund.",
        "retea_invertor"
      )
    else:
      reseteaza_alarma(kit, "retea_invertor")

  # Protectia termica independenta.
  if numar(temp) and temp >= c["temperatura_critica"]:
    alarma(
      kit,
      "defect",
      "Temperatura bateriei a atins limita de siguranta.",
      "temperatura_critica_invertor"
    )

    if actioneaza(kit, "deconecteaza_bateria"):
      kit.memorie["incident_activ"] = True
      kit.memorie["asteapta_om"] = True
      kit.memorie["tip_protectie"] = "baterie"

      raporteaza(
        kit,
        "Bateria a fost deconectata din cauza temperaturii ridicate. "
        "Este necesara verificarea si aprobarea operatorului."
      )
    return

  # Nivel critic al bateriei.
  if numar(soc) and soc <= c["soc_critic"]:
    suspect = True

    alarma(
      kit,
      "defect",
      "Nivelul bateriei este aproape de limita critica.",
      "soc_critic"
    )

  if suspect:
    incident(
      kit,
      "Au fost detectate valori suspecte la invertorul solar.",
      "date_suspecte_invertor",
      "controler_rezerva"
    )


# --------------------------------------------------
# CONFIRMAREA OPERATORULUI
# --------------------------------------------------

def confirmare_om(kit):
  rezultat = citeste_evenimente(kit)

  if rezultat is None:
    return False

  continut = text(rezultat)

  return (
    "confirmare_om" in continut or
    "confirmare om" in continut
  )


def verifica_revenirea(kit):
  if not kit.memorie.get("asteapta_om", False):
    return

  if not confirmare_om(kit):
    return

  # Verificarea sigurantei turbinei inainte de repornire.
  if kit.dispozitiv == "turbina_eoliana":
    temp = citeste(kit, "senzori/temp_generator")
    rpm = citeste(kit, "senzori/turometru")
    vib = citeste(kit, "senzori/vibratii")

    if not numar(temp) or not numar(rpm) or not numar(vib):
      return

    if temp >= 120 or rpm >= 85 or vib >= 6:
      return

    if kit.memorie.get("tip_protectie") == "oprire":
      if not actioneaza(kit, "elibereaza_turbina"):
        return

    elif kit.memorie.get("tip_protectie") == "rezerva":
      if not actioneaza(kit, "controler_principal"):
        return

  # Verificarea sigurantei invertorului.
  elif kit.dispozitiv == "invertor_solar":
    temp = citeste(kit, "senzori/sonda_baterie")
    soc = citeste(kit, "invertor_solar/soc")
    putere = citeste(kit, "invertor_solar/putere_baterie")

    if not numar(temp) or not numar(soc) or not numar(putere):
      return

    if temp >= 45 or soc < 3 or abs(putere) > 3.0:
      return

    if kit.memorie.get("tip_protectie") == "baterie":
      if not actioneaza(kit, "reconecteaza_bateria"):
        return

    elif kit.memorie.get("tip_protectie") in ("rezerva", "retea"):
      if not actioneaza(kit, "controler_principal"):
        return

  # Inchiderea incidentului.
  kit.memorie["incident_activ"] = False
  kit.memorie["asteapta_om"] = False
  kit.memorie["tip_protectie"] = None
  kit.memorie["raport_incident"] = False
  kit.memorie["ultima_actiune"] = None
  kit.memorie["vibratii_timp"] = 0

  kit.raporteaza(
    "[EnergyGuard] Revenirea la functionarea normala "
    "a fost aprobata de operator."
  )


# Compatibilitate cu apelurile din versiunile anterioare.
def verifica_confirmare(kit):
  verifica_revenirea(kit)


# --------------------------------------------------
# FUNCTIA PRINCIPALA
# --------------------------------------------------

def verifica(kit):
  sigur(kit, verifica_evenimente, "evenimente")

  if kit.dispozitiv == "turbina_eoliana":
    sigur(kit, verifica_turbina, "turbina")

  elif kit.dispozitiv == "invertor_solar":
    sigur(kit, verifica_invertor, "invertor")

  else:
    alarma(
      kit,
      "info",
      "Dispozitivul nu are un profil EnergyGuard configurat.",
      "dispozitiv_necunoscut"
    )

  sigur(kit, verifica_confirmare, "revenire")

  kit.noteaza(
    "EnergyGuard: verificare terminata pentru " + kit.dispozitiv
  )