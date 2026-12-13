"""Genere le schema KiCad (format KiCad 8) de la serre Nucleo-L053R8 + ESP-01.

Le brochage vient de main_code_arduino/nucleo_esp01_dht22/nucleo_esp01_dht22.ino.
Les liaisons sont faites par etiquettes de reseau (meme nom = meme fil).

Usage : python generer_schema.py   (ecrit les fichiers dans ce dossier)
"""
import json
import os
import uuid

ICI = os.path.dirname(os.path.abspath(__file__))
PROJET = 'agrismart_serre'
LIB = 'agrismart'
G = 2.54
NS = uuid.UUID('6f1c1f7e-3d1a-4b7e-9a51-5e0a7c2b9d10')


def uid(*parts):
    """UUID stable (le fichier ne change pas a chaque generation)."""
    return str(uuid.uuid5(NS, '/'.join(str(p) for p in parts)))


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def f(v):
    v = round(v, 4)
    return ('%g' % v) if v != int(v) else str(int(v))


FONT = '(effects (font (size 1.27 1.27)))'
FONT_HIDE = '(effects (font (size 1.27 1.27)) hide)'

# ---------------------------------------------------------------------------
# Symboles : boite avec broches a gauche et a droite.
# Une broche = (numero, nom). None = emplacement vide.
# ---------------------------------------------------------------------------
SYMBOLES = {
    'NUCLEO_L053R8': dict(
        ref='U', desc='Nucleo-L053R8 (connecteurs Arduino utilises)',
        gauche=[('3V3', '3V3'), ('5V', '5V'), ('GND', 'GND'), None,
                ('D2', 'D2(PA10)_RX'), ('D8', 'D8(PA9)_TX')],
        droite=[('A0', 'A0(PA0)'), ('A1', 'A1(PA1)'), ('A2', 'A2(PA4)'),
                ('A3', 'A3(PB0)'), None, ('D4', 'D4(PB5)'), ('D5', 'D5(PB4)'),
                ('D6', 'D6(PB10)'), ('D7', 'D7(PA8)'), ('D9', 'D9(PC7)'), ('D10', 'D10(PB6)')],
        demi_largeur=15.24),
    'ESP01': dict(
        ref='U', desc='Module Wi-Fi ESP-01 (ESP8266, firmware AT)',
        gauche=[('8', 'VCC'), ('4', 'CH_PD'), ('6', 'RST'), ('1', 'GND')],
        droite=[('2', 'TX'), ('7', 'RX'), ('5', 'GPIO0'), ('3', 'GPIO2')],
        demi_largeur=7.62),
    'DHT22': dict(
        ref='U', desc='Capteur temperature / humidite DHT22 (AM2302)',
        gauche=[('1', 'VCC'), ('4', 'GND')], droite=[('2', 'DATA'), ('3', 'NC')],
        demi_largeur=6.35),
    'SOL_CAPACITIF': dict(
        ref='U', desc="Capteur capacitif d'humidite du sol",
        gauche=[('1', 'VCC'), ('2', 'GND')], droite=[('3', 'AOUT')],
        demi_largeur=6.35),
    'MQ_GAZ': dict(
        ref='U', desc='Module capteur de gaz MQ-2 / MQ-135',
        gauche=[('1', 'VCC'), ('2', 'GND')], droite=[('3', 'AO'), ('4', 'DO')],
        demi_largeur=6.35),
    'HCSR04': dict(
        ref='U', desc='Capteur de distance a ultrasons HC-SR04 (niveau du reservoir)',
        gauche=[('1', 'VCC'), ('4', 'GND')], droite=[('2', 'TRIG'), ('3', 'ECHO')],
        demi_largeur=6.35),
    'RELAIS': dict(
        ref='K', desc='Module relais 5 V (entree active a l\'etat BAS)',
        gauche=[('1', 'VCC'), ('2', 'GND'), ('3', 'IN')],
        droite=[('4', 'COM'), ('5', 'NO'), ('6', 'NC')],
        demi_largeur=6.35),
    'R': dict(ref='R', desc='Resistance', gauche=[('1', '')], droite=[('2', '')],
              demi_largeur=3.81),
    'LDR': dict(ref='R', desc='Photoresistance (LDR)', gauche=[('1', '')],
                droite=[('2', '')], demi_largeur=3.81),
    'LED': dict(ref='D', desc='LED', gauche=[('1', 'A')], droite=[('2', 'K')],
                demi_largeur=3.81),
    'BUZZER': dict(ref='BZ', desc='Buzzer actif', gauche=[('1', '+')],
                   droite=[('2', '-')], demi_largeur=3.81),
    'MOTEUR': dict(ref='M', desc='Charge moteur (ventilateur / pompe)',
                   gauche=[('1', '+')], droite=[('2', '-')], demi_largeur=3.81),
    'ALIM_2P': dict(ref='J', desc='Bornier alimentation 2 points',
                    gauche=[('1', '+')], droite=[('2', '-')], demi_largeur=3.81),
}


