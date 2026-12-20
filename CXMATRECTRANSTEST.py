#-----------------------------
# AUTOSCRIPT:   CXMATRECTRANSTEST, RECEPTIE FURNIZORI
# VERSION:      3.0
# UPDATE 18.09.2026 - Ticket #1623
# Adaugata tratarea transferurilor de cazarmament LABOR -> LABOR (COMMODITYGROUP 31):copiaza nota contabila suplimentara din INVUSELINE (CXDEBITOBINV/CXCREDITOBINV)in MATRECTRANS (CXDEBITEXTRA/CXCREDITEXTRA), pastrand logica existenta pentru CXISSUEFROM.
# Ticket #1623 row 5: SHIPRECEIPT source lookup uses FROMSITEID; TRANSFER keeps SITEID.SHIPRECEIPT LABOR->LABOR cod 31 uses destination 8035=8XXTEMP.
# #1606: la receptie, nota primitorului 8035=8XXTEMP se pune pe TRANSFER-ul care intra in LABOR, nu pe SHIPRECEIPT catre holding.
# #1606: aceeasi regionala, SHIPRECEIPT LABOR->LABOR, alta balanta: creditul 48109/45119 devine 8XXTEMP. Debitul ramane.
# Folosinta LABOR->LABOR: inchide randul de pe locatia sursa a bonului, inclusiv cand receptia trece prin holding.
from psdi.mbo import Mbo, MboConstants
from psdi.server import MXServer
from psdi.security import UserInfo
from psdi.mbo import SqlFormat
from psdi.util import MXApplicationException
from psdi.webclient.system.session import WebClientSession
from java.io import FileOutputStream
service.log_info('*** Starting Script CXMATRECTRANSTEST ***')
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
# Ticket #1751 - etapa 1: control pe tranzactia noua, inainte de salvare.
# Domeniu: TRANSFER din LABOR in LABOR, in acelasi site, cu activ rotativ.
# Nu rezolva atomicitatea salvarilor separate din ramura After Save.
def validateTransferPerson1751(transaction):
 if not transaction.toBeAdded():
  return
 if transaction.getString('ISSUETYPE') != 'TRANSFER':
  return
 if transaction.isNull('INVUSELINEID') or transaction.isNull('ROTASSETNUM'):
  return
 if transaction.getString('SITEID') != transaction.getString('FROMSITEID'):
  return
 sourceSet1751 = transaction.getMboSet(
  '$CX1751MRSOURCE', 'LOCATIONS',
  'location = :fromstoreloc and siteid = :fromsiteid and orgid = :orgid'
 )
 sourceSet1751.reset()
 source1751 = sourceSet1751.getMbo(0)
 if source1751 is None or source1751.getString('TYPE') != 'LABOR':
  return
 destinationSet1751 = transaction.getMboSet(
  '$CX1751MRDEST', 'LOCATIONS',
  'location = :tostoreloc and siteid = :siteid and orgid = :orgid'
 )
 destinationSet1751.reset()
 destination1751 = destinationSet1751.getMbo(0)
 if destination1751 is None or destination1751.getString('TYPE') != 'LABOR':
  return
 if transaction.isNull('CXISSUEFROM'):
  service.error('CXINVUSAGE', 'CXRotAssetPerson')
 sourceUseSet1751 = transaction.getMboSet(
  '$CX1751MRSOURCEUSE', 'CXFOLOSINTA',
  'itemnum = :itemnum and rotassetnum = :rotassetnum'
  ' and personid = :cxissuefrom and location = :fromstoreloc'
  ' and siteid = :fromsiteid and orgid = :orgid'
  ' and cxladata is null and quantity > 0'
 )
 sourceUseSet1751.reset()
 if sourceUseSet1751.getMbo(0) is None:
  service.error('CXINVUSAGE', 'CXRotAssetPerson')
# Ticket #1606 - prefix din CONTROLACC: organizatie, functiune, centru de cost 00000.
def prefixLabor1606(control, sep='-'):
 if not control:
  return ''
 parts = control.split(sep)
 if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
  return ''
 return parts[0].strip() + sep + parts[1].strip() + sep + '00000'
def contPrimitor1606(prefix, cont):
 return prefix + '-' + cont + '-00000-0000-0000-0000-000000'
def eNotaPrimitor1606(issuetype, usetype, toMbo, siteMbo, tipSursa, tipDest, rotativ, balSursa, balDest, toLinie, toSite, siteLinie, commodity, tostoreloc):
 if issuetype != 'TRANSFER' or usetype != 'TRANSFER':
  return False
 if tipSursa != 'LABOR' or tipDest != 'LABOR':
  return False
 if not rotativ:
  return False
 if not balSursa or not balDest or balSursa == balDest:
  return False
 if tostoreloc and 'CASARE' in tostoreloc:
  return False
 if commodity == '31':
  return False
 if not siteLinie or not toSite or siteLinie == toSite:
  return False
 if toMbo != toLinie or siteMbo != toSite:
  return False
 return True
def eFolosintaHolding1606(issuetype, usetype, toMbo, siteMbo, fromMbo, fromSiteMbo, tipSursa, tipDest, fromLinie, siteLinie, toLinie, toSite):
 if issuetype not in ('TRANSFER', 'SHIPRECEIPT') or usetype != 'TRANSFER':
  return False
 if tipSursa != 'LABOR' or tipDest != 'LABOR':
  return False
 if toMbo != toLinie or siteMbo != toSite:
  return False
 if fromMbo == fromLinie and fromSiteMbo == siteLinie:
  return False
 return True
def aplicaNotaPrimitor1606(transaction):
 if transaction.isNull('INVUSELINEID') or transaction.getString('ISSUETYPE') != 'TRANSFER':
  return False
 linie = transaction.getMboSet('$CX1606LINIE', 'INVUSELINE', 'invuselineid=:invuselineid').getMbo(0)
 if linie is None:
  return False
 rotativ = (not transaction.isNull('ROTASSETNUM') and transaction.getString('ROTASSETNUM').strip() != '') or (not linie.isNull('ROTASSETNUM') and linie.getString('ROTASSETNUM').strip() != '')
 if not rotativ:
  item = transaction.getMboSet('$CX1606ITEM', 'ITEM', 'itemnum=:itemnum').getMbo(0)
  rotativ = item is not None and item.getBoolean('ROTATING')
 sursa = transaction.getMboSet('$CX1606SURSA', 'LOCATIONS', "location='"+linie.getString('FROMSTORELOC')+"' and siteid='"+linie.getString('SITEID')+"' and orgid=:orgid").getMbo(0)
 dest = transaction.getMboSet('$CX1606DEST', 'LOCATIONS', "location='"+linie.getString('TOSTORELOC')+"' and siteid='"+linie.getString('TOSITEID')+"' and orgid=:orgid").getMbo(0)
 if sursa is None or dest is None:
  return False
 if not eNotaPrimitor1606(transaction.getString('ISSUETYPE'), linie.getString('USETYPE'), transaction.getString('TOSTORELOC'), transaction.getString('SITEID'), sursa.getString('TYPE'), dest.getString('TYPE'), rotativ, sursa.getString('CXBALGESTIUNE'), dest.getString('CXBALGESTIUNE'), linie.getString('TOSTORELOC'), linie.getString('TOSITEID'), linie.getString('SITEID'), linie.getString('COMMODITYGROUP'), linie.getString('TOSTORELOC')):
  return False
 prefix = prefixLabor1606(dest.getString('CONTROLACC'), delimitator)
 if not prefix:
  return False
 transaction.setValue('GLDEBITACCT', contPrimitor1606(prefix, '8035000000'), transaction.NOACCESSCHECK | transaction.NOVALIDATION)
 transaction.setValue('GLCREDITACCT', contPrimitor1606(prefix, '8XXTEMP000'), transaction.NOACCESSCHECK | transaction.NOVALIDATION)
 if transaction.isNull('CXISSUEFROM') and not linie.isNull('CXISSUEFROM'):
  transaction.setValue('CXISSUEFROM', linie.getString('CXISSUEFROM'), transaction.NOACCESSCHECK | transaction.NOVALIDATION)
 service.log_info('*** #1606 nota primitor ' + transaction.getString('FROMSTORELOC') + ' -> ' + transaction.getString('TOSTORELOC') + ' ' + transaction.getString('GLDEBITACCT'))
 return True
def creditReceptie1606(credit, sep='-'):
 if not credit:
  return credit
 parts = credit.split(sep)
 if len(parts) < 4 or parts[3] not in ('4810900000', '4511900000'):
  return credit
 parts[3] = '8XXTEMP000'
 return sep.join(parts)
def eCreditReceptie1606(issuetype, usetype, toMbo, siteMbo, tipSursa, tipDest, rotativ, balSursa, balDest, toLinie, toSite, siteLinie, commodity, tostoreloc):
 if issuetype != 'SHIPRECEIPT' or usetype != 'TRANSFER':
  return False
 if tipSursa != 'LABOR' or tipDest != 'LABOR':
  return False
 if not rotativ:
  return False
 if not balSursa or not balDest or balSursa == balDest:
  return False
 if tostoreloc and 'CASARE' in tostoreloc:
  return False
 if commodity == '31':
  return False
 if not siteLinie or siteLinie != toSite:
  return False
 if toMbo != toLinie or siteMbo != toSite:
  return False
 return True
