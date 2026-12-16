#-----------------------------
# AUTOSCRIPT:   CXMATRECTRANS_HELP
# VERSION:      2.0
#-----------------------------
from psdi.mbo import Mbo, MboConstants
from psdi.server import MXServer
from psdi.security import UserInfo
from psdi.mbo import SqlFormat
from psdi.util import MXApplicationException
from psdi.webclient.system.session import WebClientSession
from java.io import FileOutputStream



delimitator='-'
# Define functions
def findDialogId():
	wcs = service.webclientsession()
	if wcs:
		dialogId = wcs.getCurrentPageId()
	else:
		dialogId = 'None'
	return dialogId
	
def getAppName():
	if app:
		return app
	wcs = service.webclientsession()
	if wcs:
		websessionApp = wcs.getCurrentAppId()
		if websessionApp:
			return websessionApp
	parentApp = mbo.getThisMboSet().getParentApp()
	if parentApp:
		return parentApp
	return 'None'
	
#Transfer Central Regionala 1 -> Central Regionala 2
def calculeaza_conturi(mbo, service, app, delimitator="-"):
    # 1. Preluare cont debit de bază
    contDebit = mbo.getString("GLDEBITACCT")
    contDFaraCentruCost = contDebit.split(delimitator, 2)

    # 2. Formare cont debit initial
    contDebit = (
        mbo.getString("SITEID")
        + delimitator
        + contDFaraCentruCost[1]
        + "-00000"
    )

    # 3. Inițializare contCredit cu contDebit
    contCredit = contDebit

    # 4. Procesare contCredit prin script extern
    contCredit = setFunctiuneU(contCredit, app, mbo)
    

    # 5. Adăugare sufix fix
    contCredit = contCredit + "-4511900000"

    # 6. Determinare cont stoc în funcție de CXCODCUSTODIE
    if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
        contStoc = mbo.getMboSet(
            "$CX_CONTDEBIT",
            "ACCOUNTDEFAULTS",
            "groupvalue=:cxcodcustodie and orgid=:orgid"
        ).getMbo(0)
    else:
        contStoc = mbo.getMboSet(
            "$CX_CONTDEBIT",
            "ACCOUNTDEFAULTS",
            "groupvalue=:commoditygroup and orgid=:orgid"
        ).getMbo(0)

    # 7. Ajustare contDebit folosind contStoc
    if contStoc:
        contDebit = returnDebit(contStoc.getString("CXCONTSTOC"), contDebit)
        
    else:
        service.error(
            "CXINVUSAGE",
            "CXCodTipGestiune",
            [mbo.getString("ITEMNUM")]
        )

    # 8. Returnare conturi
    return contDebit, contCredit


def setFunctiunegestiune(invuselineid, app,mbo):
    if app in ['CXSHIPREC']:
        if mbo.getString('TOSTORELOC').startswith("H"):
            #inlocuim functiunea din contul 481 cu cea de tip Central definite in domeniul CXBALANTE
            #cont481 = cont481.split(delimitator, 2)
            #determina functiunea de tip Central pe baza legaturii dintre regionala destinatie si cod functiune din domeniul CXBALANTE
            functiuneGestiune = mbo.getMboSet('$CXGestiune_location', 'LOCATIONS', "location= ( select TOSTORELOC from invuseline where invuselineid= " + str(invuselineid)+")" ).getMbo(0)
            if functiuneGestiune:
                functiune = functiuneGestiune.getString('CONTROLACC')
                functiune= "-".join(functiune.split("-", 2)[:2])+ '-00000'
            #cont = functiune[0]+'-' + functiune[1] + '-00000'
            return functiune

            
def setFunctiuneC(cont481,app,mbo):
    if app in ['CXSHIPREC','CXRECEIPTS']:
        if mbo.getString('ISSUETYPE') in ['RECEIPT','SHIPRECEIPT', 'SHIPRETURN', 'VOIDSHIPRECEIPT','VOIDRECEIPT']:
            #inlocuim functiunea din contul 481 cu cea de tip Central definite in domeniul CXBALANTE
            cont481 = cont481.split(delimitator, 2)
            #determina functiunea de tip Central pe baza legaturii dintre regionala destinatie si cod functiune din domeniul CXBALANTE
            functiuneC = mbo.getMboSet('$CXFUNCTIUNE_U', 'ALNDOMAIN', "domainid='CXBALANTE' and siteid=:siteid and orgid=:orgid").getMbo(0)
            if functiuneC:
                functiune = functiuneC.getString('VALUE')
                cont481 = cont481[0]+'-' + functiune + '-' + cont481[2]
                return cont481    
                