def geometrie(nom):
    """Coordonnees (repere bibliotheque, y vers le haut) des extremites des broches."""
    s = SYMBOLES[nom]
    n = max(len(s['gauche']), len(s['droite']))
    haut = (n - 1) * G / 2
    w = s['demi_largeur']
    broches = []
    for cote, liste in (('g', s['gauche']), ('d', s['droite'])):
        for i, p in enumerate(liste):
            if p is None:
                continue
            y = haut - i * G
            x = -(w + G) if cote == 'g' else (w + G)
            broches.append(dict(num=p[0], nom=p[1], x=x, y=y, cote=cote))
    return broches, w, haut + G / 2 + 0.635


def symbole_lib(nom, prefixe):
    s = SYMBOLES[nom]
    broches, w, h = geometrie(nom)
    noms_visibles = any(b['nom'] for b in broches)
    lignes = [f'(symbol {q(prefixe + nom)}']
    if not noms_visibles:
        lignes.append('(pin_names (offset 0.254) hide)')
    else:
        lignes.append('(pin_names (offset 0.762))')
    lignes.append('(exclude_from_sim no) (in_bom yes) (on_board yes)')
    lignes.append(f'(property "Reference" {q(s["ref"])} (at 0 {f(h + 1.27)} 0) {FONT})')
    lignes.append(f'(property "Value" {q(nom)} (at 0 {f(-h - 1.27)} 0) {FONT})')
    lignes.append(f'(property "Footprint" "" (at 0 0 0) {FONT_HIDE})')
    lignes.append(f'(property "Datasheet" "" (at 0 0 0) {FONT_HIDE})')
    lignes.append(f'(property "Description" {q(s["desc"])} (at 0 0 0) {FONT_HIDE})')
    lignes.append(f'(symbol {q(nom + "_0_1")} (rectangle (start {f(-w)} {f(h)}) '
                  f'(end {f(w)} {f(-h)}) (stroke (width 0.254) (type default)) '
                  f'(fill (type background))))')
    lignes.append(f'(symbol {q(nom + "_1_1")}')
    for b in broches:
        angle = 0 if b['cote'] == 'g' else 180
        nom_b = b['nom'] if b['nom'] else '~'
        lignes.append(f'(pin passive line (at {f(b["x"])} {f(b["y"])} {angle}) (length 2.54) '
                      f'(name {q(nom_b)} {FONT}) (number {q(b["num"])} {FONT}))')
    lignes.append('))')
    return '\n'.join(lignes)


