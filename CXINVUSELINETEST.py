#-------------------------------------------------------------
# AUTOSCRIPT:			CXINVUSELINETEST
# DESCRIPTION:			Invuseline object Script
# AUTHOR:				Andreea / Irina/ CristiG
# Version:              9
# Created:				08-06-2023
# Updated:				30-12-2026
# #1342: pe consum, comp. 5 si 6 ale GLDEBITACCT din CONTROLACC doar daca pe debit sunt inca 00000 / 0000
# #1728: transfer deseuri nepericuloase, acelasi site: expeditorul ramane pe cazurile 2/3/7/8, credit CXCONTSTOC al codului 45 (346)
# #1724: dupa commit, ACTUALDATE retur = CXDATABON daca e dupa ISSUE, altfel ISSUE + 1 minut. Aceeasi data pe MATUSETRANS si CXSTOCURI.
#        Strat nou de retur (REFOBJECTID = MATUSETRANS de RETURN): COSTDATE = data intrarii din CXSTOCURI.
# #1606: TRANSFER rotativ LABOR->LABOR, alta balanta: 8XXTEMP=8035 pe sursa; destinatarul pe linie doar in acelasi site
# CXGLMAGAZIE: pe consum, segmentele 3, 5 si 6 din GLDEBITACCT vin din CXGL03, CXGL05, CXGL06 daca pe linie sunt inca implicite
#-------------------------------------------------------------
from psdi.mbo import Mbo, MboConstants
from psdi.server import MXServer
from psdi.security import UserInfo
from psdi.mbo import SqlFormat
from psdi.webclient.system.session import WebClientSession
from java.io import FileOutputStream
from java.sql import Statement
from java.sql import PreparedStatement
from java.sql import Connection
from java.sql import ResultSet
from psdi.mbo import Mbo
service.log_info('*** Starting Script CXINVUSELINETEST ***')
#####################################
# Define functions
#####################################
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
def testGlAccountsHaveValue():
 if app =='CXINVUSAGE2':
  service.log_info('*** start test GlAccounts have value *** ')
  contDt = mbo.getString('GLDEBITACCT')
  contCt = mbo.getString('GLCREDITACCT')
  try:
   if contDt == "" or contCt =="":
    service.error("CXINVUSAGE", "CXGlAccounts", [str(contCt)])
  except:
   service.error("CXINVUSAGE", "CXGlAccounts", [str(contDt)])
def setRequiredFields():
 # if item is rotating then make assetnum required
 itemNum = mbo.getString('ITEMNUM')
 itemMbo = mbo.getMboSet('$CXITEM', 'ITEM', "itemnum=:itemnum").getMbo(0)
 isRotating = False
 if itemMbo:
  isRotating = itemMbo.getBoolean('ROTATING')
  #service.log_info("HHHHHHHHHHHH: "+ mbo.getString("QUANTITY"))
  if isRotating: # and  mbo.getString("QUANTITY") == "1.000" :
   # set assetnum required CG7APR: mbo.setFieldFlag('ROTASSETNUM', MboConstants.REQUIRED, True)
   mbo.setFieldFlag('ROTASSETNUM', MboConstants.REQUIRED, False)
  else:
   # set assetnum not required
   mbo.setFieldFlag('ROTASSETNUM', MboConstants.REQUIRED, False)
 # Pentru cazarmament cod 31 nerotativ, campurile de persoana
 # CXISSUEFROM (Preluat de la) si ISSUETO (Predat catre) nu sunt obligatorii
 isCod31NonRotating = (
  mbo.getString('COMMODITYGROUP') == '31'
  and itemMbo
  and not isRotating
 )
 # set CXISSUEFROM and ISSUETO required based on location type
 tipLocDest = ''
 tipLocSursa = ''
 balGestSursa = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
 balGestDestinatie = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:TOSTORELOC").getMbo(0)
 if balGestSursa:
  tipLocSursa = balGestSursa.getString('TYPE')
 if balGestDestinatie:
  tipLocDest = balGestDestinatie.getString('TYPE')
 if tipLocSursa == 'LABOR':
  mbo.setFieldFlag('CXISSUEFROM', MboConstants.REQUIRED, not isCod31NonRotating)
 if tipLocDest == 'LABOR':
  mbo.setFieldFlag('ISSUETO', MboConstants.REQUIRED, not isCod31NonRotating)
# Ticket #1751 - verifica persoana din folosinta sursa a activului
# Etapa 1: validare CXISSUEFROM; controalele suplimentare se adauga separat.
def validateRotAssetPerson1751(line):
 if line.getString('USETYPE') != 'TRANSFER':
  return
 # Permite completarea treptata a liniei.
 # Obligativitatea campurilor este tratata separat.
 for field in ['ITEMNUM', 'ROTASSETNUM', 'CXISSUEFROM',
     'FROMSTORELOC', 'SITEID', 'ORGID']:
  if line.isNull(field):
   return
 sourceSet1751 = line.getMboSet(
  '$CX1751SOURCE',
  'LOCATIONS',
  'location = :fromstoreloc'
  ' and siteid = :siteid'
  ' and orgid = :orgid'
 )
 sourceSet1751.reset()
 source1751 = sourceSet1751.getMbo(0)
 if not source1751:
  return
 if source1751.getString('TYPE') != 'LABOR':
  return
 useSet1751 = line.getMboSet(
  '$CX1751PERSONASSET',
  'CXFOLOSINTA',
  'itemnum = :itemnum'
  ' and rotassetnum = :rotassetnum'
  ' and personid = :cxissuefrom'
  ' and location = :fromstoreloc'
  ' and siteid = :siteid'
  ' and orgid = :orgid'
  ' and cxladata is null'
  ' and quantity > 0'
 )
 useSet1751.reset()
 if useSet1751.getMbo(0) is None:
  service.error('CXINVUSAGE', 'CXRotAssetPerson')
# Ticket #1342 - pe ISSUE, dupa ce regulile au format nota,
# componenta 5 (Activitate) si componenta 6 (analiza specifica) din GLDEBITACCT
# se completeaza din LOCATIONS.CONTROLACC (fromstoreloc) doar daca pe debit sunt inca 00000 / 0000.
# Valoarea pusa de utilizator se pastreaza. Componenta ? sau goala pe gestiune nu se copiaza.
# Creditul, segmentele 3-4 si notele suplimentare nu se ating.
def glDebitActivitate1724(debit, control, sep='-'):
 if not debit or not control:
  return debit
 parts = debit.split(sep)
 if len(parts) < 6:
  return debit
 cparts = control.split(sep)
 # indice 4 = componenta 5 (5 caractere), indice 5 = componenta 6 (4 caractere)
 defaultComp = {4: '00000', 5: '0000'}
 for idx in (4, 5):
  if idx >= len(cparts):
   continue
  if parts[idx] != defaultComp[idx]:
   continue
  seg = cparts[idx].strip()
  if seg and '?' not in seg:
   parts[idx] = seg
 return sep.join(parts)
def applyIssueDebitActivitate1724(line):
 if line.getString('USETYPE') != 'ISSUE':
  return
 if line.isNull('GLDEBITACCT') or line.isNull('FROMSTORELOC'):
  return
 locSet = line.getMboSet('$CX1724CTRL', 'LOCATIONS', "location=:fromstoreloc and siteid=:siteid and orgid=:orgid")
 locSet.reset()
 loc = locSet.getMbo(0)
 if not loc or loc.isNull('CONTROLACC'):
  return
 vechi = line.getString('GLDEBITACCT')
 nou = glDebitActivitate1724(vechi, loc.getString('CONTROLACC'), delimitator)
 if nou != vechi:
  service.log_info('*** #1724 GLDEBITACCT ' + vechi + ' -> ' + nou)
  line.setValue('GLDEBITACCT', nou, line.NOACCESSCHECK | line.NOVALIDATION)
# CXGLMAGAZIE - pe ISSUE, dupa #1342, segmentele 3, 5 si 6 vin din antet.
# Se schimba doar daca pe linie sunt inca 00000 / 0000 sau valoarea din CONTROLACC.
# Valoarea pusa manual pe linie se pastreaza.
def debitCuSegmenteAntet(debit, gl03, gl05, gl06, control, sep='-'):
 if not debit:
  return debit
 parts = debit.split(sep)
 if len(parts) < 6:
  return debit
 cparts = control.split(sep) if control else []
 reguli = ((2, gl03, '00000'), (4, gl05, '00000'), (5, gl06, '0000'))
 for idx, val, implicit in reguli:
  if not val:
   continue
  val = val.strip()
  if not val or '?' in val:
   continue
  cur = parts[idx]
  controlSeg = cparts[idx].strip() if idx < len(cparts) else ''
  if cur == implicit or (controlSeg and cur == controlSeg):
   parts[idx] = val
 return sep.join(parts)
def applyIssueSegmenteAntet(line):
 if line.getString('USETYPE') != 'ISSUE' or line.isNull('GLDEBITACCT'):
  return
 owner = line.getOwner()
 if owner is None or owner.getName() != 'INVUSE' or owner.getString('USETYPE') != 'ISSUE':
  return
 gl03 = '' if owner.isNull('CXGL03') else owner.getString('CXGL03')
 gl05 = '' if owner.isNull('CXGL05') else owner.getString('CXGL05')
 gl06 = '' if owner.isNull('CXGL06') else owner.getString('CXGL06')
 control = ''
 if not line.isNull('FROMSTORELOC'):
  locSet = line.getMboSet('$CXGLMAGCTRL', 'LOCATIONS', 'location=:fromstoreloc and siteid=:siteid and orgid=:orgid')
  locSet.reset()
  loc = locSet.getMbo(0)
  if loc and not loc.isNull('CONTROLACC'):
   control = loc.getString('CONTROLACC')
 vechi = line.getString('GLDEBITACCT')
 nou = debitCuSegmenteAntet(vechi, gl03, gl05, gl06, control, delimitator)
 if nou != vechi:
  service.log_info('*** CXGLMAGAZIE linie ' + vechi + ' -> ' + nou)
  line.setValue('GLDEBITACCT', nou, line.NOACCESSCHECK | line.NOVALIDATION)
def return_actual_ms(issue_ms, bon_ms):
 # CXDATABON doar daca e strict dupa consum. Altfel consum + 1 minut.
 if bon_ms is not None and bon_ms > issue_ms:
  return bon_ms
 return issue_ms + 60000
