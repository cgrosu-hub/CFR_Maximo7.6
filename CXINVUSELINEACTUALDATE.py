# AUTOSCRIPT: CXINVUSELINEACTUALDATE
# DESCRIPTION: Singurul loc care copiaza INVUSE.CXDATABON in INVUSELINE.ACTUALDATE.
#              LP: INVUSELINE / Save / Before Save, Add si Update.
#              Inclusiv RETURN: data bonului trece prin MBO ca finalizarea sa
#              prinda perioada financiara deschisa. Dupa commit, #1724 muta
#              prin SQL ACTUALDATE si CXDOCUMENTDATE pe COSTDATE-ul stratului.
# AUTHOR: Cristian Grosu / Irina Prodan
from psdi.mbo import MboConstants

ownerMbo = mbo.getOwner()
if ownerMbo is not None and not ownerMbo.isNull("CXDATABON"):
    bonDate = ownerMbo.getDate("CXDATABON")
    if bonDate is not None:
        mbo.setValue("ACTUALDATE", bonDate, MboConstants.NOACCESSCHECK)
