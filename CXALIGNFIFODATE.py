################################################
#
# AUTOSCRIPT:  CXALIGNFIFODATE
# TIP:         Cron (ex. la 15 min)
# SCOP:        Aliniaza INVLIFOFIFOCOST.COSTDATE la
#              MIN(CXSTOCURI.CXDOCUMENTDATE) pe match:
#                ITEMNUM + LOCATION
#                + REFOBJECT = CXREFMBO
#                + REFOBJECTID = CXREFID
#              doar unde CXREF e tip INTRARE.
#              CXDOCUMENTDATE = master.
#
# Daca stratul din INVLIFOFIFOCOST nu are pereche in
# CXSTOCURI: skip, fara eroare, fara blocare.
#
# Intrari (CXREF):
#   INITIAL,
#   MATRECTRANS: RECEIPT, SHIPRECEIPT, TRANSFER, RETURN, SHIPRETURN
#   MATUSETRANS: RETURN
#   (SHIPTRANSFER / ISSUE = iesiri — excluse)
#
# Launch point: Cron Task (Action / Script) pe
# scriptul CXALIGNFIFODATE — fara obiect MBO.
#
################################################

from java.sql import Timestamp
from psdi.server import MXServer

VERSION = "1.0"
DRY_RUN = False
# ponytail: plafon pe un run de cron; ridica daca jurnalul e urias
MAX_UPDATES = 50000

INBOUND_CXREF = (
    "INITIAL",
    "RECEIPT",
    "SHIPRECEIPT",
    "TRANSFER",
    "RETURN",
    "SHIPRETURN",
)


def _log(msg):
    service.log_info("CXALIGNFIFODATE: " + str(msg))


def _inbound_sql_list():
    return ",".join(["'%s'" % x for x in INBOUND_CXREF])


def _select_misaligned(con):
    """Returneaza (invlifofifocostid, new_costdate) unde COSTDATE != min document date."""
    sql = (
        "SELECT f.invlifofifocostid, x.newdate "
        "FROM invlifofifocost f "
        "INNER JOIN ( "
        "  SELECT s.itemnum, s.location, s.cxrefmbo, s.cxrefid, "
        "         MIN(s.cxdocumentdate) AS newdate "
        "  FROM cxstocuri s "
        "  WHERE s.cxref IN (" + _inbound_sql_list() + ") "
        "    AND s.cxrefmbo IS NOT NULL "
        "    AND s.cxrefid IS NOT NULL "
        "    AND s.cxdocumentdate IS NOT NULL "
        "    AND s.itemnum IS NOT NULL "
        "    AND s.location IS NOT NULL "
        "  GROUP BY s.itemnum, s.location, s.cxrefmbo, s.cxrefid "
        ") x "
        "  ON f.itemnum = x.itemnum "
        " AND f.location = x.location "
        " AND f.refobject = x.cxrefmbo "
        " AND f.refobjectid = x.cxrefid "
        "WHERE f.refobject IS NOT NULL "
        "  AND f.refobjectid IS NOT NULL "
        "  AND (f.costdate IS NULL OR f.costdate <> x.newdate) "
        "FETCH FIRST " + str(MAX_UPDATES) + " ROWS ONLY"
    )
    rows = []
    stmt = None
    rs = None
    try:
        stmt = con.createStatement()
        rs = stmt.executeQuery(sql)
        while rs.next():
            rows.append((rs.getLong(1), rs.getTimestamp(2)))
    finally:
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
    return rows


def _apply_updates(con, rows):
    if not rows:
        return 0
    sql = "UPDATE invlifofifocost SET costdate = ? WHERE invlifofifocostid = ?"
    ps = None
    try:
        ps = con.prepareStatement(sql)
        for fifo_id, newdate in rows:
            if newdate is None:
                continue
            if isinstance(newdate, Timestamp):
                ps.setTimestamp(1, newdate)
            else:
                ps.setTimestamp(1, Timestamp(newdate.getTime()))
            ps.setLong(2, long(fifo_id))
            ps.addBatch()
        ps.executeBatch()
        return len(rows)
    finally:
        if ps is not None:
            try:
                ps.close()
            except Exception:
                pass


def run():
    _log("start " + VERSION + (" DRY_RUN" if DRY_RUN else ""))
    mx = MXServer.getMXServer()
    ui = mx.getSystemUserInfo()
    key = ui.getConnectionKey()
    db = mx.getDBManager()
    con = None
    updated = 0
    try:
        con = db.getConnection(key)
        rows = _select_misaligned(con)
        _log("de aliniat=%s" % len(rows))
        if DRY_RUN:
            for fifo_id, newdate in rows[:20]:
                _log("DRY id=%s -> %s" % (fifo_id, newdate))
        else:
            updated = _apply_updates(con, rows)
            try:
                con.commit()
            except Exception:
                # unele pool-uri Maximo gestioneaza commit-ul in afara scriptului
                pass
        _log("done updated=%s" % updated)
    finally:
        if con is not None:
            try:
                db.freeConnection(key)
            except Exception:
                pass


#####################################
# Cron entry — nu arunca exceptii in afara
#####################################
try:
    run()
except Exception as ex:
    # Cron: log, nu bloca urmatoarele rulari
    try:
        service.log_error("CXALIGNFIFODATE FAILED: " + str(ex))
    except Exception:
        pass