def alignReturnActualDate1724(invuseId):
 # Dupa COMMIT, SQL. Nu atinge INVLIFOFIFOCOST.
 # ACTUALDATE retur = CXDATABON daca e dupa ISSUE, altfel ISSUE + 1 minut.
 from java.sql import Timestamp
 mx = MXServer.getMXServer()
 ui = mx.getSystemUserInfo()
 db = mx.getDBManager()
 key = ui.getConnectionKey()
 con = None
 def close_q(rs, stmt):
  if rs is not None:
   try:
    rs.close()
   except Exception:
    pass
  if stmt is not None:
   try:
    stmt.close()
   except Exception:
    pass
 try:
  con = db.getConnection(key)
  rows = []
  stmt = con.createStatement()
  rs = None
  try:
   rs = stmt.executeQuery(
    "SELECT R.MATUSETRANSID, R.INVUSELINEID, I.ACTUALDATE, U.CXDATABON "
    "FROM MATUSETRANS R JOIN MATUSETRANS I ON I.MATUSETRANSID=R.ISSUEID "
    "JOIN INVUSE U ON U.INVUSEID=R.INVUSEID "
    "WHERE R.INVUSEID=%s AND R.ISSUETYPE='RETURN' AND R.ISSUEID IS NOT NULL "
    "AND I.ACTUALDATE IS NOT NULL" % long(invuseId))
   while rs.next():
    bon = rs.getTimestamp(4)
    rows.append((rs.getLong(1), rs.getLong(2), rs.getTimestamp(3), None if bon is None else bon))
  finally:
   close_q(rs, stmt)
  if not rows:
   return
  ps_use = con.prepareStatement("UPDATE MATUSETRANS SET ACTUALDATE=? WHERE MATUSETRANSID=?")
  ps_j = con.prepareStatement(
   "UPDATE CXSTOCURI SET CXDOCUMENTDATE=? WHERE CXREFMBO='MATUSETRANS' AND CXREFID=?")
  ps_line = con.prepareStatement("UPDATE INVUSELINE SET ACTUALDATE=? WHERE INVUSELINEID=?")
  try:
   by_line = {}
   for mid, lid, issue_date, bon_date in rows:
    chosen = return_actual_ms(issue_date.getTime(), None if bon_date is None else bon_date.getTime())
    stamp = Timestamp(chosen)
    ps_use.setTimestamp(1, stamp)
    ps_use.setLong(2, mid)
    ps_use.executeUpdate()
    ps_j.setTimestamp(1, stamp)
    ps_j.setLong(2, mid)
    ps_j.executeUpdate()
    by_line.setdefault(lid, set()).add(chosen)
   for lid, stamps in by_line.items():
    if len(stamps) != 1:
     service.log_info('*** #1724 linie %s are mai multe ISSUE; ACTUALDATE liniei neschimbat ***' % lid)
     continue
    ps_line.setTimestamp(1, Timestamp(list(stamps)[0]))
    ps_line.setLong(2, lid)
    ps_line.executeUpdate()
   con.commit()
   service.log_info('*** #1724 retur ACTUALDATE = CXDATABON sau ISSUE + 1 min, tranzactii=%s ***' % len(rows))
  finally:
   for ps in (ps_use, ps_j, ps_line):
    try:
     ps.close()
    except Exception:
     pass
 except Exception as ex:
  service.log_info('*** #1724 align ACTUALDATE esuat: ' + str(ex))
  if con is not None:
   try:
    con.rollback()
   except Exception:
    pass
 finally:
  if con is not None:
   try:
    db.freeConnection(key)
   except Exception:
    pass
def fifo_row_key(r):
 # Aceeasi data: refid mic (None = 0), apoi id. Fara lambda: Jython da Mark invalid.
 return (r[1], 0 if r[2] is None else r[2], r[0])
def fifo_layer_date(rows, issue_id):
 # rows: (id, date_ms, refid sau None, qty_micro, ref_id).
 # Intrarile (qty>0) deschid stratul; iesirile consuma cel mai vechi.
 ordered = sorted(rows, key=fifo_row_key)
 buckets = []
 for row in ordered:
  qty = row[3]
  if qty > 0:
   buckets.append([row[1], qty])
   continue
  if qty == 0:
   continue
  need = -qty
  first = None
  for b in buckets:
   if need <= 0:
    break
   if b[1] <= 0:
    continue
   take = b[1] if b[1] < need else need
   if first is None:
    first = b[0]
   b[1] -= take
   need -= take
  if row[4] == issue_id:
   return first
 return None
def _fifo_layer_date_selfcheck():
 def row(i, d, ref, qty, ref_id=None):
  return (i, d, ref, int(round(qty * 1000000)), ref_id)
 if fifo_layer_date([
   row(1, 100, None, 15),
   row(2, 300, 116517, -15, 116517),
  ], 116517) != 100:
  raise ValueError("fifo: consumul trebuie sa ia data intrarii")
 if fifo_layer_date([
   row(1, 100, None, 10),
   row(2, 200, 1, -10, 1),
   row(3, 300, None, 10),
   row(4, 400, 2, -4, 2),
  ], 2) != 300:
  raise ValueError("fifo: stratul vechi epuizat")
 if fifo_layer_date([
   row(1, 100, 5, 10),
   row(2, 200, 9, 10),
   row(3, 300, 3, -15, 3),
  ], 3) != 100:
  raise ValueError("fifo: consum pe doua straturi ia data cea mai veche")
 if fifo_layer_date([row(1, 100, 9, 1), row(2, 100, 5, 1)], 7) is not None:
  raise ValueError("fifo: issue lipsa")
 if return_actual_ms(100, 200) != 200:
  raise ValueError("retur: CXDATABON dupa consum")
 if return_actual_ms(100, 100) != 60100:
  raise ValueError("retur: CXDATABON egal cu consumul")
 if return_actual_ms(100, 50) != 60100:
  raise ValueError("retur: CXDATABON inaintea consumului")
 if return_actual_ms(100, None) != 60100:
  raise ValueError("retur: fara CXDATABON")
def alignReturnCostDate1724(invuseId):
 # Stratul nou creat de RETURN primeste COSTDATE din CXSTOCURI.
 # Daca Maximo a pus cantitatea inapoi pe stratul vechi, nu exista rand nou: nu se atinge.
 from java.sql import Timestamp
 mx = MXServer.getMXServer()
 ui = mx.getSystemUserInfo()
 db = mx.getDBManager()
 key = ui.getConnectionKey()
 con = None
 def close_q(rs, stmt):
  if rs is not None:
   try:
    rs.close()
   except Exception:
    pass
  if stmt is not None:
   try:
    stmt.close()
   except Exception:
    pass
 try:
  con = db.getConnection(key)
  returns = []
  stmt = con.createStatement()
  rs = None
  try:
   rs = stmt.executeQuery(
    "SELECT R.MATUSETRANSID, R.ISSUEID, R.ITEMNUM, R.SITEID, R.STORELOC "
    "FROM MATUSETRANS R WHERE R.INVUSEID=%s AND R.ISSUETYPE='RETURN' "
    "AND R.ISSUEID IS NOT NULL" % long(invuseId))
   while rs.next():
    returns.append((rs.getLong(1), rs.getLong(2), rs.getString(3), rs.getString(4), rs.getString(5)))
  finally:
   close_q(rs, stmt)
  if not returns:
   return
  ps_layer = con.prepareStatement(
   "SELECT INVLIFOFIFOCOSTID FROM INVLIFOFIFOCOST "
   "WHERE REFOBJECT='MATUSETRANS' AND REFOBJECTID=?")
  ps_cost = con.prepareStatement(
   "SELECT UNITCOST FROM CXSTOCURI WHERE CXREFMBO='MATUSETRANS' AND CXREFID=? "
   "AND CXQTY<0 AND UNITCOST IS NOT NULL FETCH FIRST 1 ROW ONLY")
  ps_rows = con.prepareStatement(
   # INITIAL: CXQTY null, cantitatea e in CXCURBAL
   "SELECT CXSTOCURIID, CXDOCUMENTDATE, CXREFID, COALESCE(CXQTY, CXCURBAL) FROM CXSTOCURI "
   "WHERE ITEMNUM=? AND SITEID=? AND LOCATION=? AND CXDOCUMENTDATE IS NOT NULL "
   "AND (CXQTY IS NOT NULL OR CXREF='INITIAL') AND COALESCE(CXQTY, CXCURBAL) IS NOT NULL "
   "AND UNITCOST IS NOT NULL AND ABS(UNITCOST - ?) < 0.0000001")
  ps_upd = con.prepareStatement(
   "UPDATE INVLIFOFIFOCOST SET COSTDATE=? WHERE REFOBJECT='MATUSETRANS' AND REFOBJECTID=?")
  updated = 0
  try:
   for ret_id, issue_id, item, site, loc in returns:
    if item is None or site is None or loc is None:
     continue
    ps_layer.setLong(1, ret_id)
    rs = ps_layer.executeQuery()
    has_layer = rs.next()
    rs.close()
    if not has_layer:
     continue
    ps_cost.setLong(1, issue_id)
    rs = ps_cost.executeQuery()
    cost = rs.getBigDecimal(1) if rs.next() else None
    rs.close()
    if cost is None:
     service.log_info('*** #1724 COSTDATE: ISSUE %s fara pret in CXSTOCURI ***' % issue_id)
     continue
    ps_rows.setString(1, item.strip())
    ps_rows.setString(2, site.strip())
    ps_rows.setString(3, loc.strip())
    ps_rows.setBigDecimal(4, cost)
    rs = ps_rows.executeQuery()
    rows = []
    while rs.next():
     ref = rs.getLong(3)
     if rs.wasNull():
      ref = None
     rows.append((rs.getLong(1), rs.getTimestamp(2).getTime(), ref,
      int(round(rs.getDouble(4) * 1000000)), ref))
    rs.close()
    found = fifo_layer_date(rows, issue_id)
    if found is None:
     service.log_info('*** #1724 COSTDATE: nu am gasit intrarea pentru ISSUE %s ***' % issue_id)
     continue
    ps_upd.setTimestamp(1, Timestamp(found))
    ps_upd.setLong(2, ret_id)
    updated += ps_upd.executeUpdate()
   con.commit()
   service.log_info('*** #1724 COSTDATE straturi retur actualizate=%s ***' % updated)
  finally:
   for ps in (ps_layer, ps_cost, ps_rows, ps_upd):
    try:
     ps.close()
    except Exception:
     pass
 except Exception as ex:
  service.log_info('*** #1724 align COSTDATE esuat: ' + str(ex))
  if con is not None:
   try:
    con.rollback()
   except Exception:
    pass
 finally:
  if con is not None:
   try:
    db.freeConnection(key)
   except Exception:
    pass
