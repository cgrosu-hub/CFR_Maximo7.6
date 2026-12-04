#-------------------------------------------------------------
# AUTOSCRIPT:			CXADDTOCXFOLOSINTA
# DESCRIPTION:			Adauga linie noua in CXFOLOSINTA cu Persoana + stoc in folosinta Ob. de inventar
# AUTHOR:				Silviu Capustinschi
# Created:				27-01-2024
# LOGLEVEL:				ERROR
# UPDATE:				25.11.2026 - nu mai insera o copie; dialogul salveaza singur randul nou
# UPDATE:				02.12.2026 - (+) salveaza linia primitorului si scoate randul din dialog
#-------------------------------------------------------------

from psdi.server import MXServer
from psdi.security import UserInfo

#####################################
# Running Code
#####################################

userInfo = mbo.getUserInfo()
mxServer = MXServer.getMXServer()

if launchPoint == 'CXADDTOCXFOLOS_ACT01':
    owner = mbo.getOwner()
    cxFolosintaMboSet = mxServer.getMboSet("CXFOLOSINTA", userInfo)
    # Linia primitorului. save() o scrie si cand dialogul nu o persista.
    linieFolosintaMbo = cxFolosintaMboSet.addAtEnd()
    linieFolosintaMbo.setValue("PERSONID", mbo.getString("PERSONID"))
    linieFolosintaMbo.setValue("ROTASSETNUM", mbo.getString("ROTASSETNUM"))
    linieFolosintaMbo.setValue("ITEMNUM", mbo.getString("ITEMNUM"))
    linieFolosintaMbo.setValue("SITEID", mbo.getString("SITEID"))
    linieFolosintaMbo.setValue("ORGID", mbo.getString("ORGID"))
    linieFolosintaMbo.setValue("LOCATION", mbo.getString("LOCATION"))
    linieFolosintaMbo.setValue("COMMODITYGROUP", mbo.getString("COMMODITYGROUP"))
    linieFolosintaMbo.setValue("CXFROMDATE", mbo.getDate("CXFROMDATE"))
    linieFolosintaMbo.setValue("QUANTITY", mbo.getDouble("QUANTITY"))
    linieFolosintaMbo.setValue("UNITCOST", mbo.getDouble("UNITCOST"))
    linieFolosintaMbo.setValue("CXNRDOC", mbo.getString("CXNRDOC"))
    # Sursa este predarea, nu randul din dialog: dialogul nu se mai salveaza.
    linieFolosintaMbo.setValue("CXREFID", owner.getLong("CXFOLOSINTAID"))
    linieFolosintaMbo.setValue("CXREFMBO", "CXFOLOSINTA")
    linieFolosintaMbo.getThisMboSet().save()

    #dupa ce insereaza linia noua, actualizeaza linia din CXFOLOSINTA de pe care s-a luat obiectul de inventar
    if not mbo.isNull('ROTASSETNUM'):
        owner.setValue("CXLADATA", mbo.getDate("CXFROMDATE"))
        owner.setValue("CXREFMBOTO", "CXFOLOSINTA")
        owner.setValue("CXREFIDTO", linieFolosintaMbo.getLong("CXFOLOSINTAID"))
    else:
        origMbo = owner
        cantInFolosinta = origMbo.getDouble("QUANTITY")
        if cantInFolosinta == mbo.getDouble("QUANTITY"):
            origMbo.setValue("CXLADATA", mbo.getDate("CXFROMDATE"))
            origMbo.setValue("CXREFMBOTO", "CXFOLOSINTA")
            origMbo.setValue("CXREFIDTO", linieFolosintaMbo.getLong("CXFOLOSINTAID"))
        elif cantInFolosinta > mbo.getDouble("QUANTITY"):
            cantRamasFolosinta = cantInFolosinta - mbo.getDouble("QUANTITY")
            origMbo.setValue("CXLADATA", mbo.getDate("CXFROMDATE"))
            origMbo.setValue("QUANTITY", mbo.getDouble("QUANTITY"))
            origMbo.setValue("CXREFMBOTO", "CXFOLOSINTA")
            origMbo.setValue("CXREFIDTO", linieFolosintaMbo.getLong("CXFOLOSINTAID"))

            #adauga o linie in CXFOLOSINTA cu cantiatea ramasa in folosinta la persoana initiala
            dinFolosintaNewMbo = origMbo.getThisMboSet().addAtEnd()
            dinFolosintaNewMbo.setValue("PERSONID", origMbo.getString("PERSONID"))
            dinFolosintaNewMbo.setValue("ITEMNUM", origMbo.getString("ITEMNUM"))
            dinFolosintaNewMbo.setValue("SITEID", origMbo.getString("SITEID"))
            dinFolosintaNewMbo.setValue("ORGID", origMbo.getString("ORGID"))
            dinFolosintaNewMbo.setValue("LOCATION", origMbo.getString("LOCATION"))
            dinFolosintaNewMbo.setValue("COMMODITYGROUP", origMbo.getString("COMMODITYGROUP"))
            dinFolosintaNewMbo.setValue("CXFROMDATE", origMbo.getDate("CXLADATA"))
            dinFolosintaNewMbo.setValue("QUANTITY", cantRamasFolosinta)
            dinFolosintaNewMbo.setValue("UNITCOST", origMbo.getDouble("UNITCOST"))
            dinFolosintaNewMbo.setValue("CXREFID", origMbo.getLong("CXREFID"))
            dinFolosintaNewMbo.setValue("CXREFMBO", origMbo.getString("CXREFMBO"))
            dinFolosintaNewMbo.setValue("CXNRDOC", origMbo.getString("CXNRDOC"))

    # Dialogul ar salva si mbo, a doua linie identica.
    if mbo.toBeAdded():
        mbo.getThisMboSet().remove(mbo)

    service.closeDialog()
