# AUTOSCRIPT: CXINVUSELINEACTUALDATE
# DESCRIPTION: Copy Bon CFR date to INVUSELINE.ACTUALDATE before save.
# AUTHOR: Cristian Grosu / Irina Prodan
from psdi.mbo import MboConstants

ownerMbo = mbo.getOwner()
if ownerMbo is not None and not ownerMbo.isNull("CXDATABON"):
    bonDate = ownerMbo.getDate("CXDATABON")
    if bonDate is not None:
        mbo.setValue("ACTUALDATE", bonDate, MboConstants.NOACCESSCHECK)