# Ticket #1728 - transfer de deseuri nepericuloase intre subunitati, acelasi site.
# Expeditorul foloseste cazurile standard 2, 3, 7, 8. Creditul este CXCONTSTOC al codului primar 45 (346).
# Nu include regula piese defecte -> deseuri.
def esteTransferDeseuri1728(sursaDeseuri, destDeseuri, sursaDefecte, codTipGestiune):
 if sursaDefecte and destDeseuri:
  return False
 if codTipGestiune != '45':
  return False
 return sursaDeseuri or destDeseuri
# Ticket #1606 - transfer rotativ LABOR -> LABOR intre balante diferite.
# Predator: 8XXTEMP = 8035. Primitor: 8035 = 8XXTEMP.
# Nu intra CASARE, grupa 31 (#1623) si aceeasi balanta.
def prefixLabor1606(control, sep='-'):
 if not control:
  return ''
 parts = control.split(sep)
 if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
  return ''
 return parts[0].strip() + sep + parts[1].strip() + sep + '00000'
def contObInv1606(prefix, cont):
 return prefix + '-' + cont + '-00000-0000-0000-0000-000000'
def eCaz1606(rotativ, balantaSursa, balantaDest, tostoreloc, commodity):
 if not rotativ:
  return False
 if not balantaSursa or not balantaDest or balantaSursa == balantaDest:
  return False
 if tostoreloc and 'CASARE' in tostoreloc:
  return False
 if commodity == '31':
  return False
 return True
def linieRotativa1606(line):
 if not line.isNull('ROTASSETNUM') and line.getString('ROTASSETNUM').strip() != '':
  return True
 itemSet = line.getMboSet('$CX1606ITEM', 'ITEM', 'itemnum=:itemnum')
 itemSet.reset()
 item = itemSet.getMbo(0)
 if item and item.getBoolean('ROTATING'):
  return True
 return False
def aplicaNoteLabor1606(line, locSursa, locDest, acelasiSite):
 prefixS = prefixLabor1606(locSursa.getString('CONTROLACC'), delimitator)
 if not prefixS:
  return
 line.setValue('GLDEBITACCT', contObInv1606(prefixS, '8XXTEMP000'), line.NOACCESSCHECK | line.NOVALIDATION)
 line.setValue('GLCREDITACCT', contObInv1606(prefixS, '8035000000'), line.NOACCESSCHECK | line.NOVALIDATION)
 prefixD = ''
 if locDest:
  prefixD = prefixLabor1606(locDest.getString('CONTROLACC'), delimitator)
 if acelasiSite and prefixD:
  line.setValue('CXDEBITOBINV', contObInv1606(prefixD, '8035000000'), line.NOACCESSCHECK | line.NOVALIDATION)
  line.setValue('CXCREDITOBINV', contObInv1606(prefixD, '8XXTEMP000'), line.NOACCESSCHECK | line.NOVALIDATION)
 else:
  if not line.isNull('CXDEBITOBINV'):
   line.setValueNull('CXDEBITOBINV')
  if not line.isNull('CXCREDITOBINV'):
   line.setValueNull('CXCREDITOBINV')
