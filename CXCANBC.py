###############################################
#
#   CXCANBC script - INVUSE
#   Author: Cristian Grosu / Irina Prodan
#   Version: 17.5.7 - ISSUE: qty pe split/toleranta 3 zecimale
#   Launchpoint: Buton CXCANBC de pe Bon Consum (INVUSE)
#   Transfer: CXCANTRAN. Library: CXCANBCEXT
#   v17.5.5 COMPLETE/ISSUE; v17.5.6 slim Mark invalid; v17.5.7 qty MATUSE vs split
#
###############################################
from psdi.server import MXServer
from psdi.util import MXApplicationException
from java.util import HashMap
mxserver = MXServer.getMXServer(); userInfo = mxserver.getSystemUserInfo(); service.log_info('*** Starting Script CXCANBC - INVUSE ***')
def _ext_cancelled():
    ctx = HashMap(); ctx.put("ext_action", "cancelled"); ctx.put("stmt", s); ctx.put("invuseid", invuseid); ctx.put("invusenum", invusenum); ctx.put("siteid", siteid)
    return service.invokeScript("CXCANBCEXT", ctx)
def _ext_assert_clean():
    ctx = HashMap(); ctx.put("ext_action", "assert_clean"); ctx.put("stmt", s); ctx.put("invuseid", invuseid); ctx.put("invusenum", invusenum); ctx.put("siteid", siteid)
    return service.invokeScript("CXCANBCEXT", ctx)
def _ext_build_cxcurbal(partitions, target_ids):
    ctx = HashMap(); ctx.put("ext_action", "build_cxcurbal"); ctx.put("stmt", s); ctx.put("partitions", partitions); ctx.put("target_ids", target_ids)
    return service.invokeScript("CXCANBCEXT", ctx).get("cxcurbal_plan")
def _ext_apply_cxcurbal(plan):
    ctx = HashMap(); ctx.put("ext_action", "apply_cxcurbal"); ctx.put("stmt", s); ctx.put("cxcurbal_plan", plan)
    return service.invokeScript("CXCANBCEXT", ctx)
invuse_mbo = mbo
if invuse_mbo is None:
    raise MXApplicationException("CXANULARE", "NOMBO")
invusenum = invuse_mbo.getString("INVUSENUM"); invuseid = invuse_mbo.getLong("INVUSEID"); status = invuse_mbo.getString("STATUS"); usetype = invuse_mbo.getString("USETYPE"); orgid = invuse_mbo.getString("ORGID"); siteid = invuse_mbo.getString("SITEID"); fromstoreloc = invuse_mbo.getString("FROMSTORELOC")
service.log_info('*** INVUSENUM=%s INVUSEID=%s STATUS=%s USETYPE=%s ***' % (invusenum, str(invuseid), status, usetype))
linesSet = invuse_mbo.getMboSet("INVUSELINE"); conditii_ok = True
if status not in ("COMPLETE", "CANCELLED"):
    conditii_ok = False
if status == "COMPLETE" and usetype == "TRANSFER":
    service.error("CXANULARE", "NECESITASUPORT", [invusenum, "Transferurile se anuleaza cu CXCANTRAN (inclusiv fara expediere)."])
if status == "COMPLETE" and (linesSet is None or linesSet.isEmpty()):
    conditii_ok = False
if not conditii_ok:
    service.error("CXANULARE", "NECESITASUPORT", [invusenum, "Bonul nu poate fi anulat automat: status COMPLETE (ISSUE) sau CANCELLED (resturi)."])
currentSet = mxserver.getMboSet("INVUSE", userInfo); currentMbo = currentSet.getMbo(0); con = currentMbo.getMboServer().getDBConnection(userInfo.getConnectionKey()); s = con.createStatement()
def preflight_reason(error):
    detail = str(error).strip()
    if not detail: return "Verificarile automate au esuat fara detalii."
    if len(detail) > 240: return detail[:237] + "..."
    return detail