def setFunctiuneU(cont451,app,mbo):
    if app in ['CXSHIPREC','CXRECEIPTS']:
        if mbo.getString('ISSUETYPE') in ['SHIPRECEIPT', 'SHIPRETURN', 'VOIDSHIPRECEIPT','RECEIPT','VOIDRECEIPT']:
            #inlocuim functiunea din contul 451 cu cea de tip U asociata in domeniul CXDECONTREG
            cont451 = cont451.split(delimitator, 2)
            #determina functiunea de tip 'U' pe baza regionalei sursa - comparam ultimele 2 caractere din cod regionala si cod functiune 
            #din domeniul CXDECONTREG
            codSursa = mbo.getString('FROMSITEID')[-2:]
            functiuneU = mbo.getMboSet('$CXFUNCTIUNE_U', 'ALNDOMAIN', "domainid='CXDECONTREG' and siteid=:siteid and orgid=:orgid and RIGHT(value,2)='"+codSursa+"'").getMbo(0)
            if functiuneU:
                functiune = functiuneU.getString('VALUE')
                #service.log_info('*** Functiune: '+str(functiune))
                cont451 = cont451[0]+'-' + functiune + '-' + cont451[2]
                return cont451
            else:
                #service.log_info("XXXXXXXXXXXXXXXXXXXXXXXXXX")
                codSursaTO = mbo.getString('SITEID')[-2:]
                functiuneU = mbo.getMboSet('$CXFUNCTIUNE_U', 'ALNDOMAIN', "domainid='CXDECONTREG' and siteid=:siteid and orgid=:orgid and RIGHT(value,2)='"+codSursaTO+"'").getMbo(0)
                if functiuneU:
                    functiune = functiuneU.getString('VALUE')
                    #service.log_info('*** Functiune: '+str(functiune))
                    cont451 = cont451[0]+'-' + functiune + '-' + cont451[2]
                    return cont451
                
def setFunctiuneUAchizCentral(cont451,app,mbo):
    if app =='CXRECEIPTS':
        if mbo.getString('ISSUETYPE') in ['RECEIPT','VOIDRECEIPT']:
            #inlocuim functiunea din contul 451 cu cea de tip U asociata in domeniul CXDECONTREG
            cont451 = cont451.split(delimitator, 2)
            #determina functiunea de tip 'U' pe baza regionalei sursa care in acest caz este regionala C00 - comparam ultimele 2 caractere din cod regionala si cod functiune 
            #din domeniul CXDECONTREG
            #codSursa = '00'
            functiuneU = mbo.getMboSet('$CXFUNCTIUNE_U', 'ALNDOMAIN', "domainid='CXDECONTREG' and siteid=:siteid and orgid=:orgid and RIGHT(value,2)='00'").getMbo(0)
            if functiuneU:
                functiune = functiuneU.getString('VALUE')
                #service.log_info('*** Functiune: '+str(functiune))
                cont451 = cont451[0]+'-' + functiune + '-' + cont451[2]
                return cont451

def custodieterti_83XX_8xxTEMP(contDebitComplet):
    #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contDebitComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    return contDebitComplet
    
def returnDebit(contDeTransformat,contDebitComplet):
    contTransformat = contDeTransformat.split(delimitator, 3) 
    contDebitComplet = contDebitComplet + '-' + contTransformat[3]
    return contDebitComplet
    
def returnCredit(contDeTransformatC,contCreditComplet):    
    contTransformatC = contDeTransformatC.split(delimitator, 3) 
    contCreditComplet = contCreditComplet + '-' + contTransformatC[3]
    return contCreditComplet
    