#####################################
# Running Code
#####################################
dialogId = findDialogId()
app = getAppName().upper()
userInfo = mbo.getUserInfo()
currentDate = MXServer.getMXServer().getDate()
mxServer = MXServer.getMXServer()
delimitator = '-'
service.log_info('CX_INVUSELINE script is running from launch point - ' + str(launchPoint) + ' on app - ' + app + ' with dialog - ' + str(dialogId))
#variabila folosita pt a genera nota contabila corecta in cazul suprascrierii codului tip gestiune cu cel din inventar
codTipGestiuneInventar = '00'
#####################################
# INVUSELINE
#####################################
###########
# Object
###########
#formare componente Organizatie-Functiune-Cost Center la nota contabila - debit si credit
if launchPoint == 'CXINITINVUSELINE':
 # Ticket #1653: la TRANSFER nu valida GL inainte de formarea/completarea conturilor.
 # Pana la fixul definitiv, conturile GL pentru TRANSFER pot fi completate manual.
 if mbo.getString('USETYPE') != 'TRANSFER':
  testGlAccountsHaveValue()
 ##########################################################################################################################################
 ##############    TRANZACTII DE CONSUM  ##################################################################################################
 ###################################################################################################################################33#####
 if mbo.getString('USETYPE') == 'ISSUE':
  #Verifica daca iesirea se face dintr-o gestiune de custodie. Daca da, aplica reguli specifice custodiei
  GestSursa = mbo.getMboSet('$CX_GESTIUNE', 'LOCATIONS', "location=:FROMSTORELOC and orgid=:orgid and siteid=:siteid").getMbo(0)
  if GestSursa:
   if GestSursa.getBoolean('CXCUSTODIE') == 1:
    contDebitComplet = mbo.getString('GLCREDITACCT')
    #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contDebitComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
    contCreditComplet = contDebitComplet
    #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Cod Tip Custodie de pe articol in Planul de Conturi -> Resource Codes
    codCustodie = mbo.getMboSet('$CX_CODCUSTODIE', 'INVENTORY', "itemnum=:itemnum and orgid=:orgid and location=:fromstoreloc").getMbo(0)
    if codCustodie:
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue='"+codCustodie.getString('CXCODTIPGESTIUNE')+"' and orgid=:orgid").getMbo(0)
     if contDebitContabil:
      #nota debit
      contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contDebitContabil.getString('GLDEFAULT'),contDebitComplet])
      #nota credit
      contCreditComplet= service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contDebitContabil.getString('CXCONTSTOC'),contCreditComplet])
     #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
     service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
   elif GestSursa.getBoolean('CXDESEURI') == 1:
    # reguli specifice #1086
    #aplica reguli specifice procesului de reparatie
    contDebitComplet = mbo.getString('GLCREDITACCT')
    #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contDebitComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
    contCreditComplet = contDebitComplet
    #nota debit
    if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
    else:
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    if contStoc:
     contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebitComplet])
    #contDebitComplet = contDebitComplet + '-3460000000'
    #nota credit
    contCreditComplet = contCreditComplet + '-7110000000'
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    #setDebitCreditAccountRec(contDebitComplet, contCreditComplet)
    service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccountRec",[contDebitComplet, contCreditComplet,app,mbo])
   elif GestSursa.getBoolean('CXDESEUPERICULOS') == 1:
    # reguli specifice #1086
    #aplica reguli specifice procesului de reparatie
    contDebitComplet = mbo.getString('GLCREDITACCT')
    #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contDebitComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
    contCreditComplet = contDebitComplet
    #nota debit
    if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
    else:
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    service.log_info('*Sunt aici XXXXXXXXXXXXXXXXXX***')
    if contStoc:
     contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('GLDEFAULT'),contDebitComplet])
     contCreditComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contCreditComplet])
    service.log_info('*Sunt aici XXXXXXXXXXXXXXXXXX***' + str(contDebitComplet))
    service.log_info('*Sunt aici XXXXXXXXXXXXXXXXXX***'+ str(contCreditComplet))
    #contDebitComplet = contDebitComplet + '-3460000000'
    #nota credit
    #contCreditComplet = contCreditComplet + '-7110000000'
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    #am modificat conform mail din 1 Apr 2026 setDebitCreditAccountRecDESEURIPERICULOASE in loc de setDebitCreditAccountRec
    service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccountRecDESEURIPERICULOASE",[contDebitComplet, contCreditComplet,app,mbo])
   elif GestSursa.getBoolean('CXGESTIUNEFINITE') == 1:
    # reguli specifice
    contDebitComplet = mbo.getString('GLCREDITACCT')
    #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contDebitComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
    contCreditComplet = contDebitComplet
    #nota debit
    contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    if contStoc:
     contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebitComplet])
    #nota credit
    contCreditComplet = contCreditComplet + '-3510400000'
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccountRec",[contDebitComplet, contCreditComplet,app,mbo])
   elif GestSursa.getBoolean('CXPIESERECUPERATE') == 1:
    if mbo.getBoolean('CXALIMLOCO') == 1:
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contDebitContabil:
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contCredit = contDebit
      contDebit2Sup = contDebit
      contDebit = contDebit + delimitator + '4810900000'  # intotdeauna 4810900000
      contDeTransformatC = contDebitContabil.getString('CXCONTSTOC')
      contTransformatC = contDeTransformatC.split(delimitator, 3)
      contCredit2Sup = contCredit
      contCredit = contCredit + delimitator + contTransformatC[3]     # ex '3022000000'
     if mbo.getString('SITEID')==mbo.getString('TOSITEID'):
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
     else:
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
      contDebit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit2Sup,app,mbo])+ '-4511900000-00000-0000-0000-0000-000000'
      mbo.setValue('CXDEBITOBINV', contDebit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      contCredit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneC",[contCredit2Sup,app,mbo])+  '-4810900000-00000-0000-0000-0000-000000'
      mbo.setValue('CXCREDITOBINV', contCredit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    else:
     contDebitComplet = mbo.getString('GLCREDITACCT')
     #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
     contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
     contDebitComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
     #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
     contCreditComplet = contDebitComplet
     #nota debit
     contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      #contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",['6028300000',contDebitComplet])
      contCreditComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contCreditComplet])
      #contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebitComplet])
     #nota credit // modificat din 6028300000 in 6028100000 cf ticket 1518
     parts = contCreditComplet.split('-')
     contDebitComplet=contDebitComplet+'-6028100000'
     #contCreditComplet = contCreditComplet + '-3510400000'
     #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
     if len(parts) > 3 and parts[3].startswith('7'):
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccountRec",[contDebitComplet, contCreditComplet,app,mbo])
     else:
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccountRecCXPIESERECUPERATE",[contDebitComplet, contCreditComplet,app,mbo])
   elif GestSursa.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA') == 1:
    # reguli specifice
    contDebitComplet = mbo.getString('GLCREDITACCT')
    #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
    contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
    contDebitComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    #contul de credit initial, cu primele 3 segmente, este egal cu cel de debit
    contCreditComplet = contDebitComplet
    #nota debit
    contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    if contStoc:
     #contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",['6028300000',contDebitComplet])
     contCreditComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contCreditComplet])
     #contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebitComplet])
    #nota credit - modificat in 20 Mai 2026 - conform ticket Bon Maximo 13815
    contDebitComplet=contDebitComplet+'-3510400000'
    #contCreditComplet = contCreditComplet + '-3510400000'
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccountRecAlimPublica",[contDebitComplet, contCreditComplet,app,mbo])
   else:
    codCustodie = mbo.getString('CXCODCUSTODIE')
    if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
     #daca articolul este scos de pe un cod de custodie (ex. motorina din gestiunea revizie in care a fost transferata din depou), aplica reguli specifice
     contDebitComplet = mbo.getString('GLCREDITACCT')
     #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
     contDFaraCentruCost = contDebitComplet.split(delimitator, 2)
     contDebitComplet = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
     contCreditComplet = contDebitComplet
     #adauga la contul de debit de mai sus si componenta Cont Contabil asociat cu Cod Tip Custodie de pe articol in Planul de Conturi -> Resource Codes
     contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     if contDebitContabil:
      #nota debit
      contDebitComplet = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contDebitContabil.getString('GLDEFAULT'),contDebitComplet])
      #nota credit
      contCreditComplet= service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contDebitContabil.getString('CXCONTSTOC'),contCreditComplet])
     #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
     service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebitComplet, contCreditComplet,app,mbo])
    else:
     if mbo.getBoolean('CXALIMLOCO') == 1:
      service.log_info("BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB1")
      contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contDebitContabil:
       #nota debit
       contDebit = mbo.getString('GLCREDITACCT')
       #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
       contCredit = contDebit
       contDebit2Sup = contDebit
       contDebit = contDebit + delimitator + '4810900000'  # intotdeauna 4810900000
       #nota credit
       contDeTransformatC = contDebitContabil.getString('CXCONTSTOC')
       contTransformatC = contDeTransformatC.split(delimitator, 3)
       contCredit2Sup = contCredit
       #- Articolul contabil obtinut in Maximo si transmis in Oracle va fi:48109 = 3022 100 lei      conform #1091
       contCredit = contCredit + delimitator + contTransformatC[3]     # ex '3022000000'
      if mbo.getString('SITEID')==mbo.getString('TOSITEID'):
       service.log_info("BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB2")
       # aceeasi regionala, fara conturi suplimentare  se aplica reguli conform #1091
       #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
      else:
       service.log_info("BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB3")
       service.log_info('*CREDIT CRISTIIIIIIIIII !!***' + str(contCredit))
       service.log_info('*DEBIT CRISTIIIIIIIIII !!***' + str(contDebit))
       #daca se alimenteaza locomotiva din alta regionala cu combustibil se aplica reguli conform #1091
       service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
       # 45119 = 48109 100 lei articol suplimentar care la contul 45119 are functiunea de Ux0y (unde x=indicativul regionalei care preda si y=indicativul regionalei care primeste)
       contDebit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit2Sup,app,mbo])+ '-4511900000-00000-0000-0000-0000-000000'
       mbo.setValue('CXDEBITOBINV', contDebit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
       contCredit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneC",[contCredit2Sup,app,mbo])+  '-4810900000-00000-0000-0000-0000-000000'
       mbo.setValue('CXCREDITOBINV', contCredit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     #########################################
     elif mbo.getBoolean('CXVANZARERECHIZITE') == 1:
      contDebitContabil = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contDebitContabil:
       #nota debit
       contDebit = mbo.getString('GLCREDITACCT')
       #suprascrie centrul de cost cu '00000' pentru ca centrul de cost se aplica doar la Consum(cheltuiala)
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
       contCredit = contDebit
       contDebit2Sup = contDebit
       contDebit = contDebit + delimitator + '3710100000'  # intotdeauna 4810900000
       #nota credit
       contDeTransformatC = contDebitContabil.getString('CXCONTSTOC')
       contTransformatC = contDeTransformatC.split(delimitator, 3)
       contCredit2Sup = contCredit
       #- Articolul contabil obtinut in Maximo si transmis in Oracle va fi:48109 = 3022 100 lei      conform #1091
       contCredit = contCredit + delimitator + contTransformatC[3]     # ex '3022000000'
      #if mbo.getString('SITEID')==mbo.getString('TOSITEID'):
       # aceeasi regionala, fara conturi suplimentare  se aplica reguli conform #1091
       #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       #service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
      #else:
       #daca se alimenteaza locomotiva din alta regionala cu combustibil se aplica reguli conform #1091
       service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
       service.log_info('*Sunt aici contDebit2Sup***' + str(contDebit2Sup))
       service.log_info('*Sunt aici tositeid***' + str(mbo.getString('TOSITEID')[-2:]))
       # 45119 = 48109 100 lei articol suplimentar care la contul 45119 are functiunea de Ux0y (unde x=indicativul regionalei care preda si y=indicativul regionalei care primeste)
       #contDebit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit2Sup,app,mbo])
       service.log_info('*Sunt aici contDebit2Sup***' + str(contDebit2Sup))
       contDebit2Sup=contDebit2Sup+ '-6070900000-00000-0000-0000-0000-000000'
       mbo.setValue('CXDEBITOBINV', contDebit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
       #contCredit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneC",[contCredit2Sup,app,mbo])+  '-3710100000-00000-0000-0000-0000-000000'
       contCredit2Sup =contCredit2Sup+  '-3710100000-00000-0000-0000-0000-000000'
       mbo.setValue('CXCREDITOBINV', contCredit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     #########################################
     else:
      if mbo.getBoolean('CXLACURATAT') == 1:
       #daca se trimit articole la curatat, aplica reguli specifice (35103)
       #la consum marfuri Maximo va completa automat pe credit contul de control al Gestiunii si pe debit Resource code-ul articolului
       contDebit = mbo.getString('GLCREDITACCT')
       contDeTransformat = mbo.getString('GLDEBITACCT')
       if contDeTransformat:
        contDebit = contDebit + '-3510300000'
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
       contCredit = mbo.getString('GLCREDITACCT')
       #Suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat la consum pe contul de cheltuiala
       contCFaraCentruCost = contCredit.split(delimitator, 2)
       contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
       #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
       service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
      else:
       if mbo.getString('COMMODITYGROUP') != '24':
        #daca se consuma din gestiuni de tip Alimentatie publica, aplica reguli speciale
        if GestSursa.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA') != 1:
        #if mbo.getString('FROMSTORELOC') not in ['C0000401']:
         #la consum marfuri Maximo va completa automat pe credit contul de control al Gestiunii si pe debit Resource code-ul articolului
         contDebit = mbo.getString('GLCREDITACCT')
         contDeTransformat = mbo.getString('GLDEBITACCT')
         if contDeTransformat:
          #verifica daca a fost selectat alt cod tip gestiune decat cel implicit la crearea liniei bonului de consum
          if not mbo.isModified("COMMODITYGROUP"):
           contTransformat = contDeTransformat.split(delimitator, 3)
           contDebit = contDebit + '-' + contTransformat[3]
          else:
           #suprascrie contul de CHELTUIALA daca Cod Tip gestiune din inventar != de cel din nomenclator articol
           #pentru gestiunile 'C0526201','C0538001','C0510001'
           # 'C0510001' removed ticket #1041
           if GestSursa.getBoolean('CXGESTIUNEMARFURI') == 1:
           #if mbo.getString('FROMSTORELOC') in ['C0526201','C0538001']:
            #articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
            if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
             contChelt = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
            #else:
             #contChelt = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            if contChelt:
             contDebit = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contChelt.getString('GLDEFAULT'),contDebit])
           else:
            #aducem contul de cheltuiala corespunzator noului cod tip gestiune selectat
            contChelt = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
            if contChelt:
             contDebit = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contChelt.getString('GLDEFAULT'),contDebit])
         else:
          service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
         contCredit = mbo.getString('GLCREDITACCT')
         #Suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat la consum pe contul de cheltuiala
         contCFaraCentruCost = contCredit.split(delimitator, 2)
         contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
         #suprascrie contul de stoc daca Cod Tip gestiune din inventar != de cel din nomenclator articol
         #pentru gestiunile 'C0526201','C0538001','C0510001'
         # 'C0510001' removed ticket #1041
         if GestSursa.getBoolean('CXGESTIUNEMARFURI') == 1:
         #if mbo.getString('FROMSTORELOC') in ['C0526201','C0538001']:
          if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
           contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
          #else:
           #contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
          if contStoc:
           contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
         else:
          contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
          if contStoc:
           contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
         #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
         service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
        else:
         #la consum marfuri Maximo va completa automat pe credit contul de control al Gestiunii si pe debit Resource code-ul articolului.
         #vom inlocui contul de pe debit cu 3510400000
         contDebit = mbo.getString('GLCREDITACCT')
         contDeTransformat = mbo.getString('GLDEBITACCT')
         if contDeTransformat:
          contDebit = contDebit + delimitator + '3510400000'
          service.log_info('* Cont Debit Aliemntatie *' + str(contDebit))
         else:
          service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
         contCredit = mbo.getString('GLCREDITACCT')
         #Suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat la consum pe contul de cheltuiala
         contCFaraCentruCost = contCredit.split(delimitator, 2)
         contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
         #suprascrie contul de stoc daca Cod Tip gestiune din inventar != de cel din nomenclator articol
         #pentru gestiunile 'C0000401','C0000501'
         if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
          contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
         else:
          contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
         if contStoc:
          contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
         #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
         service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
       else:
        #daca se consuma din gestiuni de tip Alimentatie publica, aplica reguli speciale
        if GestSursa.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA') == 1:
        #if mbo.getString('FROMSTORELOC') not in ['C0000401']:
         #la consum obiecte de inventar se va crea o nota contabila suplimentara, 8035 la 8xxTEMP
         contDebit = mbo.getString('GLCREDITACCT')
         contDebit2ObInventar = contDebit
         #suprascrie contul de CHELTUIALA daca Cod Tip gestiune din inventar != de cel din nomenclator articol
         #pentru gestiunile 'C0526201','C0538001','C0510001'
         # 'C0510001' removed ticket #1041
         if GestSursa.getBoolean('CXGESTIUNEMARFURI') == 1:
         #if mbo.getString('FROMSTORELOC') in ['C0526201','C0538001']:
          if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
           contCheltObInv = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
          else:
           contCheltObInv = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
          if contCheltObInv:
           contDebit = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contCheltObInv.getString('GLDEFAULT'),contDebit])
         else:
          contCheltObInv = mbo.getMboSet('$CX_CONTCHELTOBINV', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
          if contCheltObInv:
           contDebit = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contCheltObInv.getString('GLDEFAULT'),contDebit])
           #Actualizeaza si contul de debit pt nota suplimentara creata la consum Obiecte de inventar
           contDebit2ObInventar = contDebit2ObInventar + '-8035000000-00000-0000-0000-0000-000000'
           mbo.setValue('CXDEBITOBINV', contDebit2ObInventar, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
         contCredit = mbo.getString('GLCREDITACCT')
         contCredit2Sup = contCredit
         #Suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat pe contul de cheltuiala care la consum e cel de debit
         contCFaraCentruCost = contCredit.split(delimitator, 2)
         contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
         #suprascrie contul de stoc daca Cod Tip gestiune din inventar != de cel din nomenclator articol
         #pentru gestiunile 'C0526201','C0538001','C0510001'
         # 'C0510001' removed ticket #1041
         if GestSursa.getBoolean('CXGESTIUNEMARFURI') == 1:
         #if mbo.getString('FROMSTORELOC') in ['C0526201','C0538001']:
          if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
           contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
          else:
           contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
          if contStoc:
           contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
           #Actualizeaza si contul de credit pt nota suplimentara creata la consum Obiecte de inventar
           contCredit2Sup = contCredit2Sup + '-8XXTEMP000-00000-0000-0000-0000-000000'
           mbo.setValue('CXCREDITOBINV', contCredit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
         else:
          contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
          if contStoc:
           contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
           #Actualizeaza si contul de credit pt nota suplimentara creata la consum Obiecte de inventar
           contCredit2Sup = contCredit2Sup + '-8XXTEMP000-00000-0000-0000-0000-000000'
           mbo.setValue('CXCREDITOBINV', contCredit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
         #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
         service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
        else:
         #la consum marfuri Maximo va completa automat pe credit contul de control al Gestiunii si pe debit Resource code-ul articolului.
         #vom inlocui contul de pe debit cu 3510400000
         contDebit = mbo.getString('GLCREDITACCT')
         contDeTransformat = mbo.getString('GLDEBITACCT')
         if contDeTransformat:
          contDebit = contDebit + '-' + '-3510400000'
         else:
          service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
         contCredit = mbo.getString('GLCREDITACCT')
         #Suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat la consum pe contul de cheltuiala
         contCFaraCentruCost = contCredit.split(delimitator, 2)
         contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
         #suprascrie contul de stoc daca Cod Tip gestiune din inventar != de cel din nomenclator articol
         #pentru gestiunile 'C0526201','C0538001','C0510001'
         if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
          contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
         else:
          contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
         if contStoc:
          contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
         #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
         service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
 ##############    TRANZACTII DE TRANSFER  #############################
 elif mbo.getString('USETYPE') == 'TRANSFER':
  service.log_info("ANDREA x2")
  #formare nota contabila la transfer in cadrul aceleeasi regionale
  if mbo.getString('SITEID') == mbo.getString("TOSITEID"):
   #compara balantele celor doua gestiuni destinatie si sursa pt a determina regula de aplicat
   balGestSursa = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
   if balGestSursa:
    balantaSursa = balGestSursa.getString('CXBALGESTIUNE')
    balSursaDefecte = balGestSursa.getBoolean('CXDEFECTE')
    gestSursaDeseuri = balGestSursa.getBoolean('CXDESEURI')
    tipLocSursa = balGestSursa.getString('TYPE')
    gestSursaCustodieLaTerti = balGestSursa.getBoolean('CXCUSTODIETERTI')
    gestSursaCustodieDeLaTerti = balGestSursa.getBoolean('CXCUSTODIE')
    gestSursaGestiuneMarfuri = balGestSursa.getBoolean('CXGESTIUNEMARFURI')
    gestSursaGestiuneProdFinite = balGestSursa.getBoolean('CXGESTIUNEFINITE')
    gestSursaCustodieLasataTerti = balGestSursa.getBoolean('CXCUSTODIELASATATERTI')
    gestSursaAlimentatiePublica = balGestSursa.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA')
    gestSursaSpeciala = gestSursaCustodieLaTerti == 1 or gestSursaCustodieDeLaTerti == 1 or gestSursaGestiuneMarfuri == 1 or gestSursaGestiuneProdFinite == 1 or gestSursaCustodieLasataTerti == 1 or gestSursaAlimentatiePublica == 1
    functiuneSursa = balGestSursa.getString('CONTROLACC')
    functiuneSursa=functiuneSursa.split('-')[1]
   balGestDestinatie = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
   if balGestDestinatie:
    balantaDest = balGestDestinatie.getString('CXBALGESTIUNE')
    balDestDeseuri = balGestDestinatie.getBoolean('CXDESEURI')
    gestDestCustodieLaTerti = balGestDestinatie.getBoolean('CXCUSTODIETERTI')
    gestDestCustodieDeLaTerti = balGestDestinatie.getBoolean('CXCUSTODIE')
    gestDestGestiuneMarfuri = balGestDestinatie.getBoolean('CXGESTIUNEMARFURI')
    tipLocDest = balGestDestinatie.getString('TYPE')
    gestDestGestiuneProdFinite=balGestDestinatie.getBoolean('CXGESTIUNEFINITE')
    gestDestCustodieLasataTerti = balGestDestinatie.getBoolean('CXCUSTODIELASATATERTI')
    gestDestAlimentatiePublica = balGestSursa.getBoolean('CXGESTIUNEALIMENTATIEPUBLICA')
    functiuneDestinatie = balGestDestinatie.getString('CONTROLACC')
    if not functiuneDestinatie or "-" not in functiuneDestinatie:
     service.error("CXCONTCONTROLGL", "CXCONTCONTROLGL")
    functiuneDestinatie=functiuneDestinatie.split('-')[1]
   #verifica intai daca tranzactia este o predare in folosinta a unui obiect de inventar dintr-o magazie. Daca da, aplica reguli specifice
   ####################### TRANSFER IN FOLOSINTA OBIECTE DE INVENTAR #####################################################################
   if tipLocSursa == 'STOREROOM' and tipLocDest == 'LABOR':
    #este un transfer in folosinta din magazie in locatie folosinta (tip LABOR). Nota contabila va fi produsa cu reguli specifice
    #transferul dintr-o locatie tip Folosinta in alta locatie tip Folosinta (LABOR) nu produce nota contabila
    #la consum obiecte de inventar se va crea o nota contabila suplimentara, 8035 la 8xxTEMP
    contDebit = mbo.getString('GLCREDITACCT')
    contDebit2ObInventar = contDebit
    contCheltObInv = mbo.getMboSet('$CX_CONTCHELTOBINV', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    if contCheltObInv:
     contDebit = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contCheltObInv.getString('GLDEFAULT'),contDebit])
     #Actualizeaza si contul de debit pt nota suplimentara creata la consum Obiecte de inventar andreea adaugat cf tcicket 1518 contXDebit in loc de contDebit2ObInventar
     contXDebit = contDebit2ObInventar.split(delimitator, 2)
     contXDebit = contXDebit[0] + delimitator + contXDebit[1] + '-00000'
     #contXDebit = contDebit2ObInventar.split(delimitator, 2)
     #contXDebit = contDebit2ObInventar[0]+delimitator+contDebit2ObInventar[1]+'-00000'
     contDebit2ObInventar = contXDebit + '-8035000000-00000-0000-0000-0000-000000'
     mbo.setValue('CXDEBITOBINV', contDebit2ObInventar, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    contCredit = mbo.getString('GLCREDITACCT')
    contCredit2Sup = contCredit
    #Suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat pe contul de cheltuiala care la consum e cel de debit
    contCFaraCentruCost = contCredit.split(delimitator, 2)
    contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
    contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
    if contStoc:
     contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
     #Actualizeaza si contul de credit pt nota suplimentara creata la consum Obiecte de inventar cf ticket 1519    andreea inlocuit contCredit2Sup cu contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
     contCredit2Sup = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000' + '-8XXTEMP000-00000-0000-0000-0000-000000'
     mbo.setValue('CXCREDITOBINV', contCredit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
    service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
   elif tipLocSursa == 'STOREROOM' and tipLocDest == 'STOREROOM':
    service.log_info('*** STOREROOM este la fel xxxxxxxxxxxxxxxxxxxxxxxxxxxx ***')
    # #1728 - acelasi site. Conturile raman cele de mai jos; logul marcheaza transferul de deseuri cod 45.
    if esteTransferDeseuri1728(gestSursaDeseuri == 1, balDestDeseuri == 1, balSursaDefecte == 1, mbo.getString('COMMODITYGROUP')):
     service.log_info('*** #1728 transfer deseuri ' + mbo.getString('FROMSTORELOC') + ' -> ' + mbo.getString('TOSTORELOC') + ' cod 45 ***')
    if balantaSursa != balantaDest:
     service.log_info('*** Balante diferite xxxxxxxxxxxxxxxxxxxxxxxxxxxx ***')
     if  functiuneSursa in  ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']  :
      service.log_info('*** functiuneDestinatie not in &&  functiuneSursa in xxxxxxxxxxxxxxxxxxxxxxxxxxxx ***')
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contDebit=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneC",[contDebit,app,mbo])+ '-4810900000'
      contCredit = mbo.getString('GLCREDITACCT')
      contCFaraCentruCost = contCredit.split(delimitator, 2)
      contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
      if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
      if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
      else:
       service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
     elif functiuneSursa not in  ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']  :
      service.log_info('*** functiuneDestinatie not in &&  functiuneSursa in xxxxxxxxxxxxxxxxxxxxxxxxxxxx ***')
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contDebit = contDebit + '-4810900000'
      contCredit = mbo.getString('GLCREDITACCT')
      contCFaraCentruCost = contCredit.split(delimitator, 2)
      contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
      if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
      if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
      else:
       service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
     elif functiuneSursa not in  ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie  in ['B001','B101','B200','B300','B401','B500','B600','B700','A800']  :
      service.log_info('*** functiuneDestinatie not in &&  functiuneSursa in xxxxxxxxxxxxxxxxxxxxxxxxxxxx ***')
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contDebit = contDebit + '-4810900000'
      contCredit = mbo.getString('GLCREDITACCT')
      contCFaraCentruCost = contCredit.split(delimitator, 2)
      contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
      if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
      if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
      else:
       service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
     elif gestSursaGestiuneProdFinite ==1 or gestSursaCustodieLasataTerti==1:
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contDebit = contDebit + '-3510400000'
      contCredit = mbo.getString('GLCREDITACCT')
      contCFaraCentruCost = contCredit.split(delimitator, 2)
      contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
      if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
      if contStoc:
       contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
      else:
       service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
     else:
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contDebit = contDebit + '-4810900000'
      contCredit = mbo.getString('GLCREDITACCT')
      contCFaraCentruCost = contCredit.split(delimitator, 2)
      contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
      service.log_info('*** Transfer same site storeroom to storeroom non matching Bal Gestiune ***')
      #suprascrie contul de stoc daca Cod Tip gestiune din inventar != de cel din nomenclator articol
      #pentru gestiunile 'C0000401','C0000501','C0526201','C0538001','C0510001'
      #if mbo.getString('FROMSTORELOC') in ['C0000401','C0000501','C0526201','C0538001','C0510001']:
      if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
      if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
      else:
       service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
    else:
     if functiuneDestinatie not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneSursa not in  ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
      service.log_info('*** functiuneDestinatie not in &&  functiuneSursa in xxxxxxxxxxxxxxxxxxxxxxxxxxxx ***')
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contDebit = contDebit + '-3510400000'
      contCredit = mbo.getString('GLCREDITACCT')
      contCFaraCentruCost = contCredit.split(delimitator, 2)
      contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
      if gestSursaSpeciala and mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
      if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
      else:
       service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
     elif balSursaDefecte == 1 and balDestDeseuri == 1:
      #piese defecte -> deseuri. #1728 nu intra aici: acela este transferul de deseuri cod 45, pe cazurile 2/3/7/8.
      #daca transferul se face din gestiunea Piese defecte in gestiunea Deseuri, aplica reguli specifice
      #suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat pe contul de cheltuiala care la consum e cel de debit
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contCredit = contDebit2 = contCredit2 = contDebit
      #nota 1 debit
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contStoc:
       contDebit = service.invokeScript("CXINVUSELINE_HELP","returnDebit",[contStoc.getString('CXCONTSTOC'),contDebit])
       contCredit2 = contDebit + '-00000-0000-0000-0000-000000'
       #nota 2 debit
       contDeTransformat2 = contStoc.getString('GLDEFAULT')
       contTransformat2 = contDeTransformat2.split(delimitator, 3)
       contDebit2 = contDebit2+'-'+ contTransformat2[3] + '-00000-0000-0000-0000-000000'
      #nota 1 credit
      contCredit = contCredit + '-3510200000'
      #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
      #actualizeaza nota 2 debit
      mbo.setValue('CXDEBITOBINV', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      #actualizeaza nota 2 credit
      mbo.setValue('CXCREDITOBINV', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     else:
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contDebit = contDebit + '-3510400000'
      contCredit = mbo.getString('GLCREDITACCT')
      contCFaraCentruCost = contCredit.split(delimitator, 2)
      contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
      if gestSursaSpeciala and mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
       #service.log_info("IS NOT NONEEEE")
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
       contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contStoc:
       contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
       service.log_info("6")
      else:
       service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
   elif tipLocSursa == 'LABOR' and tipLocDest == 'LABOR':
    # Transfer LABOR -> LABOR / CASARE
    if 'CASARE' in mbo.getString('TOSTORELOC'):
     contDebit = contCredit = balGestDestinatie.getString('CONTROLACC')
     contDebit = contDebit + '-8XXTEMP000-00000-0000-0000-0000-000000'
     contCredit = contCredit + '-8035000000-00000-0000-0000-0000-000000'
     mbo.setValue('GLDEBITACCT', contDebit, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     mbo.setValue('GLCREDITACCT', contCredit, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     # CASARE nu foloseste nota suplimentara pentru destinatar
     if not mbo.isNull('CXDEBITOBINV'):
      mbo.setValueNull('CXDEBITOBINV')
     if not mbo.isNull('CXCREDITOBINV'):
      mbo.setValueNull('CXCREDITOBINV')
    elif mbo.getString('COMMODITYGROUP') == '31' and balantaSursa != balantaDest:
     # Ticket #1623 - cazarmament LABOR -> LABOR intre balante diferite
     # Expeditor: 8XXTEMP = 8035
     contDebit = balGestSursa.getString('CONTROLACC') + '-8XXTEMP000-00000-0000-0000-0000-000000'
     contCredit = balGestSursa.getString('CONTROLACC') + '-8035000000-00000-0000-0000-0000-000000'
     mbo.setValue('GLDEBITACCT', contDebit, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     mbo.setValue('GLCREDITACCT', contCredit, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     # Destinatar: 8035 = 8XXTEMP
     contDebitDest = balGestDestinatie.getString('CONTROLACC') + '-8035000000-00000-0000-0000-0000-000000'
     contCreditDest = balGestDestinatie.getString('CONTROLACC') + '-8XXTEMP000-00000-0000-0000-0000-000000'
     mbo.setValue('CXDEBITOBINV', contDebitDest, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     mbo.setValue('CXCREDITOBINV', contCreditDest, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    elif eCaz1606(linieRotativa1606(mbo), balantaSursa, balantaDest, mbo.getString('TOSTORELOC'), mbo.getString('COMMODITYGROUP')):
     # #1606 - acelasi site, alta balanta: ambele note pe linie
     aplicaNoteLabor1606(mbo, balGestSursa, balGestDestinatie, True)
    else:
     # Comportamentul existent: LABOR -> LABOR non-CASARE nu produce nota contabila
     if not mbo.isNull('GLDEBITACCT'):
      mbo.setValueNull('GLDEBITACCT')
     if not mbo.isNull('GLCREDITACCT'):
      mbo.setValueNull('GLCREDITACCT')
     if not mbo.isNull('CXDEBITOBINV'):
      mbo.setValueNull('CXDEBITOBINV')
     if not mbo.isNull('CXCREDITOBINV'):
      mbo.setValueNull('CXCREDITOBINV')
  else:
   #compara balantele celor doua gestiuni destinatie si sursa pt a determina regula de aplicat
   balGestSursa = mbo.getMboSet('$CX_GESTSURSA', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid and siteid=:siteid").getMbo(0)
   if balGestSursa:
    balantaSursa = balGestSursa.getString('CXBALGESTIUNE')
    #balSursaDefecte = balGestSursa.getBoolean('CXDEFECTE')
    tipLocSursa = balGestSursa.getString('TYPE')
    functiuneSursa = balGestSursa.getString('CONTROLACC')
    functiuneSursa=functiuneSursa.split('-')[1]
   balGestDestinatie = mbo.getMboSet('$CX_GESTDEST', 'LOCATIONS', "location=:tostoreloc and orgid=:orgid and siteid=:tositeid").getMbo(0)
   if balGestDestinatie:
    balantaDest = balGestDestinatie.getString('CXBALGESTIUNE')
    #balDestDeseuri = balGestDestinatie.getBoolean('CXDESEURI')
    tipLocDest = balGestDestinatie.getString('TYPE')
    functiuneDestinatie = balGestDestinatie.getString('CONTROLACC')
    functiuneDestinatie=functiuneDestinatie.split('-')[1]
   #verifica intai daca tranzactia este o predare in folosinta a unui obiect de inventar dintr-o magazie. Daca da, aplica reguli specifice
   ####################### TRANSFER IN FOLOSINTA OBIECTE DE INVENTAR #####################################################################
   if tipLocSursa == 'STOREROOM' and tipLocDest == 'LABOR':
    #este un transfer in folosinta INTRE REGIONALE din magazie in locatie folosinta (tip LABOR). Nota contabila va fi produsa cu reguli specifice
    #transferul dintr-o locatie tip Folosinta in alta locatie tip Folosinta (LABOR) nu produce nota contabila
    contDebit = mbo.getString('GLCREDITACCT')
    contDFaraCentruCost = contDebit.split(delimitator, 2)
    contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
    contCredit = contDebit
    contDebit = contDebit + '-8XXTEMP000-00000-0000-0000-0000-000000'
    mbo.setValue('GLDEBITACCT', contDebit, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    contCredit = contCredit+ '-8035000000-00000-0000-0000-0000-000000'
    mbo.setValue('GLCREDITACCT', contCredit, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   elif tipLocSursa == 'LABOR' and tipLocDest == 'LABOR' and mbo.getString('COMMODITYGROUP') == '31':
    # Ticket #1623 - LABOR -> LABOR intre site-uri diferite
    # Pe documentul sursa se genereaza doar conturile expeditorului
    contS=balGestSursa.getString('CONTROLACC')
    mbo.setValue('GLDEBITACCT',contS+'-8XXTEMP000-00000-0000-0000-0000-000000',mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    mbo.setValue('GLCREDITACCT',contS+'-8035000000-00000-0000-0000-0000-000000',mbo.NOACCESSCHECK | mbo.NOVALIDATION)
    # Conturile destinatarului se genereaza separat la receptie
    if not mbo.isNull('CXDEBITOBINV'):
     mbo.setValueNull('CXDEBITOBINV')
    if not mbo.isNull('CXCREDITOBINV'):
     mbo.setValueNull('CXCREDITOBINV')
   elif tipLocSursa == 'LABOR' and tipLocDest == 'LABOR' and eCaz1606(linieRotativa1606(mbo), balantaSursa, balantaDest, mbo.getString('TOSTORELOC'), mbo.getString('COMMODITYGROUP')):
    # #1606 - site-uri diferite: pe documentul sursa doar nota predatorului.
    # Nota primitorului se face la receptie, nu pe INVUSELINE.
    aplicaNoteLabor1606(mbo, balGestSursa, balGestDestinatie, False)
   elif tipLocSursa == 'STOREROOM' and tipLocDest == 'STOREROOM':
    # c10 nu mai este folosit.
    if mbo.getString('SITEID') not in ['C00','C10']:
     if balantaSursa != balantaDest:
      if functiuneSursa in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie not in  ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
       contDebit = mbo.getString('GLCREDITACCT')
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
       contDebit=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit,app,mbo])+ '-4511900000'
       contCredit = mbo.getString('GLCREDITACCT')
       contCFaraCentruCost = contCredit.split(delimitator, 2)
       contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
       if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
       else:
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
       service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
      elif functiuneSursa in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie  in  ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
       contDebit = mbo.getString('GLCREDITACCT')
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
       contDebit=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit,app,mbo])+ '-4511900000'
       contCredit = mbo.getString('GLCREDITACCT')
       contCFaraCentruCost = contCredit.split(delimitator, 2)
       contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
       if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
       else:
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
       service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
      elif functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie  in  ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
       contDebit = mbo.getString('GLCREDITACCT')
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
       contDebit2Sup = contDebit
       contCredit2Sup = contDebit
       #contDebit=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit,app,mbo])+ '-4810900000'
       contCredit = mbo.getString('GLCREDITACCT')
       contCFaraCentruCost = contCredit.split(delimitator, 2)
       contDebit=contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'+ '-4810900000'
       contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
       if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
       else:
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
       service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
       contDebit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit2Sup,app,mbo])+ '-4511900000-00000-0000-0000-0000-000000'
       mbo.setValue('CXDEBITOBINV', contDebit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
       contCredit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneC",[contCredit2Sup,app,mbo])+  '-4810900000-00000-0000-0000-0000-000000'
       mbo.setValue('CXCREDITOBINV', contCredit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      elif functiuneSursa not in ['B001','B101','B200','B300','B401','B500','B600','B700','A800'] and functiuneDestinatie  not in  ['B001','B101','B200','B300','B401','B500','B600','B700','A800']:
       contDebit = mbo.getString('GLCREDITACCT')
       contDFaraCentruCost = contDebit.split(delimitator, 2)
       contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
       contDebit2Sup = contDebit
       contCredit2Sup = contDebit
       #contDebit=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit,app,mbo])+ '-4810900000'
       contCredit = mbo.getString('GLCREDITACCT')
       contCFaraCentruCost = contCredit.split(delimitator, 2)
       contDebit=contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'+ '-4810900000'
       contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
       if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
       else:
         contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
       if contStoc:
        contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
       else:
        service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
       service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
       contDebit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit2Sup,app,mbo])+ '-4511900000-00000-0000-0000-0000-000000'
       mbo.setValue('CXDEBITOBINV', contDebit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
       contCredit2Sup=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneC",[contCredit2Sup,app,mbo])+  '-4810900000-00000-0000-0000-0000-000000'
       mbo.setValue('CXCREDITOBINV', contCredit2Sup, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     else:
      #transfer catre alta regionala -> va trebui creata o nota suplimentara
      #suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat pe contul de cheltuiala care la consum e cel de debit
      contDebit = mbo.getString('GLCREDITACCT')
      contDFaraCentruCost = contDebit.split(delimitator, 2)
      contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
      contDebit2 = contDebit
      contDebit = contDebit + '-4810900000'
      #Actualizeaza si contul de debit pt nota suplimentara creata la transfer in alta regionala
      contDebit2=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit2,app,mbo])+ '-4511900000-00000-0000-0000-0000-000000'
      mbo.setValue('CXDEBITOBINV', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      contCredit = mbo.getString('GLCREDITACCT')
      contCFaraCentruCost = contCredit.split(delimitator, 2)
      contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
      #Actualizeaza si contul de credit pt nota suplimentara creata la transfer in alta regionala
      contCredit2 = contCredit
      #Suprascrie functiunea notei de credit 481 cu cea de central definita in domeniul CXBALANTE
      contCredit2=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneC",[contCredit2,app,mbo])+  '-4810900000-00000-0000-0000-0000-000000'
      mbo.setValue('CXCREDITOBINV', contCredit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
      #suprascrie contul de stoc daca Cod Tip gestiune din inventar != de cel din nomenclator articol
      if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
        contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
      else:
        contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
      if contStoc:
       contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
      else:
       service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
      service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
    else:
     #transfer din regionala sursa va crea o singura nota la iesire stoc, prin 451
     #suprascrie centrul de cost cu '00000' pentru ca nu se aplica decat pe contul de cheltuiala care la consum e cel de debit
     contDebit = mbo.getString('GLCREDITACCT')
     contDFaraCentruCost = contDebit.split(delimitator, 2)
     contDebit = contDFaraCentruCost[0]+delimitator+contDFaraCentruCost[1]+'-00000'
     #Actualizeaza si contul de debit pt nota suplimentara creata la transfer in alta regionala
     contDebit=service.invokeScript("CXINVUSELINE_HELP","setFunctiuneU",[contDebit,app,mbo])+ '-4511900000'
     #mbo.setValue('CXDEBITOBINV', contDebit2, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
     contCredit = mbo.getString('GLCREDITACCT')
     contCFaraCentruCost = contCredit.split(delimitator, 2)
     contCredit = contCFaraCentruCost[0]+delimitator+contCFaraCentruCost[1]+'-00000'
     articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
     if mbo.getString("CXCODCUSTODIE") is not None and mbo.getString("CXCODCUSTODIE").strip() != "":
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:cxcodcustodie and orgid=:orgid").getMbo(0)
     else:
      contStoc = mbo.getMboSet('$CX_CONTDEBIT', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
     if contStoc:
      contCredit = service.invokeScript("CXINVUSELINE_HELP","returnCredit",[contStoc.getString('CXCONTSTOC'),contCredit])
     else:
      service.error("CXINVUSAGE", "CXCodTipGestiune", [mbo.getString('ITEMNUM')])
     #adauga valori implicite pentru inca 5 componente ale conturilor pentru a forma nota contabila de trimis catre Oracle
     service.invokeScript("CXINVUSELINE_HELP","setDebitCreditAccount",[contDebit, contCredit,app,mbo])
 ##############    TRANZACTII DE RETUR  ###################################################################################################
 elif mbo.getString('USETYPE') == 'RETURN':
  #in cazul obiectelor de inventar pe 24, actualizeaza nota contabila suplimentara
  if mbo.getString('COMMODITYGROUP') == '24':
   contDeTransformat = mbo.getString('GLCREDITACCT')
   contTransformat = contDeTransformat.split(delimitator, 3)
   contDebitSuplimentar = contTransformat[0] + delimitator + contTransformat[1] + delimitator + contTransformat[2] + '-8035000000-00000-0000-0000-0000-000000'
   contCreditSuplimentar = contTransformat[0] + delimitator + contTransformat[1] + delimitator + contTransformat[2] + '-8XXTEMP000-00000-0000-0000-0000-000000'
   mbo.setValue('CXDEBITOBINV', contDebitSuplimentar, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   mbo.setValue('CXCREDITOBINV', contCreditSuplimentar, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 # Ticket #1724 - dupa regulile de consum, copiem activitatea si analiza specifica
 applyIssueDebitActivitate1724(mbo)
 applyIssueSegmenteAntet(mbo)
 #actualizeaza Actualdate de pe liniile bonului cu data introdusa de utilizator pentru bonul de consum
 dataBon = mbo.getOwner().getDate('CXDATABON')
 mbo.setValue('ACTUALDATE', dataBon, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
 ########## Actualizeaza total linii la nivel de header (INVUSE) ############################################################################
 app = mbo.getThisMboSet().getParentApp()
 if app == 'CXINVUSAGE2':
  totalcost = 0
  invuselineSet = mbo.getOwner().getMboSet("INVUSELINE")
  invuseline = invuselineSet.moveFirst()
  while (invuseline):
   totalcost = totalcost + invuseline.getDouble("LINECOST")
   invuseline = invuselineSet.moveNext()
  mbo.getOwner().setValue('CXTOTALCOST', totalcost)
if launchPoint == 'CXUPDATEINVUSELINE':
 #suprascrie contul de debit cu valoarea initiala in cazul in care a fost selectat un Mijloc fix sau Locatie pt consum,
 #Maximo actualizeaza implicit valoarea contului de Debit cu cea asociata pe Asset sau Location atunci cand un Asset/Location e selectat pe bon
 if mbo.getString('GLDEBITACCT').startswith('???-????-?????'):
  if mbo.getString('ASSETNUM') or mbo.getString('LOCATION'):
   contControlGestiune = mbo.getMboSet('$CX_CONTCONTROL', 'LOCATIONS', "location=:fromstoreloc and orgid=:orgid").getMbo(0)
   if contControlGestiune:
    contDebit = contControlGestiune.getString('CONTROLACC')
    # CONTROLACC poate avea deja comp. 5 si 6; la rebuild folosim doar org, functiune, centru de cost
    contDebit3 = contDebit.split(delimitator)
    if len(contDebit3) > 3:
     contDebit = contDebit3[0] + delimitator + contDebit3[1] + delimitator + contDebit3[2]
   #aducem contul de cheltuiala pt contul de debit format mai sus
   contCheltObInv = mbo.getMboSet('$CX_CONTCHELTOBINV', 'ACCOUNTDEFAULTS', "groupvalue=:commoditygroup and orgid=:orgid").getMbo(0)
   if contCheltObInv:
    contDeTransformat = contCheltObInv.getString('GLDEFAULT')
    contTransformat = contDeTransformat.split(delimitator, 3)
   contDebitFinal = contDebit + delimitator + contTransformat[3] + '-00000-0000-0000-0000-000000'
   mbo.setValue('GLDEBITACCT', contDebitFinal, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   applyIssueDebitActivitate1724(mbo)
  applyIssueSegmenteAntet(mbo)
 ########## Actualizeaza total linii la nivel de header (INVUSE) ################
 app = mbo.getThisMboSet().getParentApp()
 if app == 'CXINVUSAGE2':
  nrlinii = 0
  totalcost = 0
  invuselineSet = mbo.getOwner().getMboSet("INVUSELINE")
  invuseline = invuselineSet.moveFirst()
  while (invuseline):
   if invuseline.toBeDeleted() == False:
    nrlinii = nrlinii + 1
    totalcost = totalcost + invuseline.getDouble("LINECOST")
   invuseline = invuselineSet.moveNext()
  if nrlinii > 0:
   mbo.getOwner().setValue('CXTOTALCOST', totalcost)
  else:
   mbo.getOwner().setValueNull('CXTOTALCOST')
if launchPoint == 'CXINVUSELINE_INIT':
 app = mbo.getThisMboSet().getParentApp()
 if app == 'CXINVUSAGE2':
  setRequiredFields()
if launchPoint == 'CXINVUSELITM':
 app = mbo.getThisMboSet().getParentApp()
 if app == 'CXINVUSAGE2':
  setRequiredFields()
#verifica daca au fost selectate Centru de Cost si Activitate pe liniile de consum inainte de a marca bonul ca finalizat
if launchPoint == 'CXSTATUS':
 #Verifica daca iesirea se face dintr-o locatie de folosinta. Daca da, inseamna ca este o casare si nu trebuie selectat centrul de cost
 GestSursa = mbo.getMboSet('$CX_GESTIUNE', 'LOCATIONS', "location=:FROMSTORELOC and orgid=:orgid and siteid=:siteid").getMbo(0)
 if GestSursa:
  # no validation la consum din gestiune deseuri periculoase /nepericuloase
  if GestSursa.getBoolean('CXDESEUPERICULOS') == 0 and GestSursa.getBoolean('CXDESEURI') == 0:
   if GestSursa.getString('TYPE') != 'LABOR' and mbo.getString('STATUS') == 'COMPLETE':
    #if mbo.getString('USETYPE') in ['ISSUE','MIXED']:
    mboValue = mbo.getMboValue('STATUS')
    prevValue = mboValue.getPreviousValue().asString()
    liniiBonConsum = mbo.getMboSet('INVUSELINE')
    linieBon = liniiBonConsum.moveFirst()
    while linieBon:
     if linieBon.getString('USETYPE') == 'ISSUE' and linieBon.getBoolean('CXALIMLOCO') == 0 and linieBon.getBoolean('CXVANZARERECHIZITE')==0:
      GestSursa = linieBon.getMboSet('$CX_GESTIUNE', 'LOCATIONS', "location='"+linieBon.getString('FROMSTORELOC')+"' and orgid='SNTFC' and siteid='"+linieBon.getString('SITEID')+"' and cxcustodie=0 and cxdefecte =0").getMbo(0)
      if GestSursa:
       contCheltuieli = linieBon.getString('GLDEBITACCT')
       contDeVerificat = contCheltuieli.split(delimitator, 5)
       # verifica daca contul de cheltuieli are centrul de cost si activitate pentru conturile de clasa 6 si anume segmentul 4
       # get first character from contDeVerificat 4th segment.
       if len(contDeVerificat) > 4 and contDeVerificat[4][0] == '6':
        service.error("CXINVUSAGE", "CXCentruCostActivitate", [str(linieBon.getInt('INVUSELINENUM'))])
       #service.log_info('*** Cont Debit Bon de consum ***' + contDeVerificat[2] + '...'+contDeVerificat[4] + '...' + linieBon.getString('CXCODCUSTODIE'))
       #if (contDeVerificat[2] == '00000' or contDeVerificat[4] == '00000') and (linieBon.isNull('CXCODCUSTODIE') and (linieBon.getString('FROMSTORELOC') not in ['C0000401'])):
        #service.error("CXINVUSAGE", "CXCentruCostActivitate", [str(linieBon.getInt('INVUSELINENUM'))])
     elif linieBon.getString('USETYPE') == 'ISSUE' and linieBon.getBoolean('CXALIMLOCO') == 0 and  linieBon.getBoolean('CXVANZARERECHIZITE') ==1:
      service.log_info('*** INTRAAAAA AAAAA ***')
      GestSursa = linieBon.getMboSet('$CX_GESTIUNE', 'LOCATIONS', "location='"+linieBon.getString('FROMSTORELOC')+"' and orgid='SNTFC' and siteid='"+linieBon.getString('SITEID')+"' and cxcustodie=0 and cxdefecte =0").getMbo(0)
      if GestSursa:
       contCheltuieli = linieBon.getString('CXDEBITOBINV')
       contDeVerificat = contCheltuieli.split(delimitator, 5)
       service.log_info('*** contCheltuieli ***' + str(contCheltuieli))
       service.log_info('*** contDeVerificat ***' + str(contDeVerificat))
       # verifica daca contul de cheltuieli are centrul de cost si activitate pentru conturile de clasa 6 si anume segmentul 4
       # get first character from contDeVerificat 4th segment.
       if len(contDeVerificat) > 4 and contDeVerificat[4][0] == '6':
        service.error("CXINVUSAGE", "CXCentruCostActivitate", [str(linieBon.getInt('INVUSELINENUM'))])
       #service.log_info('*** Cont Debit Bon de consum ***' + contDeVerificat[2] + '...'+contDeVerificat[4] + '...' + linieBon.getString('CXCODCUSTODIE'))
       if (contDeVerificat[2] == '00000' or contDeVerificat[4] == '00000') and (linieBon.isNull('CXCODCUSTODIE') and (linieBon.getString('FROMSTORELOC') not in ['C0000401'])):
        service.error("CXINVUSAGE", "CXCentruCostActivitate", [str(linieBon.getInt('INVUSELINENUM'))])
     elif linieBon.getString('USETYPE') == 'TRANSFER':
      # Ticket #1623: pentru cazarmament (cod tip gestiune 31) nu valida
      # centrul de cost/activitatea la finalizarea transferului.
      if linieBon.getString('COMMODITYGROUP') != '31':
       contCheltuieli = linieBon.getString('GLDEBITACCT')
       contDeVerificat = contCheltuieli.split(delimitator, 5)
       if len(contDeVerificat) > 4 and contDeVerificat[4][0] == '6':
        service.error("CXINVUSAGE", "CXCentruCostActivitate", [str(linieBon.getInt('INVUSELINENUM'))])
      if prevValue != 'SHIPPED':
       GestDest = linieBon.getMboSet('$CX_GESTIUNE', 'LOCATIONS', "location='"+linieBon.getString('TOSTORELOC')+"' and orgid='SNTFC' and siteid='"+linieBon.getString('TOSITEID')+"' and cxcustodie=0 and cxdefecte =0").getMbo(0)
       if GestDest:
        if GestDest.getString('TYPE') != 'LABOR':
         service.error("CXINVUSAGE", "CXTransferShipped")
     linieBon = liniiBonConsum.moveNext()
    liniiBonConsum.close()
#set usage type to TRANSFER if FROMSTORELOC type = LABOR
if launchPoint == 'FROMSTORELOC':
 #Verifica daca transferul se face dintr-o locatie de folosinta. Daca da, tipul tranzactiei va fi setat implicit TRANSFER
 GestSursa = mbo.getMboSet('$CX_GESTIUNE', 'LOCATIONS', "location=:FROMSTORELOC and orgid=:orgid and siteid=:siteid").getMbo(0)
 if GestSursa:
  if GestSursa.getString('TYPE') == 'LABOR':
   mbo.setValue('USETYPE','TRANSFER', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
   mbo.setFieldFlag("USETYPE", MboConstants.READONLY, True)
if launchPoint == 'CXINVUSELINEUSETYPE' :
 invuse = mbo.getOwner()
 service.log_info("*** "+ mbo.getString('USETYPE') + " ****")
 service.log_info("*** "+ invuse.getString("CXTOSTORELOC") + " ****")
 if mbo.getString('USETYPE') =='TRANSFER':
  service.log_info("*** INTRA:  "+ invuse.getString("CXTOSITEID") + " ****")
  mbo.setValue('TOSITEID', invuse.getString("CXTOSITEID"), mbo.NOACCESSCHECK)
  mbo.setValue('TOSTORELOC', invuse.getString("CXTOSTORELOC"), mbo.NOACCESSCHECK )
  mbo.setValue('ISSUETO', invuse.getString("CXISSUETO"), mbo.NOACCESSCHECK)
  mbo.setValue('CXISSUEFROM', invuse.getString("CXISSUEFROM"),  mbo.NOACCESSCHECK | mbo.NOVALIDATION)

 # Tichet #1745 - mijloc fix implicit din antet, numai pentru bonurile de consum.
 # Pastreaza mijlocul fix deja completat pe linie si validarile standard ASSETNUM.
 if mbo.getString('USETYPE') == 'ISSUE':
  if mbo.isNull('ASSETNUM') and not invuse.isNull('CX_DEFASSETNUM'):
   mbo.setValue('ASSETNUM', invuse.getString('CX_DEFASSETNUM'))
service.log_info('*** End of Script CX_INVUSELINE ***')
if launchPoint == 'CXRECALCTOTALCOST':
 # Ticket #1693 - dupa COMMIT, recalculeaza costul total din LINECOST-urile finale FIFO
 # Se redeschide INVUSE intr-un MboSet separat deoarece evenimentul ruleaza After Commit.
 if mbo.getString('STATUS') == 'COMPLETE':
  invuseSet1693 = None
  try:
   invuseSet1693 = MXServer.getMXServer().getMboSet('INVUSE', MXServer.getMXServer().getSystemUserInfo())
   invuseSet1693.setWhere('INVUSEID=' + str(mbo.getLong('INVUSEID')))
   invuseSet1693.reset()
   invuse1693 = invuseSet1693.getMbo(0)
   if invuse1693:
    totalcost1693 = 0
    lineSet1693 = invuse1693.getMboSet('INVUSELINE')
    line1693 = lineSet1693.moveFirst()
    while line1693:
     if line1693.toBeDeleted() == False:
      totalcost1693 = totalcost1693 + line1693.getDouble('LINECOST')
     line1693 = lineSet1693.moveNext()
    # Salveaza numai daca valoarea este diferita; la a doua declansare nu mai face update.
    if invuse1693.getDouble('CXTOTALCOST') != totalcost1693:
     invuse1693.setValue('CXTOTALCOST', totalcost1693, MboConstants.NOACCESSCHECK | MboConstants.NOVALIDATION)
     invuseSet1693.save()
  finally:
   if invuseSet1693:
    invuseSet1693.close()
  try:
   alignReturnActualDate1724(mbo.getLong('INVUSEID'))
  except Exception as ex1724:
   service.log_info('*** #1724 align ACTUALDATE: ' + str(ex1724))
  try:
   alignReturnCostDate1724(mbo.getLong('INVUSEID'))
  except Exception as exCost:
   service.log_info('*** #1724 align COSTDATE: ' + str(exCost))
# Ticket #1751 - validarea campului Preluat de la
if launchPoint == 'CX1751ISSUEFROM':
 validateRotAssetPerson1751(mbo)

# Ticket #1751 - reverifica persoana cand se schimba activul rotativ
if launchPoint == 'CX1751ROTASSET':
 validateRotAssetPerson1751(mbo)