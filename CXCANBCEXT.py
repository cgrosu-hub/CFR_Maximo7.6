###############################################
#
#   CXCANBCEXT - library pentru CXCANBC
#   Author: Cristian Grosu / Irina Prodan
#   Version: 17.5.4 - CXFOLOSINTA dest: CLOSE UPDATE, fara DELETE
#   Fara launch point. Invocare:
#     ctx = HashMap(); ctx.put("stmt", s); ctx.put("ext_action", "..."); ...
#     out = service.invokeScript("CXCANBCEXT", ctx)
#
#   ext_action:
#     cancelled     - stmt, invuseid, invusenum [, siteid]
#                     cleanup leftovers pe bon CANCELLED
#     assert_clean  - stmt, invuseid [, invusenum, siteid]
#                     raise daca mai exista leftovers
#     build_cxcurbal - stmt, partitions, target_ids
#                     seteaza cxcurbal_plan in context (out.get)
#     apply_cxcurbal - stmt, cxcurbal_plan
#
#   Leftovers: MATUSETRANS, MATRECTRANS, CXSTOCURI,
#   ASSETTRANS, CXFOLOSINTA dest CLOSE + REOPEN sursa, INVUSELINESPLIT.
#   INVUSELINESPLIT se leaga prin MAT*.INVUSELINESPLITID (nu prin
#   INVUSELINE.INVUSEID — coloana nu e folosita/valida in schema CFR).
#   Fara INVBALANCES / INVLIFOFIFOCOST / ASSET.LOCATION / INVUSELINE.
#
###############################################
from java.math import BigDecimal

def _sql_count(stmt, sql):
    rs = stmt.executeQuery(sql); rs.next(); n = rs.getInt(1); rs.close(); return n

def _sql_ids(stmt, sql):
    rs = stmt.executeQuery(sql); ids = []
    while rs.next(): ids.append(rs.getLong(1))
    rs.close(); return ids

def scan_invuse_leftovers(stmt, target_invuseid, target_invusenum=None, target_siteid=None):
    """Resturi pe obiectele pe care le atingem la anulare COMPLETE/SHIPPED (rapoarte)."""
    matuse_ids = _sql_ids(stmt, "SELECT MATUSETRANSID FROM MATUSETRANS WHERE INVUSEID=%s ORDER BY MATUSETRANSID" % str(target_invuseid))
    matrec_ids = _sql_ids(stmt, "SELECT MATRECTRANSID FROM MATRECTRANS WHERE INVUSEID=%s ORDER BY MATRECTRANSID" % str(target_invuseid))
    # INVUSELINESPLIT nu are INVUSEID; legatura e MAT*.INVUSELINESPLITID (ca in MATUSETRANS).
    split_ids = _sql_ids(stmt, ( "SELECT INVUSELINESPLITID FROM MATUSETRANS " "WHERE INVUSEID=%s AND INVUSELINESPLITID IS NOT NULL " "UNION " "SELECT INVUSELINESPLITID FROM MATRECTRANS " "WHERE INVUSEID=%s AND INVUSELINESPLITID IS NOT NULL" % (str(target_invuseid), str(target_invuseid)) ))
    # Dupa stergerea MAT*, spliturile orfane se mai gasesc pe INVUSELINE via INVUSENUM+SITEID.
    if target_invusenum and target_siteid:
        extra_splits = _sql_ids(stmt, ( "SELECT S.INVUSELINESPLITID FROM INVUSELINESPLIT S " "WHERE S.INVUSELINEID IN (" "SELECT L.INVUSELINEID FROM INVUSELINE L " "WHERE L.INVUSENUM='%s' AND L.SITEID='%s')" % ( str(target_invusenum).replace("'", "''"), str(target_siteid).replace("'", "''") ) ))
        seen = set([int(x) for x in split_ids])
        for sid in extra_splits:
            if int(sid) not in seen:
                split_ids.append(sid); seen.add(int(sid))
    cx_matuse = 0; cx_matrec = 0; assettrans_n = 0; cxfol_dest_n = 0; cxfol_reopen_ids = []
    if len(matuse_ids) > 0:
        csv = ",".join([str(x) for x in matuse_ids])
        cx_matuse = _sql_count(stmt, "SELECT COUNT(*) FROM CXSTOCURI WHERE CXREFMBO='MATUSETRANS' AND CXREFID IN (%s)" % csv)
    if len(matrec_ids) > 0:
        csv = ",".join([str(x) for x in matrec_ids])
        cx_matrec = _sql_count(stmt, "SELECT COUNT(*) FROM CXSTOCURI WHERE CXREFMBO='MATRECTRANS' AND CXREFID IN (%s)" % csv)
        assettrans_n = _sql_count(stmt, "SELECT COUNT(*) FROM ASSETTRANS WHERE MATRECTRANSID IN (%s)" % csv)
        cxfol_dest_n = _sql_count(stmt, "SELECT COUNT(*) FROM CXFOLOSINTA WHERE CXREFMBO='MATRECTRANS' AND CXREFID IN (%s)" % csv)
        cxfol_reopen_ids = _sql_ids(stmt, ( "SELECT CXFOLOSINTAID FROM CXFOLOSINTA WHERE (" " (CXREFMBOTO='MATRECTRANS' AND CXREFIDTO IN (%s)) OR " " (CXREFMBOTO='CXFOLOSINTA' AND CXREFIDTO IN (" "SELECT CXFOLOSINTAID FROM CXFOLOSINTA WHERE CXREFMBO='MATRECTRANS' AND CXREFID IN (%s)))" ") ORDER BY CXFOLOSINTAID" % (csv, csv) ))
    total = len(matuse_ids) + len(matrec_ids) + cx_matuse + cx_matrec + assettrans_n + cxfol_dest_n + len(split_ids)
    return { "matuse_ids": matuse_ids, "matrec_ids": matrec_ids, "split_ids": split_ids, "cx_matuse": cx_matuse, "cx_matrec": cx_matrec, "assettrans_n": assettrans_n, "cxfol_dest_n": cxfol_dest_n, "cxfol_reopen_ids": cxfol_reopen_ids, "total": total }