def aplicaCreditReceptie1606(transaction):
 if transaction.getString('ISSUETYPE') != 'SHIPRECEIPT' or transaction.isNull('INVUSELINEID'):
  return False
 if transaction.getString('SITEID') != transaction.getString('FROMSITEID'):
  return False
 linie = transaction.getMboSet('$CX1606RECLINIE', 'INVUSELINE', 'invuselineid=:invuselineid').getMbo(0)
 if linie is None:
  return False
 rotativ = (not transaction.isNull('ROTASSETNUM') and transaction.getString('ROTASSETNUM').strip() != '') or (not linie.isNull('ROTASSETNUM') and linie.getString('ROTASSETNUM').strip() != '')
 if not rotativ:
  item = transaction.getMboSet('$CX1606RECITEM', 'ITEM', 'itemnum=:itemnum').getMbo(0)
  rotativ = item is not None and item.getBoolean('ROTATING')
 sursa = transaction.getMboSet('$CX1606RECSURSA', 'LOCATIONS', "location='"+transaction.getString('FROMSTORELOC')+"' and siteid='"+transaction.getString('FROMSITEID')+"' and orgid=:orgid").getMbo(0)
 dest = transaction.getMboSet('$CX1606RECDEST', 'LOCATIONS', "location='"+transaction.getString('TOSTORELOC')+"' and siteid='"+transaction.getString('SITEID')+"' and orgid=:orgid").getMbo(0)
 if sursa is None or dest is None:
  return False
 if not eCreditReceptie1606(transaction.getString('ISSUETYPE'), linie.getString('USETYPE'), transaction.getString('TOSTORELOC'), transaction.getString('SITEID'), sursa.getString('TYPE'), dest.getString('TYPE'), rotativ, sursa.getString('CXBALGESTIUNE'), dest.getString('CXBALGESTIUNE'), linie.getString('TOSTORELOC'), linie.getString('TOSITEID'), linie.getString('SITEID'), linie.getString('COMMODITYGROUP'), linie.getString('TOSTORELOC')):
  return False
 vechi = transaction.getString('GLCREDITACCT')
 nou = creditReceptie1606(vechi, delimitator)
 if nou == vechi:
  return False
 transaction.setValue('GLCREDITACCT', nou, transaction.NOACCESSCHECK | transaction.NOVALIDATION)
 service.log_info('*** #1606 credit receptie ' + vechi + ' -> ' + nou)
 return True