phase = "setup"; committed = False
try:
    service.log_info('*** CXCANBC - START DB OPERATIONS ***')
    if con.getAutoCommit(): raise Exception("CXCANBC necesita AutoCommit dezactivat")
    phase = "preflight"
    if status == "CANCELLED":
        phase = "execution"; _ext_cancelled()
    elif usetype == "TRANSFER":
        raise Exception("CXCANBC anuleaza numai USETYPE=ISSUE. Transferurile: CXCANTRAN.")
    elif status == "COMPLETE":
        if usetype != "ISSUE":
            raise Exception("CXCANBC: COMPLETE/%s neacoperit; doar ISSUE (transfer: CXCANTRAN)." % usetype)
        service.log_info('*** CXCANBC v17.5.7 COMPLETE ISSUE PRECHECK ***')
        if not fromstoreloc:
            raise Exception("CXCANBC: FROMSTORELOC lipsa pe INVUSE ISSUE")
        line_ids = []; line_qty = {}; line = linesSet.moveFirst()
        while line:
            lid = line.getLong("INVUSELINEID"); ltype = line.getString("USETYPE")
            if lid <= 0 or lid in line_ids: raise Exception("CXCANBC: INVUSELINEID invalid/duplicat=%s" % str(lid))
            if ltype != "ISSUE": raise Exception("CXCANBC: INVUSELINEID=%s USETYPE=%s, asteptat ISSUE" % (str(lid), ltype))
            if line.getString("FROMSTORELOC") and line.getString("FROMSTORELOC") != fromstoreloc:
                raise Exception("CXCANBC: INVUSELINEID=%s FROMSTORELOC diferit de antet" % str(lid))
            qty = line.getDouble("QUANTITY")
            if qty <= 0: raise Exception("CXCANBC: QUANTITY trebuie > 0 pe INVUSELINEID=%s" % str(lid))
            line_ids.append(lid); line_qty[lid] = qty; line = linesSet.moveNext()
        rsMatrec = s.executeQuery("SELECT COUNT(*) FROM MATRECTRANS WHERE INVUSEID=%s" % str(invuseid)); rsMatrec.next(); matrec_n = rsMatrec.getInt(1); rsMatrec.close()
        if matrec_n != 0: raise Exception("CXCANBC: COMPLETE/ISSUE are %s MATRECTRANS; anulare blocata" % str(matrec_n))
        matuseSql = ("SELECT MATUSETRANSID, INVUSELINEID, ITEMNUM, STORELOC, SITEID, ORGID, ISSUETYPE, "
                     "QUANTITY, UNITCOST, ROTASSETNUM, INVUSELINESPLITID FROM MATUSETRANS WHERE INVUSEID=%s ORDER BY MATUSETRANSID" % str(invuseid))
        rsMu = s.executeQuery(matuseSql); matuse_rows = []; matuse_ids = []; split_ids = []; rot_assets = []; mu_qty_by_line = {}
        while rsMu.next():
            mid = rsMu.getLong(1); lid = rsMu.getLong(2); itemnum = rsMu.getString(3)
            storeloc = rsMu.getString(4); mu_site = rsMu.getString(5); mu_org = rsMu.getString(6)
            itype = rsMu.getString(7); mu_qty = rsMu.getDouble(8); unitcost = rsMu.getDouble(9)
            rotasset = rsMu.getString(10); splitid = rsMu.getLong(11); split_null = rsMu.wasNull()
            if mid in matuse_ids: raise Exception("CXCANBC: MATUSETRANSID duplicat=%s" % str(mid))
            if lid not in line_qty: raise Exception("CXCANBC: MATUSETRANS %s pe linie lipsa" % str(mid))
            if itype != "ISSUE": raise Exception("CXCANBC: MATUSETRANS %s ISSUETYPE=%s" % (str(mid), itype))
            if mu_qty >= 0: raise Exception("CXCANBC: MATUSETRANS %s QUANTITY trebuie negativa" % str(mid))
            if storeloc != fromstoreloc or mu_site != siteid or (mu_org and mu_org != orgid):
                raise Exception("CXCANBC: MATUSETRANS %s nu e pe gestiunea/site-ul bonului" % str(mid))
            if not itemnum: raise Exception("CXCANBC: MATUSETRANS %s fara ITEMNUM" % str(mid))
            matuse_ids.append(mid); matuse_rows.append((mid, lid, itemnum, abs(mu_qty), unitcost, rotasset))
            mu_qty_by_line[lid] = mu_qty_by_line.get(lid, 0.0) + abs(mu_qty)
            if not split_null and splitid > 0 and splitid not in split_ids: split_ids.append(splitid)
            if rotasset and rotasset not in rot_assets: rot_assets.append(rotasset)
        rsMu.close()
        if len(matuse_ids) == 0: raise Exception("CXCANBC: COMPLETE/ISSUE fara MATUSETRANS")
        # Expected pe linie: suma INVUSELINESPLIT daca exista (FIFO multi-pret);
        # altfel INVUSELINE.QUANTITY. Comparatie la 3 zecimale (Maximo inventory).
        split_qty_by_line = {}
        if len(line_ids) > 0:
            lids_csv = ",".join([str(x) for x in line_ids])
            rsSp = s.executeQuery("SELECT INVUSELINEID, QUANTITY FROM INVUSELINESPLIT WHERE INVUSELINEID IN (%s)" % lids_csv)
            while rsSp.next():
                slid = rsSp.getLong(1); sq = abs(rsSp.getDouble(2))
                split_qty_by_line[slid] = split_qty_by_line.get(slid, 0.0) + sq
            rsSp.close()
        def _r3(v):
            return round(float(v) + 1e-9, 3)
        for lid, qty in line_qty.items():
            got = mu_qty_by_line.get(lid, 0.0)
            expected = split_qty_by_line[lid] if lid in split_qty_by_line else qty
            if _r3(got) != _r3(expected) and _r3(got) != _r3(qty):
                raise Exception("CXCANBC: cantitate MATUSE (%s) != linie/split (%s) pe %s" % (str(got), str(expected), str(lid)))
        # Total bon: MATUSE trebuie sa acopere toate liniile.
        if _r3(sum(mu_qty_by_line.values())) != _r3(sum(line_qty.values())):
            # Daca spliturile explica totalul MATUSE, acceptam (linie.QTY poate fi stale).
            if not split_qty_by_line or _r3(sum(mu_qty_by_line.values())) != _r3(sum(split_qty_by_line.values())):
                raise Exception("CXCANBC: total MATUSE != total INVUSELINE pe bon")
        mids_csv = ",".join([str(x) for x in matuse_ids])
        validated_cx_partitions = set(); validated_cx_ids = set()
        for mid, lid, itemnum, abs_qty, unitcost, rotasset in matuse_rows:
            cxSql = ("SELECT CXSTOCURIID, ITEMNUM, LOCATION, SITEID, COMMODITYGROUP, UNITCOST, CXREF, CXQTY "
                     "FROM CXSTOCURI WHERE CXREFMBO='MATUSETRANS' AND CXREFID=%s ORDER BY CXSTOCURIID" % str(mid))
            rsCx = s.executeQuery(cxSql); cx_rows = []
            while rsCx.next():
                cx_rows.append((rsCx.getLong(1), rsCx.getString(2), rsCx.getString(3), rsCx.getString(4), rsCx.getString(5), rsCx.getDouble(6), rsCx.getString(7), rsCx.getDouble(8)))
            rsCx.close()
            if len(cx_rows) != 1: raise Exception("CXCANBC: CXSTOCURI pentru MATUSE %s: asteptat 1, gasite %s" % (str(mid), str(len(cx_rows))))
            cx = cx_rows[0]
            if cx[1] != itemnum or cx[2] != fromstoreloc or cx[3] != siteid:
                raise Exception("CXCANBC: CXSTOCURI %s nu corespunde MATUSE %s" % (str(cx[0]), str(mid)))
            if not cx[4] or cx[5] is None: raise Exception("CXCANBC: CXSTOCURI %s fara COMMODITYGROUP/UNITCOST" % str(cx[0]))
            if abs(cx[5] - unitcost) > 0.000001: raise Exception("CXCANBC: pret CXSTOCURI != MATUSE pentru %s" % str(mid))
            if cx[6] != "ISSUE": raise Exception("CXCANBC: CXSTOCURI %s CXREF=%s" % (str(cx[0]), str(cx[6])))
            if abs(abs(cx[7]) - abs_qty) > 0.000001: raise Exception("CXCANBC: CXQTY != MATUSE pentru %s" % str(mid))
            if cx[0] in validated_cx_ids: raise Exception("CXCANBC: CXSTOCURIID duplicat=%s" % str(cx[0]))
            validated_cx_ids.add(cx[0]); validated_cx_partitions.add((cx[1], cx[2], cx[3], cx[4], str(cx[5])))
        validated_cxfolosinta_ids = []; validated_cxfolosinta_reopen_ids = []
        rsFol = s.executeQuery(("SELECT CXFOLOSINTAID FROM CXFOLOSINTA WHERE CXREFMBO='MATUSETRANS' AND CXREFID IN (%s) "
                                "AND CXLADATA IS NULL AND CXREFMBOTO IS NULL AND CXREFIDTO IS NULL ORDER BY CXFOLOSINTAID" % mids_csv))
        while rsFol.next(): validated_cxfolosinta_ids.append(rsFol.getLong(1))
        rsFol.close()
        if len(validated_cxfolosinta_ids) > 0:
            fol_csv = ",".join([str(x) for x in validated_cxfolosinta_ids])
            rsRe = s.executeQuery(("SELECT CXFOLOSINTAID FROM CXFOLOSINTA WHERE ("
                                   " (CXREFMBOTO='MATUSETRANS' AND CXREFIDTO IN (%s)) OR "
                                   " (CXREFMBOTO='CXFOLOSINTA' AND CXREFIDTO IN (%s))) ORDER BY CXFOLOSINTAID" % (mids_csv, fol_csv)))
            while rsRe.next(): validated_cxfolosinta_reopen_ids.append(rsRe.getLong(1))
            rsRe.close()
        for rotasset in rot_assets:
            rsA = s.executeQuery("SELECT LOCATION FROM ASSET WHERE ASSETNUM='%s' AND SITEID='%s' FETCH FIRST 1 ROW ONLY" % (rotasset.replace("'", "''"), siteid.replace("'", "''")))
            if not rsA.next():
                rsA.close(); raise Exception("CXCANBC: ASSET %s lipseste in site %s" % (rotasset, siteid))
            rsA.close()
        cxcurbal_rebase_plan = _ext_build_cxcurbal(validated_cx_partitions, validated_cx_ids)
        service.log_info('*** CXCANBC v17.5.7 ISSUE PRECHECK OK MATUSE=%s CX=%s ***' % (str(len(matuse_ids)), str(len(validated_cx_ids))))
        phase = "execution"
        _ext_apply_cxcurbal(cxcurbal_rebase_plan)
        for rotasset in rot_assets:
            s.executeUpdate(("UPDATE ASSET SET LOCATION='%s' WHERE ASSETNUM='%s' AND SITEID='%s' AND LOCATION<>'%s'" % (
                fromstoreloc.replace("'", "''"), rotasset.replace("'", "''"), siteid.replace("'", "''"), fromstoreloc.replace("'", "''"))))
        if len(validated_cxfolosinta_reopen_ids) > 0:
            reopen_csv = ",".join([str(x) for x in validated_cxfolosinta_reopen_ids])
            if s.executeUpdate(("UPDATE CXFOLOSINTA SET CXLADATA=NULL, CXREFMBOTO=NULL, CXREFIDTO=NULL "
                                "WHERE CXFOLOSINTAID IN (%s) AND (CXREFMBOTO='MATUSETRANS' OR CXREFMBOTO='CXFOLOSINTA')" % reopen_csv)) != len(validated_cxfolosinta_reopen_ids):
                raise Exception("CXFOLOSINTA REOPEN esuat")
        if len(validated_cxfolosinta_ids) > 0:
            fol_csv = ",".join([str(x) for x in validated_cxfolosinta_ids])
            if s.executeUpdate(("UPDATE CXFOLOSINTA SET CXLADATA=CURRENT TIMESTAMP, CXREFMBO=NULL, CXREFID=NULL, "
                                "CXREFMBOTO=NULL, CXREFIDTO=NULL WHERE CXFOLOSINTAID IN (%s) AND CXREFMBO='MATUSETRANS' "
                                "AND CXREFID IN (%s) AND CXLADATA IS NULL" % (fol_csv, mids_csv))) != len(validated_cxfolosinta_ids):
                raise Exception("CXFOLOSINTA CLOSE esuat")
        cx_ids_csv = ",".join([str(x) for x in sorted(validated_cx_ids)])
        if s.executeUpdate("DELETE FROM CXSTOCURI WHERE CXSTOCURIID IN (%s)" % cx_ids_csv) != len(validated_cx_ids):
            raise Exception("CXSTOCURI DELETE esuat")
        if len(split_ids) > 0:
            if s.executeUpdate("DELETE FROM INVUSELINESPLIT WHERE INVUSELINESPLITID IN (%s)" % ",".join([str(x) for x in split_ids])) != len(split_ids):
                raise Exception("INVUSELINESPLIT DELETE esuat")
        if s.executeUpdate("DELETE FROM MATUSETRANS WHERE MATUSETRANSID IN (%s)" % mids_csv) != len(matuse_ids):
            raise Exception("MATUSETRANS DELETE esuat")
        if s.executeUpdate(("INSERT INTO INVUSESTATUS (INVUSESTATUSID, INVUSENUM, SITEID, ORGID, STATUS, CHANGEDATE, CHANGEBY) "
                            "VALUES (NEXT VALUE FOR INVUSESTATUSSEQ, '%s', '%s', '%s', 'CANCELLED', CURRENT TIMESTAMP, '%s')" % (
                                invusenum.replace("'", "''"), siteid.replace("'", "''"), orgid.replace("'", "''"), userInfo.getUserName().replace("'", "''")))) != 1:
            raise Exception("INVUSESTATUS INSERT esuat")
        if s.executeUpdate("UPDATE INVUSE SET STATUS='CANCELLED', STATUSDATE=CURRENT TIMESTAMP WHERE INVUSEID=%s AND STATUS='COMPLETE'" % str(invuseid)) != 1:
            raise Exception("INVUSE UPDATE esuat")
        service.log_info('*** CXCANBC v17.5.7 COMPLETE ISSUE OK; Check FIFO pe CURBAL/FIFO ***')
    if status == "COMPLETE":
        _ext_assert_clean()
    con.commit(); committed = True; service.log_info('*** CXCANBC OK Bon: %s ***' % invusenum)
except Exception, e:
    service.log_info('*** ERROR CXCANBC: %s ***' % str(e)); rollback_ok = False
    if not committed:
        try: con.rollback(); rollback_ok = True
        except Exception, rollback_error: service.log_info('*** ROLLBACK FAILED: %s ***' % str(rollback_error))
    if phase == "preflight" and rollback_ok: service.error("CXANULARE", "NECESITASUPORT", [invusenum, preflight_reason(e)])
    raise e
finally:
    try: s.close()
    except Exception, close_error: service.log_info('*** STMT CLOSE FAILED: %s ***' % str(close_error))
    try: con.close()
    except Exception, close_error: service.log_info('*** CONN CLOSE FAILED: %s ***' % str(close_error))