def format_leftover_summary(info):
    return ( "MATUSETRANS=%s MATRECTRANS=%s CXSTOCURI(MATUSE)=%s CXSTOCURI(MATREC)=%s " "ASSETTRANS=%s CXFOLOSINTA(dest)=%s CXFOLOSINTA(reopen)=%s INVUSELINESPLIT=%s" % ( str(len(info["matuse_ids"])), str(len(info["matrec_ids"])), str(info["cx_matuse"]), str(info["cx_matrec"]), str(info["assettrans_n"]), str(info["cxfol_dest_n"]), str(len(info["cxfol_reopen_ids"])), str(len(info["split_ids"])) ) )

def cleanup_cancelled_leftovers(stmt, info):
    """Curata resturile de raport/istoric pe INVUSEID. Fara stoc/FIFO/ASSET.LOCATION."""
    matrec_ids = info["matrec_ids"]; matuse_ids = info["matuse_ids"]; reopen_ids = info["cxfol_reopen_ids"]; split_ids = info["split_ids"]
    if len(reopen_ids) > 0:
        reopen_csv = ",".join([str(x) for x in reopen_ids])
        reopen_sql = ( "UPDATE CXFOLOSINTA SET CXLADATA=NULL, CXREFMBOTO=NULL, CXREFIDTO=NULL " "WHERE CXFOLOSINTAID IN (%s) AND (CXREFMBOTO='MATRECTRANS' OR CXREFMBOTO='CXFOLOSINTA')" % reopen_csv )
        service.log_info('*** V17.5 LEFTOVER CXFOLOSINTA REOPEN *** ' + reopen_sql)
        if stmt.executeUpdate(reopen_sql) != len(reopen_ids):
            raise Exception("V17.5: CXFOLOSINTA REOPEN nu a modificat toate randurile sursa (%s)" % str(len(reopen_ids)))
    if len(matrec_ids) > 0:
        matrec_csv = ",".join([str(x) for x in matrec_ids])
        if info["cxfol_dest_n"] > 0:
            cxfol_close = ( "UPDATE CXFOLOSINTA SET CXLADATA=CURRENT TIMESTAMP, CXREFMBO=NULL, CXREFID=NULL, CXREFMBOTO=NULL, CXREFIDTO=NULL " "WHERE CXREFMBO='MATRECTRANS' AND CXREFID IN (%s) AND CXLADATA IS NULL" % matrec_csv )
            service.log_info('*** V17.5.4 LEFTOVER CXFOLOSINTA DEST CLOSE *** ' + cxfol_close)
            closed_fol = stmt.executeUpdate(cxfol_close)
            if closed_fol != info["cxfol_dest_n"]:
                raise Exception("V17.5.4: CXFOLOSINTA CLOSE a actualizat %s, asteptat %s" % (str(closed_fol), str(info["cxfol_dest_n"])))
        if info["assettrans_n"] > 0:
            at_del = "DELETE FROM ASSETTRANS WHERE MATRECTRANSID IN (%s)" % matrec_csv
            service.log_info('*** V17.5 LEFTOVER ASSETTRANS DELETE *** ' + at_del)
            deleted_at = stmt.executeUpdate(at_del)
            if deleted_at != info["assettrans_n"]:
                raise Exception("V17.5: ASSETTRANS DELETE a sters %s, asteptat %s" % (str(deleted_at), str(info["assettrans_n"])))
        if info["cx_matrec"] > 0:
            cx_del = "DELETE FROM CXSTOCURI WHERE CXREFMBO='MATRECTRANS' AND CXREFID IN (%s)" % matrec_csv
            service.log_info('*** V17.5 LEFTOVER CXSTOCURI(MATREC) DELETE *** ' + cx_del)
            deleted_cx = stmt.executeUpdate(cx_del)
            if deleted_cx != info["cx_matrec"]:
                raise Exception("V17.5: CXSTOCURI(MATREC) DELETE a sters %s, asteptat %s" % (str(deleted_cx), str(info["cx_matrec"])))
        matrec_del = "DELETE FROM MATRECTRANS WHERE MATRECTRANSID IN (%s)" % matrec_csv
        service.log_info('*** V17.5 LEFTOVER MATRECTRANS DELETE *** ' + matrec_del)
        deleted_matrec = stmt.executeUpdate(matrec_del)
        if deleted_matrec != len(matrec_ids):
            raise Exception("V17.5: MATRECTRANS DELETE a sters %s, asteptat %s" % (str(deleted_matrec), str(len(matrec_ids))))
    if len(matuse_ids) > 0:
        matuse_csv = ",".join([str(x) for x in matuse_ids])
        if info["cx_matuse"] > 0:
            cx_del = "DELETE FROM CXSTOCURI WHERE CXREFMBO='MATUSETRANS' AND CXREFID IN (%s)" % matuse_csv
            service.log_info('*** V17.5 LEFTOVER CXSTOCURI(MATUSE) DELETE *** ' + cx_del)
            deleted_cx = stmt.executeUpdate(cx_del)
            if deleted_cx != info["cx_matuse"]:
                raise Exception("V17.5: CXSTOCURI(MATUSE) DELETE a sters %s, asteptat %s" % (str(deleted_cx), str(info["cx_matuse"])))
        matuse_del = "DELETE FROM MATUSETRANS WHERE MATUSETRANSID IN (%s)" % matuse_csv
        service.log_info('*** V17.5 LEFTOVER MATUSETRANS DELETE *** ' + matuse_del)
        deleted_matuse = stmt.executeUpdate(matuse_del)
        if deleted_matuse != len(matuse_ids):
            raise Exception("V17.5: MATUSETRANS DELETE a sters %s, asteptat %s" % (str(deleted_matuse), str(len(matuse_ids))))
    # Dupa MAT*: stergem spliturile (referite de MATRECTRANS/MATUSETRANS). INVUSELINE ramane.
    if len(split_ids) > 0:
        split_csv = ",".join([str(x) for x in split_ids])
        split_del = "DELETE FROM INVUSELINESPLIT WHERE INVUSELINESPLITID IN (%s)" % split_csv
        service.log_info('*** V17.5.2 LEFTOVER INVUSELINESPLIT DELETE *** ' + split_del)
        deleted_split = stmt.executeUpdate(split_del)
        if deleted_split != len(split_ids):
            raise Exception("V17.5.2: INVUSELINESPLIT DELETE a sters %s, asteptat %s" % (str(deleted_split), str(len(split_ids))))