# Running Code
dialogId = findDialogId()
app = getAppName().upper()
userInfo = mbo.getUserInfo()
currentDate = MXServer.getMXServer().getDate()
mxServer = MXServer.getMXServer()
delimitator = '-'
service.log_info('CXMATRECTRANSTEST script is running from launch point - ' + str(launchPoint) + ' on app - ' + app + ' with dialog - ' + str(dialogId))
if launchPoint == 'CXITEMNUMRUNACTION':
 polinecodsecundar= mbo.getMboSet('$CXPolineCodSecundar', 'POLINE', "ponum=:ponum and polinenum=:polinenum").getMbo(0)
 if polinecodsecundar:
  if not polinecodsecundar.isNull('CXCODCUSTODIE'):
   mbo.setValue('CXCODCUSTODIE', polinecodsecundar.getString('CXCODCUSTODIE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 if not mbo.isNull('INVUSELINEID'):
  inventorycodsecundar= mbo.getMboSet('$CXPolineCodSecundar', 'INVENTORY', "itemnum=:itemnum and location=:tostoreloc").getMbo(0)
  if inventorycodsecundar:
   if not inventorycodsecundar.isNull('CXCODCUSTODIE'):
    mbo.setValue('CXCODCUSTODIE', inventorycodsecundar.getString('CXCODTIPGESTIUNE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
if launchPoint == 'CXRECEPTIE':
 ##############    Set Actual Date to DocumentDate in case of cancel
 if (mbo.getString('ISSUETYPE') in ['SHIPCANCEL']):
  invUseRow = mbo.getMboSet('$CX_INVUSE', 'INVUSE', "invuseid=:invuseid").getMbo(0)
  #actualizeaza Actualdate de pe liniile bonului cu data introdusa de utilizator pentru bonul de consum
  dataBon = invUseRow.getDate('CXDATABON')
  mbo.setValue('ACTUALDATE', dataBon, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
  # 834# inverseaza conturile salvate in MATRECTRANS pe linia cu ISSUETYPE SHIPCANCEL. Implicit Maximo inverseaza Debit cu Credit la anulare transfer
  contDebitComplet = mbo.getString('GLDEBITACCT')
  contCreditComplet = mbo.getString('GLCREDITACCT')
  mbo.setValue('GLDEBITACCT', contCreditComplet, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
  mbo.setValue('GLCREDITACCT', contDebitComplet, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 if (mbo.getString('ISSUETYPE') in ['VOIDRECEIPT','RETURN','RECEIPT']) or (mbo.getString('ISSUETYPE') == 'TRANSFER' and not mbo.isNull('PONUM')):
  service.log_info("Receptie furnizori XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX")
  if mbo.getString('ISSUETYPE')=='RECEIPT' and  app == 'CXRECEIPTS':
   toGestiune = mbo.getMboSet('$CX_toLoc', 'LOCATIONS', "location = :tostoreloc and (CXGESTIUNEMARFURI=1 or CXCUSTODIETERTI=1 or CXCUSTODIELASATATERTI=1 or CXCUSTODIE=1 or CXGESTIUNEFINITE=1)").getMbo(0)
   if toGestiune:
    val = mbo.getString('CXCODCUSTODIE')
    if not val or val.strip() == "":
     errorgroup = "CXCODSECUNDAR"
     errorkey = "CXNUEXISTA"
  #Verifica daca intrarea se face pe o gestiune de custodie de la terti sau la terti. Daca da, aplica reguli specifice
  GestDestinatieMbo = mbo.getMboSet('$CX_GESTIUNE', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
  if GestDestinatieMbo:
   poline = mbo.getMboSet('POLINE').getMbo(0)
   if poline:
    GestDestinatieMbo = poline.getMboSet('CXSTOREROOM').getMbo(0)
   if GestDestinatieMbo.getBoolean('CXCUSTODIE') == 0 and GestDestinatieMbo.getBoolean('CXPIESERECUPERATE') == 0 and GestDestinatieMbo.getBoolean('CXDESEUPERICULOS') == 0 and GestDestinatieMbo.getBoolean('CXDESEURI') == 0 and GestDestinatieMbo.getBoolean('CXGESTIUNEFINITE') == 0 and GestDestinatieMbo.getBoolean('CXGESTIUNEMARFURI') == 0 and  GestDestinatieMbo.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA')== 0 and  GestDestinatieMbo.getBoolean('CXCUSTODIELASATATERTI')==0 and  GestDestinatieMbo.getBoolean('CXCUSTODIETERTI')==0:
    if mbo.getBoolean('CXCENTRALIZAT') == 1:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
     contDebit2 = contCredit2 = contCreditComplet = contDebitComplet
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contDebitContabil:
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
     contCreditComplet = contCreditComplet + '-4810900000'
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
     contDebit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit2,app,mbo]) +'-4810900000-00000-0000-0000-0000-000000'
     mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     contCredit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneUAchizCentral",[contCredit2,app,mbo])+ '-4511900000-00000-0000-0000-0000-000000'
     mbo.setValue('CXCREDITEXTRA', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    else:
     poline = mbo.getMboSet('POLINE').getMbo(0)
     if poline:
      storeloc = poline.getMboSet('CXSTOREROOM').getMbo(0)
      if storeloc:
       poLineMbo = mbo.getMboSet('$CX_CONTINVENTAR', 'POLINE', "ponum=:ponum and polinenum=:polinenum and orgid=:orgid and siteid=:siteid").getMbo(0)
       contDebitComplet = poline.getString('GLDEBITACCT')
       gestDestPoL = poline.getString('STORELOC')
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[contDebitComplet])
     contCreditComplet = contDebitComplet
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contDebitContabil:
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
      if mbo.getInt("CXMARFASOSITA")==1:
       contCreditComplet = contCreditComplet + '-408TEMP000'
      else:
       contCreditComplet = contCreditComplet + '-3510100000'
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
   elif GestDestinatieMbo.getBoolean('CXCUSTODIE') == 1:
    contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
    contCreditComplet = contDebitComplet
    contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
    if contDebitContabil:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
     contCreditComplet = service.invokeScript("CXMATRECTRANS_HELP","returnCredit",[contDebitContabil.getString('GLDEFAULT'),contCreditComplet])
    service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
   elif GestDestinatieMbo.getBoolean('CXPIESERECUPERATE') == 1:
    contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contCreditComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    if contDebitContabil:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
    contCreditComplet = contCreditComplet + '-7588900000'
    service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccountRec",[contDebitComplet, contCreditComplet,app,mbo])
    mbo.setFlag(MboConstants.READONLY, False)
   elif GestDestinatieMbo.getBoolean('CXDESEUPERICULOS') == 1:
    if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
    else:
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contCreditComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    if contDebitContabil:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
    contCreditComplet = contCreditComplet + '-8XXTEMP000' # regula de la Daniel Nitu
    service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
    #seteaza contul suplimentar de cheltuiala sa poata fi editabil dupa receptia in gestiunea piese recuperate
    mbo.setFlag(MboConstants.READONLY, False)
   elif GestDestinatieMbo.getBoolean('CXDESEURI') == 1:
    #receptia in gestiunea destinatie se va face pe cod tip gestiune din inventarul gestiunii destinatie daca acesta exista
    if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
    else:
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contCreditComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Commodity Code de pe articol in Planul de Conturi -> Resource Codes
    if contDebitContabil:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
    contCreditComplet = contCreditComplet + '-7110000000' # regula de la D Nitu
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccountRec",[contDebitComplet, contCreditComplet,app,mbo])
    #seteaza contul suplimentar de cheltuiala sa poata fi editabil dupa receptia in gestiunea piese recuperate
    mbo.setFlag(MboConstants.READONLY, False)
   elif GestDestinatieMbo.getBoolean('CXGESTIUNEFINITE') == 1:
    if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
    else:
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contCreditComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    if contDebitContabil:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
    contCreditComplet = contCreditComplet + '-7110000000'
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccountRec",[contDebitComplet, contCreditComplet,app,mbo])
    #seteaza contul suplimentar de cheltuiala sa poata fi editabil dupa receptia in gestiunea piese recuperate
    mbo.setFlag(MboConstants.READONLY, False)
   elif GestDestinatieMbo.getBoolean('CXGESTIUNEMARFURI') == 1 :
    if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
    else:
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    #contDebitObInventar = mbo.getMboSet('$CX_CONTINVENTAR', 'POLINE', "ponum=:ponum and polinenum=:polinenum and orgid=:orgid and siteid=:siteid").getMbo(0)
    #if contDebitObInventar:
    contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
    #contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
    contCreditComplet = contDebitComplet
    #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Commodity Code de pe articol in Planul de Conturi -> Resource Codes
    if contDebitContabil:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
    #formeaza contul de credit
    contCreditComplet = contCreditComplet +  '-408TEMP000'
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
   elif  GestDestinatieMbo.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA')  == 1:
    if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
    else:
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
    contCreditComplet = contDebitComplet
    #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Commodity Code de pe articol in Planul de Conturi -> Resource Codes
    if contDebitContabil:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
    #formeaza contul de credit
    contCreditComplet = contCreditComplet +  '-408TEMP000'
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccountRec",[contDebitComplet, contCreditComplet,app,mbo])
   else:
    #verificam daca marfa a sosit, daca nu a sosit, aplicam reguli specifice
    if mbo.getBoolean('CXMARFASOSITA') == 1:
     #verificam daca marfa sosita este o piesa reparata; daca da, aplicam reguli specifice
     if mbo.getBoolean('CXREPARAT') == 1:
      if mbo.getString('COMMODITYGROUP') != '24':
       contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
       #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
       contCreditComplet = contDebitComplet
       #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Commodity Code de pe articol in Planul de Conturi -> Resource Codes
       contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contDebitContabil:
        contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
       #formeaza contul de credit - la receptie furnizori va fi cel setat pt Companii in Planul de Conturi
       contCreditComplet = contCreditComplet + '-408TEMP000'
       #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
      else:
       #receptie obiecte inventar - contul de debit in cazul obiectelor de inventar (rotating items) nu se populeaza automat initial
        #ca in cazul marfurilor (non-rotating)
       contDebitObInventar = mbo.getMboSet('$CX_CONTINVENTAR', 'POLINE', "ponum=:ponum and polinenum=:polinenum and orgid=:orgid and siteid=:siteid").getMbo(0)
       if contDebitObInventar:
        contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[contDebitObInventar.getString('GLDEBITACCT')])
        #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
        contCreditComplet = contDebitComplet
       contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contDebitContabil:
        contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
       contCreditComplet = contCreditComplet + '-408TEMP000'
       #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
     elif mbo.getBoolean('CXCENTRALIZAT') == 1:
      #verificam daca marfa sosita este o achizitie facuta la depou si plasata in custodie la revizie (achizitie centralizata)ș daca da, aplicam reguli specifice
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
      #contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
      #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
      contDebit2 = contCredit2 = contCreditComplet = contDebitComplet
      #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Commodity Code de pe articol in Planul de Conturi -> Resource Codes
      contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contDebitContabil:
       contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
      #formeaza contul de credit - la receptia dintr-o achizitie centralizata, creditul la prima nota contabila va fi 48109
      contCreditComplet = contCreditComplet + '-4810900000'
      #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma prima nota contabila de trimis catre Oracle
      service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
      #formeaza nota 2 contabila 481 = 451
      #Actualizeaza pe debitul lui 481 functiunea cu cea de central asociata regionalei destinatie in domeniul CXBALANTE
      contDebit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit2,app,mbo]) +'-4810900000-00000-0000-0000-0000-000000'
      mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      #La nota de credit pt 451 functiunea va fi cea cu U aferenta regionalei destinatie
      contCredit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneUAchizCentral",[contCredit2,app,mbo])+ '-4511900000-00000-0000-0000-0000-000000'
      mbo.setValue('CXCREDITEXTRA', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     elif mbo.getBoolean('CXCURATAT') == 1:
      #verificam daca marfa sosita sunt articole primite de la curatatorie; daca da, aplicam reguli specifice
      if mbo.getString('COMMODITYGROUP') != '24':
       contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
       #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
       contCreditComplet = contDebitComplet
       #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Commodity Code de pe articol in Planul de Conturi -> Resource Codes
       contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contDebitContabil:
        contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
       contCreditComplet = contCreditComplet + '-3510300000'
       #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
      else:
       #receptie obiecte inventar - contul de debit in cazul obiectelor de inventar (rotating items) nu se populeaza automat initial
        #ca in cazul marfurilor (non-rotating)
       contDebitObInventar = mbo.getMboSet('$CX_CONTINVENTAR', 'POLINE', "ponum=:ponum and polinenum=:polinenum and orgid=:orgid and siteid=:siteid").getMbo(0)
       if contDebitObInventar:
        contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[contDebitObInventar.getString('GLDEBITACCT')])
        #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
        contCreditComplet = contDebitComplet
       contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contDebitContabil:
        contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
       contCreditComplet = contCreditComplet + '-3510300000'
       #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
     else:
      contDebitObInventar = mbo.getMboSet('$CX_CONTINVENTAR', 'POLINE', "ponum=:ponum and polinenum=:polinenum and orgid=:orgid and siteid=:siteid").getMbo(0)
      if contDebitObInventar:
       contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[contDebitObInventar.getString('GLDEBITACCT')])
       #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
       contCreditComplet = contDebitComplet
       #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Commodity Code de pe articol in Planul de Conturi -> Resource Codes
       contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contDebitContabil:
        contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
       #formeaza contul de credit - la receptie furnizori va fi cel setat pt Companii in Planul de Conturi
       contCreditContabil = mbo.getMboSet('$CX_CONTCREDIT', 'COMPANYACCDEF', "type = 'V' and orgid=:orgid").getMbo(0)
       if contCreditContabil:
        contDeTransformat = contCreditContabil.getString('RBNIACC')
        contTransformat = contDeTransformat.split(delimitator, 3)
        contCreditComplet = contCreditComplet + '-' + contTransformat[3]
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
    else:
     if mbo.getString('COMMODITYGROUP') != '24':
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[GestDestinatieMbo.getString('CONTROLACC')])
      contCreditComplet = contDebitComplet
      #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Commodity Code de pe articol in Planul de Conturi -> Resource Codes
      contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contDebitContabil:
       contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
      #formeaza contul de credit - la receptie furnizori fara marfa sosita va fi 3510100000
      contCreditComplet = contCreditComplet + '-3510100000'
      #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
      service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
     else:
      #receptie obiecte inventar - contul de debit in cazul obiectelor de inventar (rotating items) nu se populeaza automat initial
       #ca in cazul marfurilor (non-rotating)
      contDebitObInventar = mbo.getMboSet('$CX_CONTINVENTAR', 'POLINE', "ponum=:ponum and polinenum=:polinenum and orgid=:orgid and siteid=:siteid").getMbo(0)
      if contDebitObInventar:
       contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[contDebitObInventar.getString('GLDEBITACCT')])
       contCreditComplet = contDebitComplet
       contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contDebitContabil:
        contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
      contCreditContabil = mbo.getMboSet('$CX_CONTCREDIT', 'COMPANYACCDEF', "type = 'V' and orgid=:orgid").getMbo(0)
      #formeaza contul de credit - la receptie furnizori fara marfa sosita va fi 3510100000
      contCreditComplet = contCreditComplet + '-3510100000'
      #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
      service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
   #daca commodity group nu e completat deja in item master actualizeaza valoarea cu cea de pe linia de receptie
   codTipGestiune = mbo.getMboSet('$CX_ITEM', 'ITEM', "itemnum = :itemnum and itemsetid=:itemsetid").getMbo(0)
   if codTipGestiune:
    if codTipGestiune.getString('COMMODITYGROUP') is None or codTipGestiune.isNull('COMMODITYGROUP'):
     if mbo.getString('COMMODITYGROUP') !='24':
      codTipGestiune.setValue('COMMODITYGROUP', mbo.getString('COMMODITYGROUP'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     else:
      #verifica intai ca articolul este definit ca rotativ in nomenclator, in caz contrar afiseaza mesaj de eroare
      if codTipGestiune.getBoolean('ROTATING') == 1:
       codTipGestiune.setValue('COMMODITYGROUP', mbo.getString('COMMODITYGROUP'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      else:
       service.error("CXMATRECTRANS", "CXObiectInventar", [mbo.getString('COMMODITYGROUP')])
 ##############    TRANZACTII DE IESIRE CU TRANSFER  ######################################################################################
 elif mbo.getString('ISSUETYPE')=='SHIPTRANSFER':
  #suprascrie contul debitor inserat automat de Maximo in Matrectrans la Transfer, cu cel din Invuseline
  contDebitInvuseline = mbo.getMboSet('$CX_INVUSELINE', 'INVUSELINE', "orgid=:orgid and invuselineid=:invuselineid").getMbo(0)
  if contDebitInvuseline:
   contDebitMatrectrans = contDebitInvuseline.getString('GLDEBITACCT')
   mbo.setValue('GLDEBITACCT', contDebitMatrectrans, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 ##############    TRANZACTII DE INTRARE CU TRANSFER  #####################################################################################
 elif mbo.getString('ISSUETYPE') in ['SHIPRECEIPT','VOIDSHIPRECEIPT','SHIPRETURN']:
  if mbo.getString('ISSUETYPE')=='SHIPRECEIPT':
   toGestiune = mbo.getMboSet('$CX_toLoc', 'LOCATIONS', "location = :tostoreloc and (CXGESTIUNEMARFURI=1 or CXCUSTODIETERTI=1 or CXCUSTODIELASATATERTI=1 or CXCUSTODIE=1 or CXGESTIUNEFINITE=1)").getMbo(0)
   if toGestiune:
    val = mbo.getString('CXCODCUSTODIE')
    if not val or val.strip() == "":
     errorgroup = "CXCODSECUNDAR"
     errorkey = "CXNUEXISTA"
  balGestDestinatieMbo = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
  #if balGestDestinatieMbo:
   #if (balGestDestinatieMbo.getBoolean('CXCUSTODIETERTI') == 1): #or (balGestDestinatieMbo.getBoolean('CXDEFECTE') == 1):
    #articolCustodie = mbo.getMboSet('$CX_INVENTORY', 'INVENTORY', "itemnum = :itemnum and location=:tostoreloc").getMbo(0)
    #if articolCustodie:
     #articolCustodie.setValue('CXCODCUSTODIE', mbo.getString('CXCODCUSTODIE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
  #receptie transfer in gestiunea destinatie in cadrul aceleiasi regionale
  if mbo.getString('SITEID') == mbo.getString('FROMSITEID'):
   articol = mbo.getMboSet('$CXArtNomenclator', 'ITEM', "itemnum=:itemnum").getMbo(0)
   if articol:
    if not articol.isNull('COMMODITYGROUP'):
     codTipGestiune = articol.getString('COMMODITYGROUP')
     mbo.setValue('COMMODITYGROUP', codTipGestiune, mbo.NOACCESSCHECK)
   balGestSursa = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
   if balGestSursa:
    balantaSursa = balGestSursa.getString('CXBALGESTIUNE')
    balSursaDefecte = balGestSursa.getBoolean('CXDEFECTE')
    balSursaMagazie = balGestSursa.getBoolean('CXGESTIUNEMARFURI')
    balSursaAlimentatiePublica = balGestSursa.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA')
    balSursaCustodieLasatalaTerti = balGestSursa.getBoolean('CXCUSTODIELASATATERTI')
    functiuneSursa = balGestSursa.getString('CONTROLACC')
    functiuneSursa=functiuneSursa.split('-')[1]
   balGestDestinatieMbo = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
   if balGestDestinatieMbo:
    balantaDest = balGestDestinatieMbo.getString('CXBALGESTIUNE')
    balDestDeseuri = balGestDestinatieMbo.getBoolean('CXDESEURI')
    balDestMagazie = balGestDestinatieMbo.getBoolean('CXGESTIUNEMARFURI')
    baldestAlimentatiePublica = balGestDestinatieMbo.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA')
    baldestCustodieLasatalaTerti = balGestDestinatieMbo.getBoolean('CXCUSTODIELASATATERTI')
    functiuneDestinatie = balGestDestinatieMbo.getString('CONTROLACC')
    functiuneDestinatie=functiuneDestinatie.split('-')[1]
   if balantaSursa !=balantaDest:
    if functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     contDebit = mbo.getString('GLDEBITACCT')
     contDFaraCentruCost = contDebit.split(delimitator, 2)
     contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
     contCredit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit,app,mbo])
     contCredit=contCredit+ '-4810900000'
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contDebit = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebit])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
    elif functiuneSursa  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     contDebit = mbo.getString('GLDEBITACCT')
     contDFaraCentruCost = contDebit.split(delimitator, 2)
     contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
     contCredit = contDebit
     contDebit=contDebit+ '-4810900000'
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contCredit = service.invokeScript("CXMATRECTRANS_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contCredit,contDebit,app,mbo])
    elif functiuneSursa  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     contDebit = mbo.getString('GLDEBITACCT')
     contDFaraCentruCost = contDebit.split(delimitator, 2)
     contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
     contDebit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contDebit,app,mbo])
     contCredit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit,app,mbo])
     contDebit=contDebit+ '-4511900000'
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contCredit = service.invokeScript("CXMATRECTRANS_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
    elif functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     contDebit = mbo.getString('GLDEBITACCT')
     contDFaraCentruCost = contDebit.split(delimitator, 2)
     contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
     contCredit = contDebit
     contCredit=contCredit+ '-4810900000'
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contDebit = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebit])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
    elif not mbo.isNull('CXCODCUSTODIE'):
     #daca este receptia in custodie a unui transfer (ex motorina in gestiunea revizie din gestiunea depou), aplica reguli specifice 83xx = 8xxTEMP
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
     contCreditComplet = contDebitComplet
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     if contDebitContabil:
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
      contCreditComplet = contCreditComplet + '-3510400000'
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
    else:
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
     contCreditComplet = contDebitComplet + '-4810900000'
     #suprascrie contul de stoc in functie de Cod Tip gestiune din inventar pt gestiunile 'C0000401','C0000501','C0526201','C0538001','C0510001'  si BAD BRASOV ('C0526201','C0598001')
     if balSursaAlimentatiePublica ==1 or balSursaMagazie==1:
      result=1
     else:
      result=0
     contDebitComplet=service.invokeScript("CXMATRECTRANS_HELP","verif_gestiune_magazie",[result,balDestMagazie,contCreditComplet,mbo])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
   else:
    if functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     contDebit = mbo.getString('GLDEBITACCT')
     contDFaraCentruCost = contDebit.split(delimitator, 2)
     contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
     contCredit = contDebit
     contCredit=contCredit+ '-3510400000'
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contDebit = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebit])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
    elif balSursaDefecte == 1 and balDestDeseuri == 1:
     #daca transferul se face din gestiunea Piese defecte in gestiunea Deseuri, aplica reguli specifice
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
     contCreditComplet = contDebitComplet + '-7110000000'
     contDebitComplet = contDebitComplet + '-3460000000'
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
    else:
     if not mbo.isNull('CXCODCUSTODIE'):
      #daca este receptia in custodie a unui transfer (ex motorina in gestiunea revizie din gestiunea depou), aplica reguli specifice 83xx = 8xxTEMP
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
      contCreditComplet = contDebitComplet
      #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Cod Tip Custodie de pe articol in Planul de Conturi -> Resource Codes
      contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      if contDebitContabil:
       #nota debit
       contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contDebitContabil.getString('CXCONTSTOC'),contDebitComplet])
       #nota credit
       contCreditComplet = contCreditComplet + '-3510400000'#+'-00000-0000-0000-0000-000000'
      #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
      service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
     elif baldestCustodieLasatalaTerti ==1:
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
      contDebitComplet = mbo.getString('GLDEBITACCT')
      if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
       contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contDebitContabil:
       contDeTransformat = contDebitContabil.getString('CXCONTSTOC')
       contTransformat = contDeTransformat.split(delimitator, 3)
      contCreditComplet = contDebitComplet + '-3510400000' # regula de la Daniel Nitu
      contDebitComplet = contDebitComplet + '-' + contTransformat[3]
      service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
     else:
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
      contDebitComplet = mbo.getString('GLDEBITACCT')
      #contul de credit la transfer in aceeasi regionala va fi implicit 481
      contCreditComplet = contDebitComplet + '-3510400000'
      #suprascrie contul de stoc in functie de Cod Tip gestiune din inventar pt gestiunile 'C0000401','C0000501','C0526201','C0538001','C0510001' 'C0526201','C0598001'
      if balSursaAlimentatiePublica ==1 or balSursaMagazie==1:
       result=1
      else:
       result=0
      contDebitComplet=service.invokeScript("CXMATRECTRANS_HELP","verif_gestiune_magazie",[result,balDestMagazie,contCreditComplet,mbo])
      #finalizeaza prima nota contabila de la receptia in regionala destinatie
      service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
   # #1606 - aceeasi regionala: dupa nota standard, creditul 48109/45119 devine 8XXTEMP
   aplicaCreditReceptie1606(mbo)
  else:
   GestSursa = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:fromsiteid").getMbo(0)
   if GestSursa:
    tipLocSursa = GestSursa.getString('TYPE')
   GestDestinatieMbo = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
   if GestDestinatieMbo:
    tipLocDest = GestDestinatieMbo.getString('TYPE')
   if tipLocSursa == 'STOREROOM' and tipLocDest == 'LABOR':
    contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
    contCreditComplet = contDebitComplet
    contDebitComplet = contDebitComplet + '-8035000000-00000-0000-0000-0000-000000'
    contCreditComplet = contCreditComplet + '-8XXTEMP000-00000-0000-0000-0000-000000'
    mbo.setValue('GLDEBITACCT', contDebitComplet, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    mbo.setValue('GLCREDITACCT', contCreditComplet, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   elif tipLocSursa == 'LABOR' and tipLocDest == 'LABOR' and mbo.getString('COMMODITYGROUP') == '31':
    contDest = GestDestinatieMbo.getString('CONTROLACC')
    mbo.setValue('GLDEBITACCT', contDest + '-8035000000-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    mbo.setValue('GLCREDITACCT', contDest + '-8XXTEMP000-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   elif tipLocSursa == 'STOREROOM' and tipLocDest == 'HOLDING':
    balGestSursa = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:fromsiteid").getMbo(0)
    functiuneSursa = balGestSursa.getString('CONTROLACC')
    functiuneSursa=functiuneSursa.split('-')[1]
    balGestDestinatie = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=(select tostoreloc from invuseline where invuselineid=:invuselineid) and orgid=:orgid and siteid=:siteid").getMbo(0)
    if not balGestDestinatie.isNull('CONTROLACC'):
     functiuneDestinatie = balGestDestinatie.getString('CONTROLACC')
     functiuneDestinatie=functiuneDestinatie.split('-')[1]
    else:
     functiuneDestinatie='nueste'
    if functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     cont = service.invokeScript("CXMATRECTRANS_HELP","set3XXXXGest_45119Decontari",[mbo.getInt("INVUSELINEID"), app, mbo])
     contDebit, contCredit = cont.split("+")
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
    elif functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     cont = service.invokeScript("CXMATRECTRANS_HELP","set3XXXXGest_48109Gest",[mbo.getInt("INVUSELINEID"), app, mbo])
     contDebit, contCredit = cont.split("+")
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
     #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
     contCredit2 = mbo.getString('GLDEBITACCT')
     contCFaraCentruCost2 = contCredit2.split(delimitator, 2)
     contCredit2 = mbo.getString("SITEID")+delimitator+contCFaraCentruCost2[1]+'-00000'
     contDebit2 =contCredit2
     contCredit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contCredit2,app,mbo])
     contCredit2=contCredit2+'-4511900000' + '-00000-0000-0000-0000-000000'
     contDebit2 = service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit2,app,mbo])
     contDebit2 = contDebit2 +'-4810900000' + '-00000-0000-0000-0000-000000'
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[ contDebit,contCredit,app,mbo])
     mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     mbo.setValue('CXCREDITEXTRA', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    elif functiuneSursa  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     cont = service.invokeScript("CXMATRECTRANS_HELP","set3XXXXGest_45119Decontari",[mbo.getInt('INVUSELINEID'), app, mbo])
     contDebit, contCredit = cont.split("+")
     contCredit2 = mbo.getString('GLDEBITACCT')
     contCFaraCentruCost2 = contCredit2.split(delimitator, 2)
     contCredit2 = mbo.getString("SITEID")+delimitator+contCFaraCentruCost2[1]+'-00000'
     contDebit2 =contCredit2
     contCredit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contCredit2,app,mbo])
     contCredit2=contCredit2+'-4511900000' + '-00000-0000-0000-0000-000000'
     contDebit2 = service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit2,app,mbo])
     contDebit2 = contDebit2 +'-4810900000' + '-00000-0000-0000-0000-000000'
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
     mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     mbo.setValue('CXCREDITEXTRA', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    elif functiuneSursa in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     contDebit = mbo.getString('GLDEBITACCT')
     contDFaraCentruCost = contDebit.split(delimitator, 2)
     contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
     contDebit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contDebit,app,mbo])
     contCredit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit,app,mbo])
     contDebit=contDebit+ '-4511900000'
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contCredit = service.invokeScript("CXMATRECTRANS_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contCredit,contDebit,app,mbo])
    elif functiuneDestinatie in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
     contDebit = mbo.getString('GLDEBITACCT')
     contDFaraCentruCost = contDebit.split(delimitator, 2)
     contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
     contDebit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contDebit,app,mbo])
     contCredit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit,app,mbo])
     contDebit=contDebit+ '-4511900000'
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contCredit = service.invokeScript("CXMATRECTRANS_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contCredit,contDebit,app,mbo])
    else:
     #suprascrie cod tip gestiune cu codul articolului din nomenclator pentru receptie shipment
     articol = mbo.getMboSet('$CXArtNomenclator', 'ITEM', "itemnum=:itemnum").getMbo(0)
     if articol:
      if not articol.isNull('COMMODITYGROUP'):
       codTipGestiune = articol.getString('COMMODITYGROUP')
       mbo.setValue('COMMODITYGROUP', codTipGestiune, mbo.NOACCESSCHECK)
     locinvUseLineGestDest = mbo.getMboSet('$CX_Invuseline', 'INVUSELINE', "invuselineid=:invuselineid").getMbo(0)
     locDestinvUseLine = locinvUseLineGestDest.getString('TOSTORELOC')
     glaccountLoc=locinvUseLineGestDest.getMboSet('$CX_CONTROLACCLOC', 'LOCATIONS', "location=:tostoreloc").getMbo(0)
     contcontrol=glaccountLoc.getString('CONTROLACC')
     contDebitComplet = contcontrol
     contCreditComplet=contDebitComplet +'-4810900000'
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contDebitComplet])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     contCredit2 = mbo.getString('GLDEBITACCT')
     contCFaraCentruCost2 = contCredit2.split(delimitator, 2)
     contCredit2 = mbo.getString("SITEID")+delimitator+contCFaraCentruCost2[1]+'-00000'
     contDebit2 =contCredit2
     contCredit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contCredit2,app,mbo])
     contCredit2=contCredit2+'-4511900000' + '-00000-0000-0000-0000-000000'
     contDebit2 = service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit2,app,mbo])
     contDebit2 = contDebit2 +'-4810900000' + '-00000-0000-0000-0000-000000'
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
     mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     mbo.setValue('CXCREDITEXTRA', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   elif tipLocSursa == 'STOREROOM' and tipLocDest == 'STOREROOM':
    if mbo.getString('SITEID') not in ['C10']:# ['C00','C10']:
     balGestSursa = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:fromsiteid").getMbo(0)
     functiuneSursa = balGestSursa.getString('CONTROLACC')
     functiuneSursa=functiuneSursa.split('-')[1]
     balantaSursa = balGestSursa.getString('CXBALGESTIUNE')
     balGestDestinatie = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
     functiuneDestinatie = balGestDestinatie.getString('CONTROLACC')
     functiuneDestinatie=functiuneDestinatie.split('-')[1]
     balantaDest = balGestDestinatie.getString('CXBALGESTIUNE')
     if balantaSursa !=balantaDest:
      if functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
       contDebit = mbo.getString('GLDEBITACCT')
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
       contCredit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contDebit,app,mbo])
       contCredit=contCredit+ '-4511900000'
       if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
       else:
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contDebit = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebit])
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
      elif functiuneSursa  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
       contDebit = mbo.getString('GLDEBITACCT')
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
       contCredit= contDebit
       contCredit=contCredit+ '-4810900000'
       if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
       else:
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contDebit = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebit])
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
       #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       contCredit2 = mbo.getString('GLDEBITACCT')
       contCFaraCentruCost2 = contCredit2.split(delimitator, 2)
       contCredit2 = mbo.getString("SITEID")+delimitator+contCFaraCentruCost2[1]+'-00000'
       contDebit2 =contCredit2
       contCredit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contCredit2,app,mbo])
       contCredit2=contCredit2+'-4511900000' + '-00000-0000-0000-0000-000000'
       contDebit2 = service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit2,app,mbo])
       contDebit2 = contDebit2 +'-4810900000' + '-00000-0000-0000-0000-000000'
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
       mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
       mbo.setValue('CXCREDITEXTRA', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      elif functiuneSursa  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
       contDebit = mbo.getString('GLDEBITACCT')
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = mbo.getString("SITEID")+delimitator+contDFaraCentruCost[1]+'-00000'
       contCredit =  contDebit
       contCredit=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contCredit,app,mbo])
       contCredit=contCredit+ '-4511900000'
       if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
       else:
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contDebit = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebit])
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebit,contCredit,app,mbo])
      elif functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
       contDebit = mbo.getString('GLDEBITACCT')
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
       contCredit= contDebit
       contCredit=contCredit+ '-4810900000'
       if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
       else:
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contDebit = service.invokeScript("CXMATRECTRANS_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebit])
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       contCredit2 = mbo.getString('GLDEBITACCT')
       contCFaraCentruCost2 = contCredit2.split(delimitator, 2)
       contCredit2 = mbo.getString("SITEID")+delimitator+contCFaraCentruCost2[1]+'-00000'
       service.log_info("DANIEL: "+ contCredit2)
       contDebit2 =contCredit2
       #service.log_info("CRISTIIIII 1" + mbo.getString('SITEID')[-2:])
       #service.log_info("CRISTIIIII 2" + mbo.getString('FROMSITEID')[-2:])
       contCredit2=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contCredit2,app,mbo])
       contCredit2=contCredit2+'-4511900000' + '-00000-0000-0000-0000-000000'
       contDebit2 = service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebit2,app,mbo])
       contDebit2 = contDebit2 +'-4810900000' + '-00000-0000-0000-0000-000000'
       service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[ contDebit,contCredit,app,mbo])
       mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
       mbo.setValue('CXCREDITEXTRA', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     else:
      #suprascrie cod tip gestiune cu codul articolului din nomenclator pentru receptie shipment
      articol = mbo.getMboSet('$CXArtNomenclator', 'ITEM', "itemnum=:itemnum").getMbo(0)
      if articol:
       if not articol.isNull('COMMODITYGROUP'):
        codTipGestiune = articol.getString('COMMODITYGROUP')
        mbo.setValue('COMMODITYGROUP', codTipGestiune, mbo.NOACCESSCHECK)
      contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
      contDebit2 = contCredit2 = contCreditComplet = contDebitComplet
      contDebitComplet=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneC",[contDebitComplet,app,mbo])
      contDebitComplet=contDebitComplet+ '-4810900000'
      #La nota de credit pt 451 functiunea va fi cea cu U aferenta regionalei destinatie
      contCreditComplet=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contCreditComplet,app,mbo])+ '-4511900000'
      #finalizeaza prima nota contabila de la receptia in regionala destinatie
      service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
      if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contDebit2Contabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contDebit2Contabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contDebit2Contabil:
       contDeTransformat = contDebit2Contabil.getString('CXCONTSTOC')
       contTransformat = contDeTransformat.split(delimitator, 3)
       contDebit2 = contDebit2+delimitator+contTransformat[3]+'-00000-0000-0000-0000-000000'
       mbo.setValue('CXDEBITEXTRA', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      contCredit2 = contCredit2 + '-4810900000-00000-0000-0000-0000-000000'
      mbo.setValue('CXCREDITEXTRA', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    else:
     service.log_info("contDebitComplet:" + mbo.getString('GLDEBITACCT') )
     contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","custodieterti_83XX_8xxTEMP",[mbo.getString('GLDEBITACCT')])
     contCreditComplet = contDebitComplet
     service.log_info("contCreditComplet:" + mbo.getString('GLDEBITACCT') )
     service.log_info("FROMSITEID:" + mbo.getString('FROMSITEID') )
     service.log_info("SITEID EE:" + mbo.getString('SITEID') )
     contCreditComplet=service.invokeScript("CXMATRECTRANS_HELP","setFunctiuneU",[contCreditComplet,app,mbo])+ '-4511900000'
     balDestMagazie = balGestDestinatieMbo.getBoolean('CXGESTIUNEMARFURI')
     if mbo.getString("CXCODCUSTODIE") is not None  and mbo.getString("CXCODCUSTODIE").strip() != "":
      contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
      contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     #contDebitComplet = service.invokeScript("CXMATRECTRANS_HELP","Actualizeaza_contul_debit_pt_nota_creata_latransfer_inRegionalaDestinatie",[balDestMagazie,contDebitContabil.getString('CXCONTSTOC'),mbo])
     service.invokeScript("CXMATRECTRANS_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
 ##############    TRANZACTII DE TRANSFER IN FOLOSINTA In ACEEASI REGIONALA
 elif mbo.getString('ISSUETYPE')=='TRANSFER':
  # #1606 - nota primitorului doar pe linia care intra in LABOR. SHIPRECEIPT catre holding nu ajunge aici.
  notaPrimitor1606 = aplicaNotaPrimitor1606(mbo)
  tipLocSursa=""
  #receptie transfer in gestiunea destinatie in cadrul aceleiasi regionale
  if (not notaPrimitor1606) and mbo.getString('SITEID') == mbo.getString('FROMSITEID'):
   #compara cele doua gestiuni destinatie si sursa pt a determina regula de aplicat
   GestSursa = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
   if GestSursa:
    #balantaSursa = balGestSursa.getString('CXBALGESTIUNE')
    tipLocSursa = GestSursa.getString('TYPE')
   GestDestinatieMbo = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
   if GestDestinatieMbo:
    #balantaDest = balGestDestinatieMbo.getString('CXBALGESTIUNE')
    tipLocDest = GestDestinatieMbo.getString('TYPE')
   if tipLocSursa == 'STOREROOM' and tipLocDest == 'LABOR':
    #insereaza nota contabila suplimentara in MATRECTRANS impreuna cu nota contabila initiala
    issueFrom = mbo.getMboSet('$INVUSELINE', 'INVUSELINE', "invuselineid=:invuselineid and orgid=:orgid and siteid=:siteid").getMbo(0)
    if issueFrom:
     mbo.setValue('CXDEBITEXTRA', issueFrom.getString('CXDEBITOBINV'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     mbo.setValue('CXCREDITEXTRA', issueFrom.getString('CXCREDITOBINV'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   elif tipLocSursa == 'LABOR':
    #insereaza in matrectrans persoana de la care s-a luat din folosinta obiectul de inventar
    issueFrom = mbo.getMboSet('$INVUSELINE', 'INVUSELINE', "invuselineid=:invuselineid and orgid=:orgid and siteid=:siteid").getMbo(0)
    if issueFrom:
     mbo.setValue('CXISSUEFROM', issueFrom.getString('CXISSUEFROM'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     # Ticket #1623 - pentru transfer cazarmament LABOR -> LABOR copiaza si nota contabila suplimentara in MATRECTRANS
     if tipLocDest == 'LABOR' and issueFrom.getString('COMMODITYGROUP') == '31':
      if not issueFrom.isNull('CXDEBITOBINV'):
       mbo.setValue('CXDEBITEXTRA', issueFrom.getString('CXDEBITOBINV'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      if not issueFrom.isNull('CXCREDITOBINV'):
       mbo.setValue('CXCREDITEXTRA', issueFrom.getString('CXCREDITOBINV'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 # Ticket #1751 - dupa copierea CXISSUEFROM din INVUSELINE, inainte de After Save.
 validateTransferPerson1751(mbo)
if launchPoint== 'CXRECAFTERSAVECOMMIT':
 service.log_info("BBBBBBBBBBBBBBBBBBBBBBBBBBBBBB aici este ")
 if (mbo.getString('ISSUETYPE')=='SHIPRECEIPT') or (mbo.getString('ISSUETYPE')=='RECEIPT' and app=='CXRECEIPTS') or (mbo.getString('ISSUETYPE')=='TRANSFER' and app=='CXRECEIPTS'):
  service.log_info('BBBBBBBBBBBBBBBBBBBBBBBBBBBBBB CXRECAFTERSAVECOMMIT 2')
  toGestiune = mbo.getMboSet('$CX_toLoc', 'LOCATIONS', "location = :tostoreloc and (CXGESTIUNEMARFURI=1 or CXCUSTODIETERTI=1 or CXCUSTODIELASATATERTI=1 or CXCUSTODIE=1 or CXGESTIUNEFINITE=1)").getMbo(0)
  if toGestiune:
   service.log_info(' BBBBBBBBBBBBBBBBBBBBBBBBBBBBBB CXRECAFTERSAVECOMMIT 3')
   invSet = mbo.getMboSet(
     "$CX_INV_UPDATE_CODTIPGEST",
     "INVENTORY",
     "itemnum = :itemnum and location = :tostoreloc"
     )
   articolInventar = invSet.getMbo(0)
   if articolInventar:
    con = articolInventar.getMboServer().getDBConnection(userInfo.getConnectionKey())
    # Get a schema name of the server to know from which instance it is running
    schema = articolInventar.getMboServer().getSchemaOwner()
    schema = schema.upper()
    if app=='CXSHIPREC':
     matrectransSet = mbo.getMboSet("$CX_INV_UPDATE_CODTIPGEST",
     "MATRECTRANS",
     "shipmentnum = :shipmentnum and issuetype = 'SHIPRECEIPT'")
     iNVENTORYqUERY = "UPDATE INVENTORY SET CXCODTIPGESTIUNE=(SELECT CXCODCUSTODIE FROM MATRECTRANS WHERE shipmentnum='" + mbo.getString("SHIPMENTNUM") + "' AND ISSUETYPE='SHIPRECEIPT' AND itemnum='" + mbo.getString("ITEMNUM") + "' AND tostoreloc='" + mbo.getString("TOSTORELOC") + "' AND fromstoreloc='" + mbo.getString("FROMSTORELOC") + "' ORDER BY MATRECTRANSID DESC FETCH FIRST 1 ROW ONLY) WHERE itemnum='" + mbo.getString("ITEMNUM") + "' AND location='" + mbo.getString("TOSTORELOC") + "'"
    else:
     iNVENTORYqUERY = "UPDATE  INVENTORY SET CXCODTIPGESTIUNE=(SELECT CXCODCUSTODIE FROM MATRECTRANS WHERE ponum = '"+mbo.getString("PONUM")+"' AND POLINENUM='"+mbo.getString("POLINENUM")+"' AND ISSUETYPE='RECEIPT') WHERE itemnum = '"+mbo.getString("ITEMNUM")+"' and location = '"+mbo.getString("TOSTORELOC")+"'"
     #iNVENTORYqUERY = "UPDATE  INVENTORY SET CXCODTIPGESTIUNE='"+mbo.getString("CXCODCUSTODIE")+"' WHERE itemnum = '"+mbo.getString("ITEMNUM")+"' and location = '"+mbo.getString("TOSTORELOC")+"'"
    service.log_info(str(iNVENTORYqUERY))
    s= con.createStatement()
    try:
     s.execute(iNVENTORYqUERY)
     s.close()
    except:
     service.log_info('*** Eroare CXMATRECTRANSTEST - Actualizare cod secundar pe inventar ***')
if launchPoint == 'CXRECAFTERSAVE':
 if mbo.getString('ISSUETYPE')=='RECEIPT' and mbo.getString('STATUS')=='COMP' and mbo.getString('COMMODITYGROUP') !='24':
  #actualizeaza si contul asociat articolului in INVENTORY pentru a fi populat automat de Maximo la un viitor consum/transfer
  articolInventar = mbo.getMboSet('$CX_INVENTORY', 'INVENTORY', "itemnum = :itemnum and location=:tostoreloc").getMbo(0)
  if articolInventar:
   if articolInventar.getString('GLACCOUNT') is None or articolInventar.isNull('GLACCOUNT'):
    contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    if contDebitContabil:
     articolInventar.setValue('GLACCOUNT', contDebitContabil.getString('GLDEFAULT'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 #insereaza in tabelul ASSET nr. obiect inventar introdus manual in fereastra de receptie articole rotative
 if mbo.getString('ISSUETYPE')=='RECEIPT' and mbo.getString('STATUS')=='COMP':
  owner= mbo.getOwner()
  if owner and owner.getRecordMboName()=='PO':
   rotAssetMbo=owner.getMboSet('ASSETINPUT')
   rotAsset=rotAssetMbo.moveFirst()
   while rotAsset:
    #obtine obiectul de inventar din fereastra in care a fost introdus manual la receptie
    ObInventar = rotAsset.getString('CXNRINVENTAR')
    AssetMboSet=mbo.getMboSet('$CX_ASSET', 'ASSET', "assetnum='"+ rotAsset.getString('ASSETNUM') +"' and orgid=:orgid")
    AssetMbo=AssetMboSet.getMbo(0)
    if AssetMbo:
     AssetMbo.setValue('CXNRINVENTAR', ObInventar, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     AssetMboSet.save()
     #AssetMbo.close()
    rotAsset=rotAssetMbo.moveNext()
   rotAssetMbo.close()
  #actualizeaza Cod Custodie in Inventory pentru articolul receptionat in gestiune de tip custodie
  GestDestinatieMbo = mbo.getMboSet('$CX_GESTIUNE', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
  if GestDestinatieMbo:
   if (GestDestinatieMbo.getBoolean('CXCUSTODIE') == 1): #or (GestDestinatieMbo.getBoolean('CXDEFECTE') == 1):
    articolCustodie = mbo.getMboSet('$CX_INVENTORY', 'INVENTORY', "itemnum = :itemnum and location=:tostoreloc").getMbo(0)
    if articolCustodie:
     articolCustodie.setValue('CXCODTIPGESTIUNE', mbo.getString('CXCODCUSTODIE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     articolCustodie.setValue('CXCODCUSTODIE', mbo.getString('CXCODCUSTODIE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   elif GestDestinatieMbo.getString('TYPE') == 'HOLDING' and not mbo.isNull('CXCODCUSTODIE'):
    #verifica daca este o receptie in custodie a unui articol rotativ
    poline = mbo.getMboSet('POLINE').getMbo(0)
    if poline:
     storeloc = poline.getMboSet('CXSTOREROOM').getMbo(0)
     if storeloc:
      if storeloc.getBoolean('CXCUSTODIE') == 1:
       #receptie obiecte inventar - populeaza cod tip custodie in INVENTORY
       articolCustodie = mbo.getMboSet('$CX_INVENTORY', 'INVENTORY', "itemnum = :itemnum and location='"+storeloc.getString('LOCATION') +"'").getMbo(0)
       if articolCustodie:
        codCustodie = mbo.getString('CXCODCUSTODIE')
        articolCustodie.setValue('CXCODTIPGESTIUNE', codCustodie, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
        articolCustodie.setValue('CXCODCUSTODIE', codCustodie, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
        mbo.getThisMboSet().save()
        mbo.getThisMboSet().close()
  #actualizeaza Cod Tip Gestiune in Inventory pt articol receptionat intr-una din gestiunile C0000401','C0526201','C0000501','C0538001','C0510001','C0526201','C0598001'
  LocDestinatiegest = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
  if LocDestinatiegest.getString('CXGESTIUNEALIMENTATIEPUBLICA') :
   articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:tostoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
   if articolInventar:
    if articolInventar.getString('CXCODTIPGESTIUNE') != mbo.getString('CXCODCUSTODIE'):
     articolInventar.setValue('CXCODTIPGESTIUNE', mbo.getString('CXCODCUSTODIE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 ###    OBIECTE DE INVENTAR IN FOLOSINTA     ####################################################################################
 #Insereaza in CXFOLOSITA daca este un transfer de obiect de inventar in folosinta
 if mbo.getString('ISSUETYPE') in ['TRANSFER','SHIPRECEIPT']:
  LocDestinatieSet = mxServer.getMboSet("LOCATIONS", userInfo)
  LocDestinatieSet.setWhere("location='"+mbo.getString('TOSTORELOC')+"' AND orgid='"+mbo.getString('ORGID')+"' AND siteid='"+mbo.getString('SITEID')+"'")
  LocDestinatieSet.reset()
  LocDestinatie = LocDestinatieSet.getMbo(0)
  LocDestinatie = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
  if LocDestinatie:
   tipLocDest = LocDestinatie.getString('TYPE')
   if tipLocDest == 'LABOR':
    #verificam tipul locatiei sursa, daca este Gestiune sau Locatie de folosinta
    tipLocSursa = ''
    locInchidere = mbo.getString('FROMSTORELOC')
    siteInchidere = mbo.getString('FROMSITEID') if mbo.getString('ISSUETYPE') == 'SHIPRECEIPT' else mbo.getString('SITEID')
    persoanaPreda = '' if mbo.isNull('CXISSUEFROM') else mbo.getString('CXISSUEFROM')
    persoanaPrimeste = '' if mbo.isNull('ISSUETO') else mbo.getString('ISSUETO')
    linieFol = None
    if not mbo.isNull('INVUSELINEID'):
     linieFol = mbo.getMboSet('$CX1606FOLLINIE', 'INVUSELINE', 'invuselineid=:invuselineid').getMbo(0)
    LocSursaSet = mxServer.getMboSet("LOCATIONS", userInfo)
    LocSursaSet.setWhere("location='"+mbo.getString('FROMSTORELOC')+"' AND orgid='"+mbo.getString('ORGID')+"' AND siteid='"+(mbo.getString('FROMSITEID') if mbo.getString('ISSUETYPE') == 'SHIPRECEIPT' else mbo.getString('SITEID'))+"'")
    LocSursaSet.reset()
    LocSursa = LocSursaSet.getMbo(0)
    #LocSursa = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:fromsiteid").getMbo(0)
    if LocSursa:
     tipLocSursa = LocSursa.getString('TYPE')
    if linieFol:
     sursaReala = mbo.getMboSet('$CX1606FOLSURSA', 'LOCATIONS', "location='"+linieFol.getString('FROMSTORELOC')+"' and siteid='"+linieFol.getString('SITEID')+"' and orgid=:orgid").getMbo(0)
     destReala = mbo.getMboSet('$CX1606FOLDEST', 'LOCATIONS', "location='"+linieFol.getString('TOSTORELOC')+"' and siteid='"+linieFol.getString('TOSITEID')+"' and orgid=:orgid").getMbo(0)
     tipSursaReala = sursaReala.getString('TYPE') if sursaReala else ''
     tipDestReala = destReala.getString('TYPE') if destReala else ''
     fromSiteMbo = '' if mbo.isNull('FROMSITEID') else mbo.getString('FROMSITEID')
     if eFolosintaHolding1606(mbo.getString('ISSUETYPE'), linieFol.getString('USETYPE'), mbo.getString('TOSTORELOC'), mbo.getString('SITEID'), mbo.getString('FROMSTORELOC'), fromSiteMbo, tipSursaReala, tipDestReala, linieFol.getString('FROMSTORELOC'), linieFol.getString('SITEID'), linieFol.getString('TOSTORELOC'), linieFol.getString('TOSITEID')):
      # Receptia intra in LABOR din holding. Sursa de folosinta este locatia de pe bon, nu H05.
      tipLocSursa = 'LABOR'
      locInchidere = linieFol.getString('FROMSTORELOC')
      siteInchidere = linieFol.getString('SITEID')
      if not linieFol.isNull('CXISSUEFROM'):
       persoanaPreda = linieFol.getString('CXISSUEFROM')
      if not persoanaPrimeste and not linieFol.isNull('ISSUETO'):
       persoanaPrimeste = linieFol.getString('ISSUETO')
      service.log_info('*** CXFOLOSINTA holding ' + locInchidere + ' -> ' + mbo.getString('TOSTORELOC'))
     elif not persoanaPreda and not linieFol.isNull('CXISSUEFROM'):
      persoanaPreda = linieFol.getString('CXISSUEFROM')
    if tipLocSursa == 'STOREROOM':
     cxFolosintaMboSet=mxServer.getMboSet("CXFOLOSINTA", userInfo)
     # adauga inregistrare nou in CXFOLOSINTA
     linieFolosintaMbo=cxFolosintaMboSet.addAtEnd()
     linieFolosintaMbo.setValue("PERSONID",mbo.getString("ISSUETO"))
     linieFolosintaMbo.setValue("ROTASSETNUM",mbo.getString("ROTASSETNUM"))
     linieFolosintaMbo.setValue("ITEMNUM", mbo.getString("ITEMNUM"))
     linieFolosintaMbo.setValue("SITEID",mbo.getString("SITEID"))
     linieFolosintaMbo.setValue("ORGID",mbo.getString("ORGID"))
     linieFolosintaMbo.setValue("LOCATION",mbo.getString("TOSTORELOC"))
     linieFolosintaMbo.setValue("COMMODITYGROUP",mbo.getString("COMMODITYGROUP"))
     linieFolosintaMbo.setValue("CXFROMDATE",mbo.getDate("ACTUALDATE"))
     linieFolosintaMbo.setValue("QUANTITY",mbo.getDouble("QUANTITY"))
     linieFolosintaMbo.setValue("UNITCOST",mbo.getDouble("UNITCOST"))
     linieFolosintaMbo.setValue("CXREFID",mbo.getLong("MATRECTRANSID"))
     linieFolosintaMbo.setValue("CXREFMBO", "MATRECTRANS")
     DocumentSet = mxServer.getMboSet("INVUSE", userInfo)
     DocumentSet.setWhere("invuseid="+str(mbo.getInt('invuseid')))
     DocumentSet.reset()
     Document = DocumentSet.getMbo(0)
     if Document:
      doc = Document.getString('CXBONCONSUM')
      linieFolosintaMbo.setValue("CXNRDOC", doc)
     linieFolosintaMbo.getThisMboSet().save()
     DocumentSet.close()
    elif tipLocSursa == 'LABOR':
     cxFolosintaMboSet=mxServer.getMboSet("CXFOLOSINTA", userInfo)
     linieFolosintaMbo=cxFolosintaMboSet.addAtEnd()
     linieFolosintaMbo.setValue("PERSONID",persoanaPrimeste)
     linieFolosintaMbo.setValue("ROTASSETNUM",mbo.getString("ROTASSETNUM"))
     linieFolosintaMbo.setValue("ITEMNUM", mbo.getString("ITEMNUM"))
     linieFolosintaMbo.setValue("SITEID",mbo.getString("SITEID"))
     linieFolosintaMbo.setValue("ORGID",mbo.getString("ORGID"))
     linieFolosintaMbo.setValue("LOCATION",mbo.getString("TOSTORELOC"))
     linieFolosintaMbo.setValue("COMMODITYGROUP",mbo.getString("COMMODITYGROUP"))
     linieFolosintaMbo.setValue("CXFROMDATE",mbo.getDate("ACTUALDATE"))
     linieFolosintaMbo.setValue("QUANTITY",mbo.getDouble("QUANTITY"))
     linieFolosintaMbo.setValue("UNITCOST",mbo.getDouble("UNITCOST"))
     linieFolosintaMbo.setValue("CXREFID",mbo.getLong("MATRECTRANSID"))
     linieFolosintaMbo.setValue("CXREFMBO", "MATRECTRANS")
     DocumentSet1 = mxServer.getMboSet("INVUSE", userInfo)
     DocumentSet1.setWhere("invuseid="+str(mbo.getInt('invuseid')))
     DocumentSet1.reset()
     Document1 = DocumentSet1.getMbo(0)
     if Document1 :
      if mbo.getString("TOSTORELOC") and not mbo.getString("TOSTORELOC").strip().upper().endswith("CASARE"):
       doc = Document1.getString('CXBONCONSUM')
       linieFolosintaMbo.setValue("CXNRDOC", doc)
     linieFolosintaMbo.getThisMboSet().save()
     DocumentSet1.close()
     #dupa ce insereaza linia noua, actualizeaza linia din CXFOLOSINTA de pe care s-a luat obiectul de inventar
     if not mbo.isNull('ROTASSETNUM'):#  and mbo.getString("TOSTORELOC") and not mbo.getString("TOSTORELOC").strip().upper().endswith("CASARE"):
      dinFolosintaSet = mxServer.getMboSet("CXFOLOSINTA", userInfo)
      dinFolosintaSet.setWhere("location='"+locInchidere+"' and siteid='"+siteInchidere+"' and personid ='"+persoanaPreda+"' and itemnum ='"+mbo.getString('ITEMNUM')+"' and (COMMODITYGROUP = '"+mbo.getString('COMMODITYGROUP')+"' OR (COMMODITYGROUP IS NULL )) and unitcost = '"+str(mbo.getDouble('UNITCOST'))+"' and rotassetnum = '"+mbo.getString('ROTASSETNUM')+"' and cxladata is null")
      dinFolosintaSet.reset()
      dinFolosintaAsset = dinFolosintaSet.getMbo(0)
      dinFolosintaAsset = dinFolosintaSet.getMbo(0)
      if dinFolosintaAsset:
       dinFolosintaAsset.setValue("CXLADATA",mbo.getDate("ACTUALDATE"))
       dinFolosintaAsset.setValue("CXREFIDTO",mbo.getLong("MATRECTRANSID"))
       dinFolosintaAsset.setValue("CXREFMBOTO", "MATRECTRANS")
       try:
        dinFolosintaSet.save()
       except:
        service.log_info( 'EROAREEEEEEEEEEEEEEEEEEEEEEEEEEEEEE:' + str(exc_info()[0]) + str(exc_info()[1]))
      dinFolosintaSet.close()
     else:
      dinFolosintaSet = mxServer.getMboSet("CXFOLOSINTA", userInfo)
      dinFolosintaSet.setWhere("location='"+locInchidere+"' and siteid='"+siteInchidere+"' and personid ='"+persoanaPreda+"' and itemnum ='"+mbo.getString('ITEMNUM')+"' and (COMMODITYGROUP = '"+mbo.getString('COMMODITYGROUP')+"' OR (COMMODITYGROUP IS NULL )) and unitcost = '"+str(mbo.getDouble('UNITCOST'))+"' and cxladata is null")
      dinFolosintaSet.reset()
      dinFolosintaAsset = dinFolosintaSet.getMbo(0)
      dinFolosinta = dinFolosintaSet.getMbo(0)
      if dinFolosinta:
       cantInFolosinta = dinFolosinta.getDouble("QUANTITY")
       if cantInFolosinta == mbo.getDouble("QUANTITY"):
        dinFolosinta.setValue("CXLADATA",mbo.getDate("ACTUALDATE"))
        dinFolosinta.setValue("CXREFIDTO",mbo.getLong("MATRECTRANSID"))
        dinFolosinta.setValue("CXREFMBOTO", "MATRECTRANS")
        dinFolosintaSet.save()
       elif cantInFolosinta > mbo.getDouble("QUANTITY"):
        cantRamasFolosinta = cantInFolosinta - mbo.getDouble("QUANTITY")
        dinFolosinta.setValue("CXLADATA",mbo.getDate("ACTUALDATE"))
        dinFolosinta.setValue("QUANTITY",mbo.getDouble("QUANTITY"))
        dinFolosinta.setValue("CXREFIDTO",mbo.getLong("MATRECTRANSID"))
        dinFolosinta.setValue("CXREFMBOTO", "MATRECTRANS")
        dinFolosintaNewMbo=dinFolosintaSet.addAtEnd()
        dinFolosintaNewMbo.setValue("PERSONID",dinFolosinta.getString("PERSONID"))
        dinFolosintaNewMbo.setValue("ITEMNUM", dinFolosinta.getString("ITEMNUM"))
        dinFolosintaNewMbo.setValue("SITEID",dinFolosinta.getString("SITEID"))
        dinFolosintaNewMbo.setValue("ORGID",dinFolosinta.getString("ORGID"))
        dinFolosintaNewMbo.setValue("LOCATION",dinFolosinta.getString("LOCATION"))
        dinFolosintaNewMbo.setValue("COMMODITYGROUP",dinFolosinta.getString("COMMODITYGROUP"))
        dinFolosintaNewMbo.setValue("CXFROMDATE",dinFolosinta.getDate("CXLADATA"))
        dinFolosintaNewMbo.setValue("QUANTITY", cantRamasFolosinta)
        dinFolosintaNewMbo.setValue("UNITCOST",dinFolosinta.getDouble("UNITCOST"))
        dinFolosintaNewMbo.setValue("CXREFID",dinFolosinta.getLong("CXREFID"))
        dinFolosintaNewMbo.setValue("CXNRDOC", dinFolosinta.getString("CXNRDOC"))
        dinFolosintaNewMbo.setValue("CXREFMBO", dinFolosinta.getString("CXREFMBO"))
        dinFolosintaSet.save()
      dinFolosintaSet.close()
    LocSursaSet.close()
  LocDestinatieSet.close()
if launchPoint == 'CXNRNIR':
 appName = mbo.getThisMboSet().getParentApp()
 if appName == 'CXSHIPREC':
  if not mbo.isNull('ITEMNUM'):
   articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:tostoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
   if articolInventar:
    if not articolInventar.isNull('CXCODTIPGESTIUNE') :
     mbo.setValue('CXCODCUSTODIE', articolInventar.getString('CXCODTIPGESTIUNE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 appName = mbo.getThisMboSet().getParentApp()
 if not mbo.isNull('PACKINGSLIPNUM'):
  nrnir = mbo.getString('PACKINGSLIPNUM')
  NirSet = mbo.getThisMboSet()
  Nir = NirSet.moveFirst()
  while Nir:
   nrnir2 = Nir.getString('PACKINGSLIPNUM')
   if not nrnir2:
    Nir.setValue('PACKINGSLIPNUM', nrnir, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   Nir = NirSet.moveNext()
if launchPoint == 'CXDATANIR':
 if app == 'CXRECEIPTS':
  datanir = mbo.getDate('ACTUALDATE')
  if not mbo.isNull('PACKINGSLIPNUM'):
   nrnir = mbo.getString('PACKINGSLIPNUM')
   NirSet2 = mbo.getThisMboSet()
   Nir2 = NirSet2.moveFirst()
   while Nir2:
    datanir2 = Nir2.getDate('ACTUALDATE')
    mboValue = Nir2.getMboValue('ACTUALDATE')
    if not Nir2.isNull('PACKINGSLIPNUM'):
     nrnir2 = Nir2.getString('PACKINGSLIPNUM')
    prevDate2 = mboValue.getPreviousValue().asDate()
    if nrnir==nrnir2:
     Nir2.setValue('ACTUALDATE', datanir, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    Nir2 = NirSet2.moveNext()
if launchPoint == 'CXNRFACTURA':
 if not mbo.isNull('CXNRFACTURA'):
  dataFact = mbo.getMboSet('CXINVOICE').getMbo(0)
  if dataFact:
   mbo.setValue('CXDATAFACTURA', dataFact.getDate('INVOICE_DATE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)
  nrfact = mbo.getString('CXNRFACTURA')
  datafact = mbo.getDate('CXDATAFACTURA')
  FactSet = mbo.getThisMboSet()
  Fact = FactSet.moveFirst()
  while Fact:
   nrfact2 = Fact.getString('CXNRFACTURA')
   if not nrfact2:
    Fact.setValue('CXNRFACTURA', nrfact, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    Fact.setValue('CXDATAFACTURA', datafact, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   Fact = FactSet.moveNext()