# ---------------------------------------------------------------------------
# Composants places : (ref, symbole, valeur, x, y, {numero_broche: reseau})
# Reseau None = broche non connectee (croix).
# ---------------------------------------------------------------------------
COMPOSANTS = [
    ('U1', 'NUCLEO_L053R8', 'NUCLEO-L053R8', 190.5, 139.7, {
        '3V3': '+3V3', '5V': '+5V', 'GND': 'GND',
        'D2': 'ESP_TX', 'D8': 'ESP_RX',
        'A0': 'DHT_DATA', 'A1': 'SOL_AO', 'A2': 'GAZ_ADC', 'A3': 'LUM_ADC',
        'D4': 'BUZZER', 'D5': 'LED_ALERTE', 'D6': 'CMD_VENTILO', 'D7': 'CMD_POMPE',
        'D9': 'US_TRIG', 'D10': 'US_ECHO'}),

    # Colonne de gauche : Wi-Fi, DHT22, sol, lumiere
    ('U2', 'ESP01', 'ESP-01', 63.5, 45.72, {
        '8': '+3V3', '4': '+3V3', '6': '+3V3', '1': 'GND',
        '2': 'ESP_TX', '7': 'ESP_RX', '5': None, '3': None}),
    ('U3', 'DHT22', 'DHT22', 63.5, 88.9, {
        '1': '+3V3', '4': 'GND', '2': 'DHT_DATA', '3': None}),
    ('R1', 'R', '10k', 63.5, 109.22, {'1': '+3V3', '2': 'DHT_DATA'}),
    ('U4', 'SOL_CAPACITIF', 'Sol capacitif v1.2', 63.5, 137.16, {
        '1': '+3V3', '2': 'GND', '3': 'SOL_AO'}),
    ('R2', 'LDR', 'LDR', 63.5, 165.1, {'1': '+3V3', '2': 'LUM_ADC'}),
    ('R3', 'R', '10k', 63.5, 180.34, {'1': 'LUM_ADC', '2': 'GND'}),

    # Colonne du milieu droite : gaz, buzzer, LED
    ('U5', 'MQ_GAZ', 'MQ-2 / MQ-135', 292.1, 45.72, {
        '1': '+5V', '2': 'GND', '3': 'GAZ_AO_5V', '4': None}),
    ('R4', 'R', '10k', 292.1, 68.58, {'1': 'GAZ_AO_5V', '2': 'GAZ_ADC'}),
    ('R5', 'R', '20k', 292.1, 83.82, {'1': 'GAZ_ADC', '2': 'GND'}),
    ('BZ1', 'BUZZER', 'Buzzer actif', 292.1, 111.76, {'1': 'BUZZER', '2': 'GND'}),
    ('D1', 'LED', 'LED rouge', 292.1, 134.62, {'1': 'LED_ALERTE', '2': 'LED_R'}),
    ('R6', 'R', '220', 292.1, 149.86, {'1': 'LED_R', '2': 'GND'}),
    ('U6', 'HCSR04', 'HC-SR04', 292.1, 175.26, {
        '1': '+5V', '4': 'GND', '2': 'US_TRIG', '3': 'US_ECHO'}),

    # Colonne de droite : puissance
    ('K1', 'RELAIS', 'Relais ventilateur', 368.3, 45.72, {
        '1': '+5V', '2': 'GND', '3': 'CMD_VENTILO',
        '4': 'ALIM_CHARGE+', '5': 'VENTILO+', '6': None}),
    ('M1', 'MOTEUR', 'Ventilateur', 368.3, 71.12, {'1': 'VENTILO+', '2': 'ALIM_CHARGE-'}),
    ('K2', 'RELAIS', 'Relais pompe', 368.3, 106.68, {
        '1': '+5V', '2': 'GND', '3': 'CMD_POMPE',
        '4': 'ALIM_CHARGE+', '5': 'POMPE+', '6': None}),
    ('M2', 'MOTEUR', 'Pompe a eau', 368.3, 132.08, {'1': 'POMPE+', '2': 'ALIM_CHARGE-'}),
    ('J1', 'ALIM_2P', 'Alim ventilo + pompe', 368.3, 160.02,
     {'1': 'ALIM_CHARGE+', '2': 'ALIM_CHARGE-'}),
]