def run_cancelled_leftover_cleanup(stmt, target_invuseid, target_invusenum, target_siteid=None):
    leftover_info = scan_invuse_leftovers(stmt, target_invuseid, target_invusenum, target_siteid)
    service.log_info('*** V17.5 CANCELLED leftover scan: %s ***' % format_leftover_summary(leftover_info))
    if leftover_info["total"] == 0:
        service.error("CXANULARE", "NECESITASUPORT", [target_invusenum, "Bonul e deja CANCELLED si nu mai are resturi pe MATUSETRANS/MATRECTRANS/CXSTOCURI/ASSETTRANS/CXFOLOSINTA/INVUSELINESPLIT (legate de INVUSEID). Daca apar in rapoarte CXFOLOSINTA fara MATRECTRANS, necesita verificare manuala."])
    cleanup_cancelled_leftovers(stmt, leftover_info)
    post_leftover = scan_invuse_leftovers(stmt, target_invuseid, target_invusenum, target_siteid)
    if post_leftover["total"] != 0:
        raise Exception("V17.5 POSTCHECK leftovers ramase: %s" % format_leftover_summary(post_leftover))
    service.log_info('*** V17.5 CANCELLED leftover cleanup OK - Bon: %s ***' % target_invusenum)
    service.log_info('*** V17.5 CHECK MANUAL: INVBALANCES / INVLIFOFIFOCOST / ASSET.LOCATION ***')
    return format_leftover_summary(leftover_info)

