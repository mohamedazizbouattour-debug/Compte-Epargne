"""Moteur du compte d'epargne, inspire du programme original.

Convention: base 360, taux annuel en %, retenue de 20 % sur les interets,
capitalisation a la fin de chaque trimestre. Les dates sont des dates-valeur.
Le calcul utilise les jours calendaires ecoules entre deux dates (debut exclu,
fin incluse); une operation a la date de cloture du trimestre intervient
apres sa capitalisation. A verifier avec l'enonce du professeur.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite


# Jours feries civils de Tunisie : dates fixes. Les fetes lunaires
# doivent etre confirmees chaque annee et saisies dans le formulaire.
FERIES_FIXES = {
    (1, 1): "Nouvel an",
    (3, 20): "Independance",
    (4, 9): "Journee des martyrs",
    (5, 1): "Fete du travail",
    (7, 25): "Fete de la Republique",
    (8, 13): "Fete de la femme",
    (10, 15): "Fete de l'evacuation",
    (12, 17): "Fete de la Revolution",
}


def lire_feries_supplementaires(texte):
    """Une date ISO par ligne, par exemple 2026-05-27 (Aid)."""
    dates = set()
    for ligne in texte.replace(',', '\n').splitlines():
        ligne = ligne.strip()
        if not ligne:
            continue
        try:
            dates.add(date.fromisoformat(ligne))
        except ValueError as exc:
            raise ValueError(f"Jour ferie invalide : {ligne}. Format AAAA-MM-JJ.") from exc
    return dates


def motif_non_ouvrable(d, feries_supplementaires=None, samedi_ferme=False):
    if d.weekday() == 6:
        return "Dimanche"
    if (d.month, d.day) in FERIES_FIXES:
        return FERIES_FIXES[(d.month, d.day)]
    if d in (feries_supplementaires or set()):
        return "Jour ferie ajoute"
    return None


def jour_ouvrable(d, feries_supplementaires=None, samedi_ferme=False):
    return motif_non_ouvrable(d, feries_supplementaires, samedi_ferme) is None


def decaler_ouvrable(d, direction, feries_supplementaires=None, samedi_ferme=False):
    """Jour ouvrable strictement suivant (+1) ou precedent (-1)."""
    if direction not in (-1, 1):
        raise ValueError("Direction incorrecte")
    for _ in range(370):
        d += timedelta(days=direction)
        if jour_ouvrable(d, feries_supplementaires, samedi_ferme):
            return d
    raise ValueError("Impossible de trouver un jour ouvrable")


def operation_date_valeur(date_operation, montant, mode_auto, feries, samedi_ferme):
    """La date saisie est la date de valeur proposee.

    Si elle est feriee ou non ouvrable, on avance jour apres jour
    jusqu'au premier jour ouvrable, pour versement ET retrait.
    """
    valeur = date_operation
    for _ in range(370):
        if jour_ouvrable(valeur, feries, samedi_ferme):
            return valeur
        valeur += timedelta(days=1)
    raise ValueError("Impossible de trouver un jour ouvrable")


@dataclass
class Ligne:
    date: str
    operation: str
    montant: float
    solde: float
    jours: int
    taux: float
    interet: float
    retenue: float = 0.0
    interet_net: float = 0.0

from datetime import datetime, timedelta

def calculer_date_valeur(date_operation, type_operation, jours_feries):
    date = datetime.strptime(date_operation, "%Y-%m-%d").date()

    if type_operation == "V":
        date += timedelta(days=7)

    elif type_operation == "R":
        date -= timedelta(days=7)

    else:
        raise ValueError("Type d'opération invalide")

    # Reporter les dimanches et les jours fériés
    while date.weekday() == 6 or date in jours_feries:
        date += timedelta(days=1)

    return date.strftime("%Y-%m-%d")
def fin_trimestre(d: date) -> date:
    mois = ((d.month - 1) // 3 + 1) * 3
    if mois == 12:
        return date(d.year, 12, 31)
    return date(d.year, mois + 1, 1) - timedelta(days=1)


def simuler(operations, taux, date_cloture=None, mode_auto=True, feries=None, samedi_ferme=False):
    """Recalcule le compte et avance toute date-valeur non ouvrable."""
    taux = float(taux)
    if not isfinite(taux) or not 0 <= taux <= 100:
        raise ValueError("Le taux doit etre compris entre 0 et 100 %.")
    if not operations:
        if date_cloture:
            raise ValueError("Ajoutez d'abord un versement.")
        return dict(lignes=[], solde=0.0, interets_bruts=0.0,
                    retenues=0.0, interets_nets=0.0, encours=0.0,
                    cloture=False, operations=0)

    feries = feries or set()
    parsed = []
    for op in operations:
        try:
            d = date.fromisoformat(op['date'])
            montant = float(op['montant'])
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ValueError("Une date ou un montant est invalide.")
        if not isfinite(montant) or montant == 0:
            raise ValueError("Chaque operation doit avoir un montant non nul et fini.")
        valeur = operation_date_valeur(d, montant, mode_auto, feries, samedi_ferme)
        parsed.append((valeur, montant, d))
    if any(a[0] > b[0] for a, b in zip(parsed, parsed[1:])):
        raise ValueError("Les dates doivent etre chronologiques.")
    if parsed[0][1] <= 0:
        raise ValueError("La premiere operation doit etre un versement.")

    cloture = date.fromisoformat(date_cloture) if date_cloture else None
    if cloture and cloture < parsed[-1][0]:
        raise ValueError("La date de cloture doit suivre la derniere operation.")

    solde = 0.0
    brut_trimestre = 0.0
    interets_bruts = retenues = interets_nets = 0.0
    lignes = []
    precedent = parsed[0][0]
    prochain_trimestre = fin_trimestre(precedent)

    def ajouter_interet(jours):
        nonlocal brut_trimestre, interets_bruts
        montant = solde * jours * taux / 36000.0
        brut_trimestre += montant
        interets_bruts += montant
        return montant

    def capitaliser(d):
        nonlocal solde, brut_trimestre, retenues, interets_nets
        retenue = brut_trimestre * 0.20
        net = brut_trimestre - retenue
        solde += net
        retenues += retenue
        interets_nets += net
        lignes.append(Ligne(d.isoformat(), 'Capitalisation', net, solde,
                            0, taux, 0.0, retenue, net))
        brut_trimestre = 0.0

    def avancer(jusqua):
        nonlocal precedent, prochain_trimestre
        while prochain_trimestre <= jusqua:
            jours = (prochain_trimestre - precedent).days
            interet = ajouter_interet(jours)
            capitaliser(prochain_trimestre)
            lignes[-1].jours = jours
            lignes[-1].interet = interet
            precedent = prochain_trimestre
            prochain_trimestre = fin_trimestre(precedent + timedelta(days=1))
        jours = (jusqua - precedent).days
        interet = ajouter_interet(jours)
        precedent = jusqua
        return jours, interet

    for index, (d, montant, date_saisie) in enumerate(parsed):
        if index == 0:
            jours, interet = 0, 0.0
        else:
            jours, interet = avancer(d)
        if montant < 0 and -montant > solde + 1e-9:
            raise ValueError(f"Solde insuffisant pour le retrait du {d.strftime('%d/%m/%Y')}.")
        if montant < 0 and solde + montant < 5 - 1e-9:
            raise ValueError("Ce retrait ferait passer le solde sous 5 DT (regle du programme original).")
        solde += montant
        ligne = Ligne(d.isoformat(), 'Versement' if montant > 0 else 'Retrait',
                      montant, solde, jours, taux, interet)
        ligne.date_operation = date_saisie.isoformat()
        lignes.append(ligne)

    encours = brut_trimestre
    if cloture:
        jours, interet = avancer(cloture)
        # Ne pas produire un double reglement de trimestre si la cloture tombe en fin de trimestre.
        if brut_trimestre:
            retenue = brut_trimestre * 0.20
            net = brut_trimestre - retenue
            retenues += retenue
            interets_nets += net
            solde += net
            brut_trimestre = 0.0
        else:
            retenue = net = 0.0
        lignes.append(Ligne(cloture.isoformat(), 'Cloture', net, solde,
                            jours, taux, interet, retenue, net))
        encours = 0.0

    return dict(lignes=[vars(x) for x in lignes], solde=solde,
                interets_bruts=interets_bruts, retenues=retenues,
                interets_nets=interets_nets, encours=encours,
                cloture=bool(cloture), operations=len(parsed))


# ==== APPLICATION WEB FLASK ====
import os
from flask import Flask, flash, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "simulation-locale-seulement")

def etat():
    operations = session.get("operations", [])
    taux = session.get("taux", 5.0)
    cloture = session.get("cloture")
    return operations, taux, cloture


def parametres_jours():
    texte = session.get("feries", "")
    return (True,
            lire_feries_supplementaires(texte),
            False, texte)

@app.route("/")
def accueil():
    operations, taux, cloture = etat()
    auto, feries, samedi_ferme, texte = parametres_jours()
    resultat = simuler(operations, taux, cloture, auto, feries, samedi_ferme)
    return render_template("index.html", resultat=resultat, taux=taux, cloture=cloture,
                           mode_auto=auto, samedi_ferme=samedi_ferme,
                           feries_texte=texte, feries_fixes=FERIES_FIXES)

@app.route("/taux", methods=["POST"])
def modifier_taux():
    try:
        operations, _, cloture = etat()
        taux = float(request.form.get("taux", "").replace(",", "."))
        auto, feries, samedi, _ = parametres_jours()
        simuler(operations, taux, cloture, auto, feries, samedi)
        session["taux"] = taux
        flash("Taux mis a jour.", "ok")
    except (ValueError, TypeError) as erreur:
        flash(str(erreur), "erreur")
    return redirect(url_for("accueil"))

@app.route("/ajouter", methods=["POST"])
def ajouter():
    operations, taux, cloture = etat()
    if cloture:
        flash("Le compte est cloture. Reinitialisez pour recommencer.", "erreur")
        return redirect(url_for("accueil"))
    try:
        montant = float(request.form.get("montant", "").replace(",", "."))
        type_operation = request.form.get("type")
        if type_operation not in ("versement", "retrait") or montant <= 0:
            raise ValueError("Choisissez versement/retrait et un montant positif.")
        if type_operation == "retrait":
            montant = -montant
        candidat = operations + [{"date": request.form["date"], "montant": montant}]
        auto, feries, samedi, _ = parametres_jours()
        simuler(candidat, taux, None, auto, feries, samedi)
        session["operations"] = candidat
        flash("Operation ajoutee.", "ok")
    except (KeyError, ValueError, OverflowError) as erreur:
        flash(str(erreur), "erreur")
    return redirect(url_for("accueil"))

@app.route("/cloturer", methods=["POST"])
def cloturer():
    operations, taux, _ = etat()
    try:
        date_fin = request.form["date_cloture"]
        auto, feries, samedi, _ = parametres_jours()
        simuler(operations, taux, date_fin, auto, feries, samedi)
        session["cloture"] = date_fin
        flash("Compte cloture et interets calcules.", "ok")
    except (KeyError, ValueError) as erreur:
        flash(str(erreur), "erreur")
    return redirect(url_for("accueil"))

@app.route("/calendrier", methods=["POST"])
def calendrier():
    operations, taux, cloture = etat()
    try:
        auto = True
        samedi = False
        texte = request.form.get("feries", "").strip()
        feries = lire_feries_supplementaires(texte)
        # Ne pas sauvegarder une convention qui rendrait le releve incoherent.
        simuler(operations, taux, cloture, auto, feries, samedi)
        session["feries"] = texte
        flash("Regles du calendrier enregistrees.", "ok")
    except (ValueError, OverflowError) as erreur:
        flash(str(erreur), "erreur")
    return redirect(url_for("accueil"))


@app.route("/recommencer", methods=["POST"])
def recommencer():
    session.clear()
    return redirect(url_for("accueil"))

if __name__ == "__main__":
    app.run(debug=True)