NOTES = [
    (25.4, 215.9,
     "NOTES DE CABLAGE\\n"
     "- Toutes les masses (GND) sont communes : Nucleo, ESP-01, capteurs, modules relais.\\n"
     "- ESP-01 alimente en 3,3 V uniquement (jamais 5 V). CH_PD et RST relies au 3,3 V.\\n"
     "  Conseil : condensateur 100-470 uF entre 3V3 et GND pres de l'ESP-01 (pics de 300 mA).\\n"
     "- Liaison serie croisee : TX ESP-01 -> D2 (PA10, RX) ; RX ESP-01 <- D8 (PA9, TX). 115200 bauds.\\n"
     "- DHT22 : resistance de tirage 10k entre DATA et 3,3 V (souvent deja presente sur les modules 3 broches).\\n"
     "- Gaz : le module MQ est alimente en 5 V, sa sortie AO passe par le pont R4/R5 (5 V -> 3,3 V max)\\n"
     "  avant A2. Valeurs typiques : mettre celles reellement montees.\\n"
     "- Relais : modules 5 V actifs a l'etat BAS (RELAIS_ACTIF_BAS = true dans le code).\\n"
     "- ALIM_CHARGE : alimentation separee du ventilateur et de la pompe (tension selon vos moteurs).\\n"
     "- Buzzer actif sur D4 : passer par un transistor s'il consomme plus de 20 mA.\\n"
     "- HC-SR04 en 5 V : Echo directement sur D10 (PB6, entree tolerante 5 V), Trig sur D9."),
]