def assert_no_leftovers(stmt, target_invuseid, target_invusenum=None, target_siteid=None):
    post_leftover = scan_invuse_leftovers(stmt, target_invuseid, target_invusenum, target_siteid)
    service.log_info('*** V17.5 POSTCHECK leftovers: %s ***' % format_leftover_summary(post_leftover))
    if post_leftover["total"] != 0:
        raise Exception("V17.5 POSTCHECK leftovers dupa anulare: %s" % format_leftover_summary(post_leftover))
    return format_leftover_summary(post_leftover)

def build_cxcurbal_rebase_plan(stmt, partitions, target_ids):
    """Calculeaza doar efectul bonului, dupa cheia/ordinea CXSTOCURIUPDATECURBAL."""
    plan = []; found_target_ids = set()
    for item, location, site, group, cost in sorted(partitions):
        rows_sql = ( "SELECT CXSTOCURIID, CXDOCUMENTDATE, CXREFID, CXREF, CXQTY, CXCURBAL " "FROM CXSTOCURI WHERE ITEMNUM='%s' AND LOCATION='%s' " "AND SITEID='%s' AND COMMODITYGROUP='%s' AND UNITCOST=%s " "ORDER BY CXDOCUMENTDATE, CXREFID" % (item.replace("'", "''"), location.replace("'", "''"), site.replace("'", "''"), group.replace("'", "''"), cost) )
        rs = stmt.executeQuery(rows_sql); rows = []
        while rs.next():
            refid = rs.getLong(3)
            if rs.wasNull(): refid = None
            rows.append((rs.getLong(1), rs.getTimestamp(2), refid, rs.getString(4), rs.getBigDecimal(5), rs.getBigDecimal(6)))
        rs.close(); removed_qty = BigDecimal("0"); previous_order_key = None
        for rowid, document_date, refid, ref, qty, old_balance in rows:
            if document_date is None: raise Exception("CXCURBAL: CXDOCUMENTDATE lipsa pentru CXSTOCURIID=%s" % str(rowid))
            order_key = (str(document_date), refid)
            if order_key == previous_order_key: raise Exception("CXCURBAL: ordine ambigua CXDOCUMENTDATE/CXREFID pentru CXSTOCURIID=%s" % str(rowid))
            previous_order_key = order_key
            if ref == "INITIAL":
                if rowid in target_ids: raise Exception("CXCURBAL: nu se poate elimina un rand INITIAL, CXSTOCURIID=%s" % str(rowid))
                removed_qty = BigDecimal("0")
                continue
            if rowid in target_ids:
                if qty is None: raise Exception("CXCURBAL: CXQTY lipsa pe randul de anulat, CXSTOCURIID=%s" % str(rowid))
                found_target_ids.add(rowid); removed_qty = removed_qty.add(qty)
            elif removed_qty.signum() != 0:
                if old_balance is None: raise Exception("CXCURBAL: sold ulterior lipsa, CXSTOCURIID=%s" % str(rowid))
                plan.append((rowid, old_balance, old_balance.subtract(removed_qty)))
    if found_target_ids != target_ids: raise Exception("CXCURBAL: nu au fost gasite toate randurile de anulat in partitiile validate")
    return plan

def apply_cxcurbal_rebase_plan(stmt, plan):
    """Aplica ajustarile in tranzactia bonului, dupa stergerea randurilor tinta."""
    for rowid, old_balance, new_balance in plan:
        update_sql = ( "UPDATE CXSTOCURI SET CXCURBAL=%s " "WHERE CXSTOCURIID=%s AND CXCURBAL=%s" % (str(new_balance), str(rowid), str(old_balance)) )
        if stmt.executeUpdate(update_sql) != 1: raise Exception("CXCURBAL: rand modificat concurent, CXSTOCURIID=%s" % str(rowid))

# ------------------------------------------------------------------
# Dispatch la invocare (ext_action vine din HashMap-ul apelantului).
# La compile/save fara context: nu face nimic.
# ------------------------------------------------------------------
try:
    _dispatch = ext_action
except NameError:
    _dispatch = None
try:
    _siteid = siteid
except NameError:
    _siteid = None
try:
    _invusenum = invusenum
except NameError:
    _invusenum = None
if _dispatch == "cancelled":
    leftover_summary = run_cancelled_leftover_cleanup(stmt, invuseid, invusenum, _siteid)
elif _dispatch == "assert_clean":
    leftover_summary = assert_no_leftovers(stmt, invuseid, _invusenum, _siteid)
elif _dispatch == "build_cxcurbal":
    # Asignarea in binding actualizeaza HashMap-ul apelantului (invokeScript poate returna None).
    cxcurbal_plan = build_cxcurbal_rebase_plan(stmt, partitions, target_ids)
elif _dispatch == "apply_cxcurbal":
    apply_cxcurbal_rebase_plan(stmt, cxcurbal_plan)
elif _dispatch is not None:
    raise Exception("CXCANBCEXT: ext_action invalid: %s" % str(_dispatch))