def setDebitCreditAccountRec(contD, contC,app,mbo):
    if app in ['CXRECEIPTS','CXINVUSAGE2','CXSHIPREC']:
	    if mbo.getString('ISSUETYPE') in ['RECEIPT','SHIPRECEIPT','RETURN','VOIDRECEIPT','TRANSFER', 'SHIPRETURN', 'VOIDSHIPRECEIPT']:
	        mbo.setValue('GLDEBITACCT', contD+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
            # activitate pui 27000 si centru profit 8000
	        mbo.setValue('GLCREDITACCT', contC+'-27000-0000-8000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    
def setDebitCreditAccount(contD, contC,app,mbo):
    if app in ['CXRECEIPTS','CXINVUSAGE2','CXSHIPREC']:
	    if mbo.getString('ISSUETYPE') in ['RECEIPT','SHIPRECEIPT','RETURN','VOIDRECEIPT','TRANSFER', 'SHIPRETURN', 'VOIDSHIPRECEIPT']:
	        mbo.setValue('GLDEBITACCT', contD+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
	        mbo.setValue('GLCREDITACCT', contC+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
	        
def verif_gestiune_magazie(magazieSursa,magazieDestinatie,contCreditComplet,mbo):
    if magazieSursa == 1 :
        if magazieDestinatie != 1:
            #receptia in gestiunea destinatie se va face pe cod tip gestiune din nomenclator articole daca acesta exista
            codTipGestiune = mbo.getMboSet('$CX_ITEM', 'ITEM', "itemnum = :itemnum and itemsetid=:itemsetid").getMbo(0)
            contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            if codTipGestiune:
                if not codTipGestiune.isNull('COMMODITYGROUP') and codTipGestiune.getString('COMMODITYGROUP') != mbo.getString('COMMODITYGROUP'):
                    codTipGestiuneNomenclator = codTipGestiune.getString('COMMODITYGROUP')
                    contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue='"+codTipGestiuneNomenclator+"' and orgid=:orgid").getMbo(0)                                    
                                                                    
            if contDebitContabil:
                contDebitComplet = returnDebit(contDebitContabil.getString('CXCONTSTOC'),contDebitComplet)
                #service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet]) 
        else:
            if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
                    
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
            else:
                    
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    
             
            #receptia in gestiunea destinatie se va face pe cod tip gestiune din inventarul gestiunii destinatie daca acesta exista
            #articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:tostoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
            #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            #if articolInventar:
                #if not articolInventar.isNull('CXCODTIPGESTIUNE') and articolInventar.getString('CXCODTIPGESTIUNE') != mbo.getString('COMMODITYGROUP'):
                    #codTipGestiuneInventar = articolInventar.getString('CXCODTIPGESTIUNE')
                    #service.log_info('*Sunt aici***' + str(codTipGestiuneInventar))
                    #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue='"+codTipGestiuneInventar+"' and orgid=:orgid").getMbo(0)
                            
            if contDebitContabil:
                contDebitComplet = returnDebit(contDebitContabil.getString('CXCONTSTOC'),contDebitComplet)
                #service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
    else:
        if magazieDestinatie == 1:
            
            if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
                    
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
            else:
                    
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    
             
            #receptia in gestiunea destinatie se va face pe cod tip gestiune din inventarul gestiunii destinatie daca acesta exista
            #articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:tostoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
            #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            #if articolInventar:
                #if not articolInventar.isNull('CXCODTIPGESTIUNE') and articolInventar.getString('CXCODTIPGESTIUNE') != mbo.getString('COMMODITYGROUP'):
                    #codTipGestiuneInventar = articolInventar.getString('CXCODTIPGESTIUNE')
                    #service.log_info('*Sunt aici***' + str(codTipGestiuneInventar))
                    #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue='"+codTipGestiuneInventar+"' and orgid=:orgid").getMbo(0)
            if contDebitContabil:
                contDebitComplet = returnDebit(contDebitContabil.getString('CXCONTSTOC'),contDebitComplet)
                #service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet]) 
        else:
            contDebitComplet = mbo.getString('GLDEBITACCT')
            #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            #receptia in gestiunea destinatie se va face pe cod tip gestiune din inventarul gestiunii destinatie daca acesta exista
            if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
                
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
            else:
                
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)

            
            #articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:tostoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
            #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            #if articolInventar:
                #if not articolInventar.isNull('CXCODTIPGESTIUNE') and articolInventar.getString('CXCODTIPGESTIUNE') != mbo.getString('COMMODITYGROUP'):
                    #codTipGestiuneInventar = articolInventar.getString('CXCODTIPGESTIUNE')
                    #service.log_info('*Sunt aici***' + str(codTipGestiuneInventar))
                    #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue='"+codTipGestiuneInventar+"' and orgid=:orgid").getMbo(0)
                                
            if contDebitContabil:
                contDeTransformat = contDebitContabil.getString('CXCONTSTOC')
                contTransformat = contDeTransformat.split(delimitator, 3) 
                contDebitComplet = contDebitComplet + '-' + contTransformat[3]
                
                #contDebitComplet =returnDebit(contDebitContabil.getString("CXCONTSTOC"),contDebitComplet)
                #service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
    return contDebitComplet
    
def Actualizeaza_contul_debit_pt_nota_creata_latransfer_inRegionalaDestinatie(magazieDestinatie,cxcontstoc,mbo):
    if magazieDestinatie == 1:
        #receptia in gestiunea destinatie se va face pe cod tip gestiune din inventarul gestiunii destinatie daca acesta exista
        
            if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
                    
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
            else:
                    
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    
                
        
        #articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:tostoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
        #if articolInventar:
            #if not articolInventar.isNull('CXCODTIPGESTIUNE') and articolInventar.getString('CXCODTIPGESTIUNE') != mbo.getString('COMMODITYGROUP'):
                #codTipGestiuneInventar = articolInventar.getString('CXCODTIPGESTIUNE')
                #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue='"+codTipGestiuneInventar+"' and orgid=:orgid").getMbo(0)
                #if contDebitContabil:
                    #contDeTransformat = contDebitContabil.getString('CXCONTSTOC')
                    #contTransformat = contDeTransformat.split(delimitator, 3) 
                    #contDebitComplet = contDebitComplet+'-'+ contTransformat[3]
                #else:
                    #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
                    #if contDebitContabil:
                        #contDebitComplet = returnDebit(cxcontstoc,contDebitComplet)
            #else:
                #receptia in gestiunea destinatie se va face pe codul tip gestiune de pe tranzactie 
                #contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            if contDebitContabil:
                contDebitComplet = returnDebit(cxcontstoc,contDebitComplet)
                    #contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet]) 
        #else:
            #receptia in gestiunea destinatie se va face pe codul tip gestiune de pe tranzactie 
            contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            #if contDebitContabil:
                #contDebitComplet = returnDebit(cxcontstoc,contDebitComplet)
                #contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet]) 
    else:
        #receptia in gestiunea destinatie se va face pe cod tip gestiune din nomenclator articole daca acesta exista
        codTipGestiune = mbo.getMboSet('$CX_ITEM', 'ITEM', "itemnum = :itemnum and itemsetid=:itemsetid").getMbo(0)
        if codTipGestiune:
            if not codTipGestiune.isNull('COMMODITYGROUP') and codTipGestiune.getString('COMMODITYGROUP') != mbo.getString('COMMODITYGROUP'):
                codTipGestiuneNomenclator = codTipGestiune.getString('COMMODITYGROUP')
                contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue='"+codTipGestiuneNomenclator+"' and orgid=:orgid").getMbo(0)
                if contDebitContabil:
                    contDeTransformat = contDebitContabil.getString('CXCONTSTOC')
                    contTransformat = contDeTransformat.split(delimitator, 3) 
                    contDebitComplet = contDebitComplet+delimitator+contTransformat[3]
                else:
                    #receptia in gestiunea destinatie se va face pe codul tip gestiune de pe tranzactie 
                    contDebitContabil = mbo.getMboSet('$CX_CONTCREDIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
                    if contDebitContabil:
                        contDeTransformat = contDebitContabil.getString('CXCONTSTOC')
                        contTransformat = contDeTransformat.split(delimitator, 3) 
                        contDebitComplet = contDebitComplet+delimitator+contTransformat[3]
            else:
                #receptia in gestiunea destinatie se va face pe codul tip gestiune de pe tranzactie 
                contDebitContabil = mbo.getMboSet('$CX_CONTCREDIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
                if contDebitContabil:
                    contDeTransformat = contDebitContabil.getString('CXCONTSTOC')
                    contTransformat = contDeTransformat.split(delimitator, 3) 
                    contDebitComplet = contDebitComplet+delimitator+contTransformat[3]
                    #mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
                    
def check_codsecundar_Destinatie(mbo,location):
            #receptia in gestiunea destinatie se va face pe cod tip gestiune din nomenclator articole daca acesta exista
            inventar = mbo.getMboSet('$CX_INVENTORY', 'INVENTORY', "itemnum = :itemnum and location="+location+" and siteid=:siteid").getMbo(0)
            if inventar:
                codsecundar = inventar.getString('CXCODTIPGESTIUNE')
            else:
                codsecundar = None
            return codsecundar
            
def setFunctiuneGestiune(invuselineid, app, mbo):
    contDebit = setFunctiunegestiune(invuselineid, app, mbo)
    contCredit = contDebit + "-4810900000"

    # choose correct ACCOUNTDEFAULTS row
    if mbo.getString("CXCODCUSTODIE"):
        contStoc = mbo.getMboSet(
            '$CX_CONTDEBIT', 'ACCOUNTDEFAULTS',
            "groupvalue=:cxcodcustodie and orgid=:orgid"
        ).getMbo(0)
    else:
        contStoc = mbo.getMboSet(
            '$CX_CONTDEBIT', 'ACCOUNTDEFAULTS',
            "groupvalue=:commoditygroup and orgid=:orgid"
        ).getMbo(0)

    if contStoc:
        contDebit =returnDebit(contStoc.getString('CXCONTSTOC'), contDebit)
        
    else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])

    return contDebit+"+"+contCredit
    
def set3XXXXGest_45119Decontari(invuselineid,app, mbo):
    contDebit = setFunctiunegestiune(invuselineid, app, mbo)
    #contDebit = setFunctiunegestiune(invuselineid, app, mbo)
    contCredit = contDebit 
    contCredit=setFunctiuneU(contCredit,app,mbo)
    contCredit= contCredit + "-4511900000"
    
    if mbo.getString("CXCODCUSTODIE"):
        contStoc = mbo.getMboSet(
            '$CX_CONTDEBIT', 'ACCOUNTDEFAULTS',
            "groupvalue=:cxcodcustodie and orgid=:orgid"
        ).getMbo(0)
    else:
        contStoc = mbo.getMboSet(
            '$CX_CONTDEBIT', 'ACCOUNTDEFAULTS',
            "groupvalue=:commoditygroup and orgid=:orgid"
        ).getMbo(0)

    if contStoc:
        contDebit =returnDebit(contStoc.getString('CXCONTSTOC'), contDebit)
        
    else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
    return contDebit+"+"+contCredit
    
def set3XXXXGest_48109Gest(invuselineid,app, mbo):
    contDebit = setFunctiunegestiune(invuselineid, app, mbo)
    #contDebit = setFunctiunegestiune(invuselineid, app, mbo)
    contCredit = contDebit 
    #contCredit=setFunctiuneU(contCredit,app,mbo)
    contCredit= contCredit + "-4810900000"
    
    if mbo.getString("CXCODCUSTODIE"):
        contStoc = mbo.getMboSet(
            '$CX_CONTDEBIT', 'ACCOUNTDEFAULTS',
            "groupvalue=:cxcodcustodie and orgid=:orgid"
        ).getMbo(0)
    else:
        contStoc = mbo.getMboSet(
            '$CX_CONTDEBIT', 'ACCOUNTDEFAULTS',
            "groupvalue=:commoditygroup and orgid=:orgid"
        ).getMbo(0)

    if contStoc:
        contDebit =returnDebit(contStoc.getString('CXCONTSTOC'), contDebit)
        
    else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
    return contDebit+"+"+contCredit