def main():
    racine = uid('racine')
    sortie = []
    w = sortie.append
    w('(kicad_sch (version 20231120) (generator "eeschema") (generator_version "8.0")')
    w(f'(uuid {q(racine)})')
    w('(paper "A3")')
    w('(title_block (title "AgriSmart - Serre Nucleo-L053R8 + ESP-01") (date "2026-12-08") '
      '(rev "1") (comment 1 "Brochage de main_code_arduino/nucleo_esp01_dht22") '
      '(comment 2 "Liaisons par etiquettes : meme nom = meme reseau"))')

    utilises = sorted({c[1] for c in COMPOSANTS})
    w('(lib_symbols')
    for nom in utilises:
        w(symbole_lib(nom, LIB + ':'))
    w(')')

    reseaux = {}       # reseau -> liste de "REF.broche"
    extremites = []    # points de fin de fil, pour la verification
    for ref, nom, valeur, sx, sy, liaisons in COMPOSANTS:
        broches, wd, h = geometrie(nom)
        nums = {b['num'] for b in broches}
        assert set(liaisons) == nums, (ref, set(liaisons) ^ nums)
        w(f'(symbol (lib_id {q(LIB + ":" + nom)}) (at {f(sx)} {f(sy)} 0) (unit 1)')
        w('(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (fields_autoplaced yes)')
        w(f'(uuid {q(uid("sym", ref))})')
        w(f'(property "Reference" {q(ref)} (at {f(sx)} {f(sy - h - 1.27)} 0) {FONT})')
        w(f'(property "Value" {q(valeur)} (at {f(sx)} {f(sy + h + 1.27)} 0) {FONT})')
        w(f'(property "Footprint" "" (at {f(sx)} {f(sy)} 0) {FONT_HIDE})')
        w(f'(property "Datasheet" "" (at {f(sx)} {f(sy)} 0) {FONT_HIDE})')
        w(f'(property "Description" {q(SYMBOLES[nom]["desc"])} (at {f(sx)} {f(sy)} 0) {FONT_HIDE})')
        for b in broches:
            w(f'(pin {q(b["num"])} (uuid {q(uid("pin", ref, b["num"]))}))')
        w(f'(instances (project {q(PROJET)} (path {q("/" + racine)} '
          f'(reference {q(ref)}) (unit 1))))')
        w(')')

        for b in broches:
            px, py = sx + b['x'], sy - b['y']          # repere schema : y vers le bas
            reseau = liaisons[b['num']]
            if reseau is None:
                w(f'(no_connect (at {f(px)} {f(py)}) (uuid {q(uid("nc", ref, b["num"]))}))')
                continue
            reseaux.setdefault(reseau, []).append(f'{ref}.{b["num"]}')
            dx = -G if b['cote'] == 'g' else G
            ex = px + dx
            w(f'(wire (pts (xy {f(px)} {f(py)}) (xy {f(ex)} {f(py)})) '
              f'(stroke (width 0) (type default)) (uuid {q(uid("wire", ref, b["num"]))}))')
            if b['cote'] == 'g':
                angle, just = 180, 'right bottom'
            else:
                angle, just = 0, 'left bottom'
            w(f'(label {q(reseau)} (at {f(ex)} {f(py)} {angle}) (fields_autoplaced yes) '
              f'(effects (font (size 1.27 1.27)) (justify {just})) '
              f'(uuid {q(uid("label", ref, b["num"]))}))')
            extremites.append((ref, b['num'], round(ex, 3), round(py, 3)))

    for i, (x, y, texte) in enumerate(NOTES):
        w(f'(text "{texte}" (exclude_from_sim no) (at {f(x)} {f(y)} 0) '
          f'(effects (font (size 1.524 1.524)) (justify left top)) (uuid {q(uid("note", i))}))')

    w('(sheet_instances (path "/" (page "1")))')
    w(')')
    texte = '\n'.join(sortie) + '\n'

    # --- verifications --------------------------------------------------------
    profondeur = 0
    dans_chaine = False
    echappe = False
    for c in texte:
        if dans_chaine:
            if echappe:
                echappe = False
            elif c == '\\':
                echappe = True
            elif c == '"':
                dans_chaine = False
        elif c == '"':
            dans_chaine = True
        elif c == '(':
            profondeur += 1
        elif c == ')':
            profondeur -= 1
            assert profondeur >= 0, 'parenthese fermante en trop'
    assert profondeur == 0 and not dans_chaine, 'parentheses ou guillemets desequilibres'
    pts = [(x, y) for _, _, x, y in extremites]
    assert len(pts) == len(set(pts)), 'deux etiquettes au meme endroit'
    for x, y in pts:
        assert abs(x / 1.27 - round(x / 1.27)) < 1e-6 and abs(y / 1.27 - round(y / 1.27)) < 1e-6, (x, y)
    seuls = {r: p for r, p in reseaux.items() if len(p) < 2}
    assert not seuls, f'reseaux avec une seule broche : {seuls}'

    with open(os.path.join(ICI, PROJET + '.kicad_sch'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(texte)

    lib = ['(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor") '
           '(generator_version "8.0")']
    lib += [symbole_lib(nom, '') for nom in SYMBOLES]
    lib.append(')')
    with open(os.path.join(ICI, LIB + '.kicad_sym'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lib) + '\n')

    with open(os.path.join(ICI, 'sym-lib-table'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('(sym_lib_table\n  (version 7)\n'
                 f'  (lib (name "{LIB}")(type "KiCad")(uri "${{KIPRJMOD}}/{LIB}.kicad_sym")'
                 '(options "")(descr "Symboles du projet AgriSmart"))\n)\n')

    pro = os.path.join(ICI, PROJET + '.kicad_pro')
    if not os.path.exists(pro):
        with open(pro, 'w', encoding='utf-8', newline='\n') as fh:
            json.dump({'meta': {'filename': PROJET + '.kicad_pro', 'version': 1}}, fh, indent=2)

    with open(os.path.join(ICI, 'netlist.txt'), 'w', encoding='utf-8', newline='\n') as fh:
        for r in sorted(reseaux):
            fh.write(f'{r:14} {", ".join(reseaux[r])}\n')

    print(f'OK : {len(COMPOSANTS)} composants, {len(reseaux)} reseaux')
    for r in sorted(reseaux):
        print(f'  {r:14} {", ".join(reseaux[r])}')


if __name__ == '__main__':
    main()
