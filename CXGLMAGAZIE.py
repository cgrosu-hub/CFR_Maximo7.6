#-------------------------------------------------------------
# AUTOSCRIPT:   CXGLMAGAZIE
# DESCRIPTION:  Pe bonul de consum, completeaza CXGL03, CXGL05, CXGL06
#               din Contul de control GL al gestiunii si le duce pe liniile ISSUE.
#               Launch point obiect INVUSE, Save, Before Save.
# Created:      30-12-2026
#-------------------------------------------------------------
# Doar USETYPE ISSUE. TRANSFER nu se atinge.
# Campul de antet deja completat se pastreaza.
# Din CONTROLACC se copiaza segmentul 3, 5 si 6 doar daca nu e gol si nu contine ?.
# Pe linie, segmentul se schimba doar daca este inca implicit (00000 / 0000),
# daca este valoarea din gestiune, sau daca este valoarea anterioara din antet.
# O valoare pusa manual pe linie se pastreaza. Creditul nu se atinge.

def segmentCopiabil(seg):
 if not seg:
  return False
 seg = seg.strip()
 return seg != '' and '?' not in seg

def completeazaAntetDinControl(bon, control, sep='-'):
 parts = control.split(sep) if control else []
 for field, idx in (('CXGL03', 2), ('CXGL05', 4), ('CXGL06', 5)):
  if not bon.isNull(field) and bon.getString(field).strip() != '':
   continue
  if idx >= len(parts):
   continue
  seg = parts[idx].strip()
  if segmentCopiabil(seg):
   bon.setValue(field, seg, bon.NOACCESSCHECK | bon.NOVALIDATION)

def debitCuSegmenteAntet(debit, gl03, gl05, gl06, control, vechi03, vechi05, vechi06, sep='-'):
 if not debit:
  return debit
 parts = debit.split(sep)
 if len(parts) < 6:
  return debit
 cparts = control.split(sep) if control else []
 reguli = (
  (2, gl03, '00000', vechi03),
  (4, gl05, '00000', vechi05),
  (5, gl06, '0000', vechi06),
 )
 for idx, val, implicit, vechi in reguli:
  if not segmentCopiabil(val):
   continue
  val = val.strip()
  cur = parts[idx]
  controlSeg = cparts[idx].strip() if idx < len(cparts) else ''
  if cur == implicit or (controlSeg and cur == controlSeg) or (vechi and cur == vechi):
   parts[idx] = val
 return sep.join(parts)

def valoareInitiala(bon, field):
 try:
  initial = bon.getMboValue(field).getInitialValue()
  if initial is None or initial.isNull():
   return ''
  return initial.asString().strip()
 except:
  return ''

if launchPoint == 'CXGLMAGAZIE':
 if mbo.getString('USETYPE') == 'ISSUE' and not mbo.isNull('FROMSTORELOC'):
  vechi03 = valoareInitiala(mbo, 'CXGL03')
  vechi05 = valoareInitiala(mbo, 'CXGL05')
  vechi06 = valoareInitiala(mbo, 'CXGL06')
  locSet = mbo.getMboSet('$CXGLMAGCTRL', 'LOCATIONS', 'location=:fromstoreloc and siteid=:siteid and orgid=:orgid')
  locSet.reset()
  loc = locSet.getMbo(0)
  control = ''
  if loc and not loc.isNull('CONTROLACC'):
   control = loc.getString('CONTROLACC')
   completeazaAntetDinControl(mbo, control, '-')
  gl03 = '' if mbo.isNull('CXGL03') else mbo.getString('CXGL03')
  gl05 = '' if mbo.isNull('CXGL05') else mbo.getString('CXGL05')
  gl06 = '' if mbo.isNull('CXGL06') else mbo.getString('CXGL06')
  linii = mbo.getMboSet('INVUSELINE')
  linie = linii.moveFirst()
  while linie:
   if not linie.toBeDeleted() and linie.getString('USETYPE') == 'ISSUE' and not linie.isNull('GLDEBITACCT'):
    vechi = linie.getString('GLDEBITACCT')
    nou = debitCuSegmenteAntet(vechi, gl03, gl05, gl06, control, vechi03, vechi05, vechi06, '-')
    if nou != vechi:
     service.log_info('*** CXGLMAGAZIE ' + vechi + ' -> ' + nou)
     linie.setValue('GLDEBITACCT', nou, linie.NOACCESSCHECK | linie.NOVALIDATION)
   linie = linii.moveNext()
