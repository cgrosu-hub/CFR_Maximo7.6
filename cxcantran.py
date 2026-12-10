#-------------------------------------------------------------
# AUTOSCRIPT:            CXCANTRAN
# DESCRIPTION:          Anulare transfer INVUSE.USETYPE=TRANSFER.
#                       SHIPPED sau COMPLETE, cu sau fara receptie (NONE/COMPLETE).
#                       Cu expediere (SHIP*) sau transfer intern (doar TRANSFER).
#                       FIFO destinatie: UPDATE LOCATION spre sursa (nu DELETE).
#                       Status final CANCELLED. Sterge INVUSELINESPLIT daca exista.
# AUTHOR:               Cristian Grosu / Irina Prodan
# Created:              04-11-2026
# VERSION:              3.0.24 - activ pe site sursa (custodie) acceptat la anulare
# LAUNCH POINT:         ACTION / INVUSE / CXCANTRAN
# REGULA FIFO:
# INVBALANCES.CURBAL: nu se actualizeaza aici; aliniaza manual cu Check FIFO
# MODURI:
#-------------------------------------------------------------
from com.ibm.json.java import JSONObject, JSONArray
from java.lang import String, Exception as JavaException
from java.math import BigDecimal, RoundingMode
from java.sql import Types, Timestamp, Connection
from java.security import MessageDigest
from psdi.server import MXServer
VERSION = "3.0.24"
APP = "CXINVUSAGE2"
CONFIRM_GROUP = "CXANULARE"
CONFIRM_KEY = "CONFIRMTRAN"
CONFIRMATION_PROBE = False
MAX_ROWS = 2000
MAX_LINES = 100
MAX_MTR = 500
MAX_AUDIT = 1500000
ZERO = BigDecimal("0")
class Blocked(Exception):
    pass
def require(ok, text):
    if not ok:
        raise Blocked(text)
def text(value):
    return None if value is None else unicode(value).strip()
def blank(value):
    return value is None or not unicode(value).strip()
def number(value):
    require(value is not None, "Valoare numerica obligatorie lipsa.")
    return BigDecimal(unicode(value))
def equal(a, b):
    return number(a).compareTo(number(b)) == 0
def destination_site(line, site, receipts):
    declared = text(line.get("TOSITEID"))
    if declared:
        return declared
    found = set(text(r.get("SITEID")) for r in receipts if ident(r, "INVUSELINEID") == ident(line, "INVUSELINEID") and not blank(r.get("SITEID")))
    if len(found) == 1:
        return list(found)[0]
    return site
def total(rows, field):
    result = ZERO
    for row in rows:
        result = result.add(number(row[field]))
    return result
def ident(row, field):
    return int(row[field])
def csv(values):
    return ",".join(str(int(value)) for value in values)
def rowmap(rows, key):
    result = dict((ident(row, key), row) for row in rows)
    require(len(result) == len(rows), "Chei duplicate: " + key)
    return result
def same_rows(before, after, key, ignored=()):
    a = rowmap(before, key)
    b = rowmap(after, key)
    require(set(a) == set(b), "Structura s-a schimbat pentru " + key)
    for value in a:
        require(dict((k, v) for k, v in a[value].items() if k not in ignored) ==
                dict((k, v) for k, v in b[value].items() if k not in ignored),
                "Rand modificat neasteptat: %s=%s" % (key, value))
def json_value(value):
    if isinstance(value, dict):
        result = JSONObject()
        for key in sorted(value):
            result.put(String(unicode(key)), json_value(value[key]))
        return result
    if isinstance(value, (list, tuple)):
        result = JSONArray()
        for child in value:
            result.add(json_value(child))
        return result
    return None if value is None else String(unicode(value))
def json_text(value):
    return unicode(json_value(value).serialize())
class Db2(object):
    def __init__(self, connection, writable=False):
        self.connection = connection
        self.writable = writable
    def prepare(self, sql, values):
        stmt = self.connection.prepareStatement(sql)
        try:
            stmt.setQueryTimeout(30)
            for i, value in enumerate(values):
                if value is None:
                    stmt.setNull(i + 1, Types.VARCHAR)
                elif isinstance(value, BigDecimal):
                    stmt.setBigDecimal(i + 1, value)
                elif isinstance(value, Timestamp):
                    stmt.setTimestamp(i + 1, value)
                else:
                    stmt.setString(i + 1, unicode(value))
            return stmt
        except:
            stmt.close()
            raise
    def check_parameters(self, sql, values):
        stmt = self.prepare(sql, values)
        try:
            metadata = stmt.getParameterMetaData()
            require(metadata.getParameterCount() == len(values), "Numar de parametri SQL neconform.")
            for i, value in enumerate(values):
                typename = unicode(metadata.getParameterTypeName(i + 1)).upper()
                maximum = metadata.getPrecision(i + 1)
                if value is not None and typename in ("CHAR", "VARCHAR", "GRAPHIC", "VARGRAPHIC") and maximum > 0:
                    require(len(unicode(value)) <= maximum,
                            "Parametrul %s depaseste %s(%s) pentru %s." %
                            (i + 1, typename, maximum, " ".join(sql.split()[:3])))
        finally:
            stmt.close()
    def query(self, sql, values=(), limit=MAX_ROWS):
        stmt = self.prepare(sql, values)
        rs = None
        try:
            rs = stmt.executeQuery()
            md = rs.getMetaData()
            names = [str(md.getColumnLabel(i)).upper() for i in range(1, md.getColumnCount() + 1)]
            result = []
            while rs.next():
                require(len(result) < limit, "Limita de citire depasita; nu se executa anularea.")
                result.append(dict((name, None if rs.getString(i + 1) is None else
                                    unicode(rs.getString(i + 1))) for i, name in enumerate(names)))
            return result
        finally:
            if rs is not None:
                rs.close()
            stmt.close()
    def write(self, sql, values, expected):
        require(self.writable, "Mod CHECK: scriere interzisa.")
        stmt = self.prepare(sql, values)
        try:
            changed = stmt.executeUpdate()
            require(changed == expected, "Numar de randuri modificat neasteptat: %s, asteptat %s."
                    % (changed, expected))
        finally:
            stmt.close()
    def next_id(self, name):
        require(self.writable, "Mod CHECK: secvente interzise.")
        require(name in ("INVLIFOFIFOCOSTSEQ", "INVUSESTATUSSEQ", "LONGDESCRIPTIONSEQ"),
                "Secventa nepermisa.")
        return int(self.query("SELECT NEXT VALUE FOR " + name + " AS ID FROM SYSIBM.SYSDUMMY1")[0]["ID"])
    def delete_rows(self, table, key, rows):
        for row in rows:
            self.write("DELETE FROM " + table + " WHERE " + key + "=? AND ROWSTAMP=?",
                       (number(row[key]), number(row["ROWSTAMP"])), 1)
def ids(values):
    return csv(sorted(set(int(v) for v in values))) if values else "-1"
def merge_rows(first, second, key):
    result = rowmap(first, key)
    for row in second:
        value = ident(row, key)
        require(value not in result or result[value] == row,
                "Date concurente schimbate la citire: " + key)
        result[value] = row
    return [result[k] for k in sorted(result)]
def locked(sql, lock):
    return sql + (" FOR UPDATE" if lock else "")
def location_filter(combinations):
    require(bool(combinations), "Documentul nu are combinatii articol/gestiune.")
    parts, values = [], []
    for item, itemset, site, location in sorted(set(tuple(c) for c in combinations)):
        parts.append("(ITEMNUM=? AND ITEMSETID=? AND SITEID=? AND LOCATION=?)")
        values.extend((item, itemset, site, location))
    return "(" + " OR ".join(parts) + ")", tuple(values)
def context(root):
    require(root is not None and root.getName() == "INVUSE", "Actiunea necesita un bon INVUSE salvat.")
    return dict(id=root.getLong("INVUSEID"), bon=root.getString("INVUSENUM"),
                site=root.getString("SITEID"))
def header_scope(header, ctx):
    require((ident(header, "INVUSEID"), text(header["INVUSENUM"]), text(header["SITEID"])) ==
            (ctx["id"], ctx["bon"], ctx["site"]), "Antetul nu corespunde bonului deschis.")
    require(text(header["STATUS"]) in ("SHIPPED", "COMPLETE"),
            "Bonul nu este SHIPPED/COMPLETE; status invalid.")
    require(text(header["USETYPE"]) == "TRANSFER", "CXCANTRAN anuleaza numai INVUSE.USETYPE=TRANSFER.")
    require(text(header["RECEIPTS"]) in ("NONE", "COMPLETE"),
            "RECEIPTS=%s neacoperit. Sunt permise NONE sau COMPLETE." % text(header["RECEIPTS"]))
    require(not blank(header["FROMSTORELOC"]) and not blank(header["ORGID"]), "Antet fara gestiune sursa/organizatie.")
def collect(db, ctx, lock=False, scope=None):
    data = {}
    headers = db.query(locked("SELECT * FROM INVUSE WHERE INVUSEID=?", lock), (ctx["id"],))
    require(len(headers) == 1, "Antet lipsa sau duplicat.")
    data["header"] = headers[0]
    if scope is None:
        header_scope(headers[0], ctx)
    h = data["header"]
    data["lines"] = db.query(locked("SELECT * FROM INVUSELINE WHERE INVUSENUM=? AND SITEID=?", lock),
                             (ctx["bon"], ctx["site"]))
    if scope is None:
        require(0 < len(data["lines"]) <= MAX_LINES, "Bon fara linii sau cu peste %s linii." % MAX_LINES)
        scope = dict(line_ids=sorted(ident(r, "INVUSELINEID") for r in data["lines"]))
    lids = ids(scope["line_ids"])
    data["splits"] = db.query(locked("SELECT * FROM INVUSELINESPLIT WHERE INVUSELINEID IN (" + lids +
        ") OR (INVUSENUM=? AND SITEID=?)", lock), (ctx["bon"], ctx["site"]))
    base_mtr = db.query(locked("SELECT * FROM MATRECTRANS WHERE INVUSEID=? OR INVUSELINEID IN (" + lids + ")", lock),
                        (ctx["id"],))
    base_ship = db.query(locked("SELECT * FROM SHIPMENT WHERE INVUSENUM=? AND FROMSITEID=?", lock),
                         (ctx["bon"], ctx["site"]))
    shipids = sorted(set([ident(r, "SHIPMENTID") for r in base_ship] + scope.get("ship_ids", [])))
    data["shiplines"] = db.query(locked("SELECT * FROM SHIPMENTLINE WHERE SHIPMENTID IN (" + ids(shipids) +
        ") OR INVUSELINEID IN (" + lids + ")", lock))
    shipids = sorted(set(shipids + [ident(r, "SHIPMENTID") for r in data["shiplines"]]))
    data["shipments"] = merge_rows(base_ship, db.query(locked("SELECT * FROM SHIPMENT WHERE SHIPMENTID IN (" +
        ids(shipids) + ")", lock)), "SHIPMENTID")
    snums = sorted(set(text(r["SHIPMENTNUM"]) for r in data["shipments"] if not blank(r["SHIPMENTNUM"])) |
                   set(scope.get("ship_nums", [])))
    mids = sorted(set([ident(r, "MATRECTRANSID") for r in base_mtr] + scope.get("mtr_ids", [])))
    sql = ("SELECT * FROM MATRECTRANS WHERE INVUSEID=? OR INVUSELINEID IN (" + lids +
           ") OR MATRECTRANSID IN (" + ids(mids) + ") OR RECEIPTREF IN (" + ids(mids) + ")")
    params = [ctx["id"]]
    if snums:
        sql += " OR (SHIPMENTNUM IN (" + ",".join("?" for _ in snums) + ") AND (SITEID=? OR FROMSITEID=?))"
        params.extend(snums + [ctx["site"], ctx["site"]])
    data["mtr"] = merge_rows(base_mtr, db.query(locked(sql, lock), tuple(params)), "MATRECTRANSID")
    if "mtr_ids" not in scope:
        require(0 < len(data["mtr"]) <= MAX_MTR, "Miscari lipsa sau peste limita de %s." % MAX_MTR)
        scope.update(mtr_ids=sorted(ident(r, "MATRECTRANSID") for r in data["mtr"]),
                     ship_ids=shipids, ship_nums=snums,
                     shipline_ids=sorted(ident(r, "SHIPMENTLINEID") for r in data["shiplines"]))
        transfers = [r for r in data["mtr"] if text(r["ISSUETYPE"]) == "SHIPTRANSFER"]
        receipts_rows = [r for r in data["mtr"] if text(r["ISSUETYPE"]) == "SHIPRECEIPT"]
        return_rows = [r for r in data["mtr"] if text(r["ISSUETYPE"]) == "SHIPRETURN"]
        transfer_rows = [r for r in data["mtr"] if text(r["ISSUETYPE"]) == "TRANSFER"]
        direct = (not transfers and not receipts_rows and not return_rows and bool(transfer_rows))
        holding_rows = [] if direct else transfer_rows
        require(len(transfers) + len(receipts_rows) + len(return_rows) + len(transfer_rows) == len(data["mtr"]),
                "Exista tip MATRECTRANS neacoperit (doar SHIPTRANSFER/SHIPRECEIPT/SHIPRETURN/TRANSFER).")
        require(transfers or direct,
                "Nu exista expediere SHIPTRANSFER si nici transfer intern TRANSFER.")
        require(all(ident(r, "INVUSEID") == ctx["id"] for r in transfers + receipts_rows + (transfer_rows if direct else [])),
                "Exista o miscare MATRECTRANS a altui bon.")
        require(all(blank(r.get("INVUSEID")) or ident(r, "INVUSEID") == ctx["id"] for r in holding_rows),
                "TRANSFER holding apartine altui bon.")
        if not direct:
            require(all(text(r.get("FROMSITEID")) == ctx["site"] for r in transfers + receipts_rows + return_rows),
                    "FROMSITEID difera de site-ul bonului.")
        else:
            require(all(text(r.get("FROMSITEID")) == ctx["site"] or blank(r.get("FROMSITEID")) for r in transfer_rows),
                    "FROMSITEID difera de site-ul bonului pe TRANSFER intern.")
        scope["direct"] = direct
        if direct:
            require(not data["shipments"] and not data["shiplines"],
                    "Transfer intern nu trebuie sa aiba SHIPMENT/SHIPMENTLINE.")
        elif text(h["RECEIPTS"]) == "NONE":
            require(not receipts_rows and not return_rows and not holding_rows,
                    "RECEIPTS=NONE dar exista SHIPRECEIPT, SHIPRETURN sau TRANSFER holding.")
        else:
            require(len(receipts_rows) == len(transfers),
                    "RECEIPTS=COMPLETE dar SHIPRECEIPT (%s) difera de SHIPTRANSFER (%s)."
                    % (len(receipts_rows), len(transfers)))
            require(not return_rows or len(return_rows) == len(receipts_rows),
                    "Returul nu acopera exact receptiile: %s SHIPRETURN, %s SHIPRECEIPT."
                    % (len(return_rows), len(receipts_rows)))
            require(not holding_rows or len(holding_rows) == len(receipts_rows),
                    "TRANSFER holding (%s) nu acopera exact receptiile (%s)."
                    % (len(holding_rows), len(receipts_rows)))
        require(all(not blank(r.get("ACTUALDATE")) and not blank(r.get("TRANSDATE")) for r in data["mtr"]),
                "O miscare nu are data documentului/postarii.")
        itemsets = set(text(r["ITEMSETID"]) for r in data["lines"])
        require(len(itemsets) == 1 and None not in itemsets, "Document cu ITEMSET lipsa sau multiplu.")
        combinations = set()
        for line in data["lines"]:
            require(not blank(line["FROMSTORELOC"]) and not blank(line["TOSTORELOC"]), "Linie fara ruta completa.")
            to_site = text(line.get("TOSITEID")) or ctx["site"]
            combinations.add((text(line["ITEMNUM"]), text(line["ITEMSETID"]), ctx["site"], text(line["FROMSTORELOC"])))
            combinations.add((text(line["ITEMNUM"]), text(line["ITEMSETID"]), to_site, text(line["TOSTORELOC"])))
        for rec in receipts_rows + holding_rows:
            if blank(rec.get("TOSTORELOC")) or blank(rec.get("ITEMNUM")):
                continue
            rec_site = text(rec.get("SITEID")) or ctx["site"]
            combinations.add((text(rec["ITEMNUM"]), text(rec.get("ITEMSETID")) or list(itemsets)[0], rec_site, text(rec["TOSTORELOC"])))
            if not blank(rec.get("FROMSTORELOC")):
                from_site = text(rec.get("FROMSITEID")) or rec_site
                combinations.add((text(rec["ITEMNUM"]), text(rec.get("ITEMSETID")) or list(itemsets)[0], from_site, text(rec["FROMSTORELOC"])))
        scope.update(itemset=list(itemsets)[0], items=sorted(set(text(r["ITEMNUM"]) for r in data["lines"])),
                     combinations=sorted(combinations),
                     cost_pairs=sorted(set((text(r["ITEMNUM"]), unicode(number(r["UNITCOST"]))) for r in data["mtr"])),
                     actual_max=max(r["ACTUALDATE"] or "" for r in data["mtr"]),
                     post_max=max(r["TRANSDATE"] or "" for r in data["mtr"]))
    mids = ids(scope["mtr_ids"])
    data["scope"] = scope
    data["journal"] = db.query(locked("SELECT * FROM CXSTOCURI WHERE CXREFMBO='MATRECTRANS' AND CXREFID IN (" + mids + ")", lock))
    if "cx_ids" not in scope:
        scope["cx_ids"] = sorted(ident(r, "CXSTOCURIID") for r in data["journal"])
    data["matuse"] = db.query("SELECT * FROM MATUSETRANS WHERE INVUSEID=? OR INVUSELINEID IN (" + lids + ")", (ctx["id"],))
    data["assettrans"] = db.query("SELECT * FROM ASSETTRANS WHERE MATRECTRANSID IN (" + mids + ")")
    data["invtrans"] = db.query("SELECT * FROM INVTRANS WHERE MATRECTRANSID IN (" + mids + ")")
    it_ids = [ident(r, "INVTRANSID") for r in data["invtrans"]]
    data["invtrans_journal"] = db.query(locked(
        "SELECT * FROM CXSTOCURI WHERE CXREFMBO='INVTRANS' AND CXREFID IN (" + ids(it_ids) + ")", lock)) if it_ids else []
    data["folosinta"] = db.query("SELECT * FROM CXFOLOSINTA WHERE "
        "(CXREFMBO='MATRECTRANS' AND CXREFID IN (" + mids + ")) OR "
        "(CXREFMBOTO='MATRECTRANS' AND CXREFIDTO IN (" + mids + ")) OR "
        "(CXREFMBO='INVUSELINE' AND CXREFID IN (" + lids + ")) OR "
        "(CXREFMBOTO='INVUSELINE' AND CXREFIDTO IN (" + lids + "))")
    dest_fol = [ident(r, "CXFOLOSINTAID") for r in data["folosinta"] if text(r.get("CXREFMBO")) == "MATRECTRANS"]
    if dest_fol:
        parents = db.query("SELECT * FROM CXFOLOSINTA WHERE CXREFMBOTO='CXFOLOSINTA' AND CXREFIDTO IN (" +
                           ids(dest_fol) + ")")
        data["folosinta"] = merge_rows(data["folosinta"], parents, "CXFOLOSINTAID")
    col = db.query("SELECT ATTRIBUTENAME FROM MAXATTRIBUTE WHERE OBJECTNAME='INVRESERVE' "
                   "AND ATTRIBUTENAME='INVUSELINEID' AND PERSISTENT=1")
    data["reservations"] = db.query("SELECT * FROM INVRESERVE WHERE INVUSELINEID IN (" + lids + ")") if col else []
    data["workflow"] = db.query("SELECT * FROM WFASSIGNMENT WHERE OWNERTABLE='INVUSE' AND OWNERID=? AND ASSIGNSTATUS='ACTIVE'", (ctx["id"],))
    owner_tests = [("INVUSELINE", scope["line_ids"]), ("MATRECTRANS", scope["mtr_ids"]),
                   ("SHIPMENT", scope["ship_ids"]), ("SHIPMENTLINE", scope["shipline_ids"]),
                   ("INVTRANS", [ident(r, "INVTRANSID") for r in data["invtrans"]]),
                   ("INVUSELINESPLIT", [ident(r, "INVUSELINESPLITID") for r in data["splits"]])]
    if "split_ids" not in scope:
        scope["split_ids"] = sorted(ident(r, "INVUSELINESPLITID") for r in data["splits"])
    owner_tests[-1] = ("INVUSELINESPLIT", scope["split_ids"])
    tests = ["(OWNERTABLE='" + table + "' AND OWNERID IN (" + ids(keys) + "))" for table, keys in owner_tests]
    data["line_links"] = db.query("SELECT * FROM DOCLINKS WHERE " + " OR ".join(tests))
    loc_sql, loc_values = location_filter(scope["combinations"])
    item_placeholders = ",".join("?" for _ in scope["items"])
    item_values = (scope["itemset"],) + tuple(scope["items"])
    data["items"] = db.query("SELECT * FROM ITEM WHERE ITEMSETID=? AND ITEMNUM IN (" + item_placeholders + ")", item_values)
    data["inventories"] = db.query(locked("SELECT * FROM INVENTORY WHERE " + loc_sql, lock), loc_values)
    data["balances"] = db.query(locked("SELECT * FROM INVBALANCES WHERE " + loc_sql, lock), loc_values)
    data["fifo"] = db.query(locked("SELECT * FROM INVLIFOFIFOCOST WHERE " + loc_sql +
        " OR (REFOBJECT='MATRECTRANS' AND REFOBJECTID IN (" + mids + ")) "
        "OR (REFOBJECT='INVUSELINE' AND REFOBJECTID IN (" + lids + "))", lock), loc_values)
    loc_pairs = sorted(set((c[2], c[3]) for c in scope["combinations"]))
    loc_parts, loc_values = [], []
    for loc_site, loc_name in loc_pairs:
        loc_parts.append("(SITEID=? AND LOCATION=?)")
        loc_values.extend((loc_site, loc_name))
    data["locations"] = db.query("SELECT * FROM LOCATIONS WHERE " + " OR ".join(loc_parts), tuple(loc_values))
    data["transfers"] = [r for r in data["mtr"] if text(r["ISSUETYPE"]) == "SHIPTRANSFER"]
    data["receipts"] = [r for r in data["mtr"] if text(r["ISSUETYPE"]) == "SHIPRECEIPT"]
    data["returns"] = [r for r in data["mtr"] if text(r["ISSUETYPE"]) == "SHIPRETURN"]
    transfer_all = [r for r in data["mtr"] if text(r["ISSUETYPE"]) == "TRANSFER"]
    data["direct"] = bool(scope.get("direct")) or (
        not data["transfers"] and not data["receipts"] and not data["returns"] and bool(transfer_all))
    data["direct_moves"] = transfer_all if data["direct"] else []
    data["holding"] = [] if data["direct"] else transfer_all
    rot_names = sorted(set(text(r.get("ROTASSETNUM")) for r in data["mtr"] if not blank(r.get("ROTASSETNUM"))))
    rot_sites = sorted(set([ctx["site"]] + [text(r.get("SITEID")) or ctx["site"] for r in data["mtr"]] +
                           [text(r.get("TOSITEID")) or ctx["site"] for r in data["lines"]]))
    if rot_names:
        data["assets"] = db.query("SELECT * FROM ASSET WHERE ASSETNUM IN (" + ",".join("?" for _ in rot_names) +
            ") AND SITEID IN (" + ",".join("?" for _ in rot_sites) + ")", tuple(rot_names) + tuple(rot_sites))
        data["asset_history"] = db.query("SELECT ASSETTRANSID, ASSETNUM, SITEID, FROMLOC, TOLOC, TRANSTYPE, MATRECTRANSID "
            "FROM ASSETTRANS WHERE ASSETNUM IN (" + ",".join("?" for _ in rot_names) + ")", tuple(rot_names))
        data["origin_mtr"] = db.query("SELECT MATRECTRANSID, ITEMNUM, ROTASSETNUM, FROMSTORELOC, TOSTORELOC, SITEID, "
            "ISSUETYPE, INVUSEID, UNITCOST, QUANTITY FROM MATRECTRANS WHERE ROTASSETNUM IN (" +
            ",".join("?" for _ in rot_names) + ")", tuple(rot_names))
    else:
        data["assets"] = []
        data["asset_history"] = []
        data["origin_mtr"] = []
    cost_tests = " OR ".join("(ITEMNUM=? AND UNITCOST=?)" for _ in scope["cost_pairs"])
    cost_values = tuple(v for item, price in scope["cost_pairs"] for v in (item, number(price)))
    data["proof_mtr"] = db.query(locked("SELECT * FROM MATRECTRANS WHERE ITEMSETID=? AND SITEID=? AND TOSTORELOC=? "
        "AND ISSUETYPE IN ('RECEIPT','SHIPRECEIPT','TRANSFER') AND (" + cost_tests + ") "
        "AND (ACTUALDATE IS NULL OR ACTUALDATE<=?) AND (TRANSDATE IS NULL OR TRANSDATE<=?)", lock),
        (scope["itemset"], ctx["site"], h["FROMSTORELOC"]) + cost_values +
        (Timestamp.valueOf(scope["actual_max"]), Timestamp.valueOf(scope["post_max"])))
    pids = ids([ident(r, "MATRECTRANSID") for r in data["proof_mtr"]])
    data["proof_children"] = db.query(locked("SELECT * FROM MATRECTRANS WHERE RECEIPTREF IN (" + pids + ")", lock))
    proof_bons = ids([ident(r, "INVUSEID") for r in data["proof_mtr"] if not blank(r.get("INVUSEID"))])
    data["proof_headers"] = db.query("SELECT * FROM INVUSE WHERE INVUSEID IN (" + proof_bons + ")")
    data["proof_initial"] = db.query(locked("SELECT * FROM CXSTOCURI WHERE SITEID=? AND ORGID=? AND LOCATION=? "
        "AND CXREF='INITIAL' AND (" + cost_tests + ")", lock), (ctx["site"], h["ORGID"], h["FROMSTORELOC"]) + cost_values)
    data["proof_fifo"] = db.query(locked("SELECT * FROM INVLIFOFIFOCOST WHERE REFOBJECT='MATRECTRANS' AND REFOBJECTID IN (" + pids + ")", lock))
    data["inventory_sets"] = db.query("SELECT INVENTORYID,ITEMNUM,ITEMSETID,SITEID,LOCATION FROM INVENTORY "
        "WHERE SITEID=? AND LOCATION=? AND ITEMNUM IN (" + item_placeholders + ")",
        (ctx["site"], h["FROMSTORELOC"]) + tuple(scope["items"]))
    data["status_history"] = db.query("SELECT * FROM INVUSESTATUS WHERE INVUSENUM=? AND SITEID=?", (ctx["bon"], ctx["site"]))
    ld_tests = ["(LDOWNERTABLE='" + table + "' AND LDKEY IN (" + ids(keys) + "))" for table, keys in owner_tests]
    ld_tests.append("(LDOWNERTABLE='CXSTOCURI' AND LDKEY IN (" + ids(scope["cx_ids"]) + "))")
    data["child_ld"] = db.query(locked("SELECT * FROM LONGDESCRIPTION WHERE " + " OR ".join(ld_tests), lock))
    data["header_ld"] = db.query(locked("SELECT * FROM LONGDESCRIPTION WHERE LDOWNERTABLE='INVUSE' "
        "AND LDOWNERCOL='DESCRIPTION' AND LDKEY=?", lock), (ctx["id"],))
    data["columns"] = db.query("SELECT TABNAME,COLNAME,TYPENAME,LENGTH,SCALE FROM SYSCAT.COLUMNS "
        "WHERE TABSCHEMA=CURRENT SCHEMA AND TABNAME='MATRECTRANS' AND COLNAME='LINECOST'")
    return data
def match_splits(data):
    splits = rowmap(data["splits"], "INVUSELINESPLITID")
    move_rows = data["direct_moves"] if data.get("direct") else data["transfers"]
    moves = rowmap(move_rows, "MATRECTRANSID")
    if not splits:
        return {}
    result, used = {}, set()
    for mid, row in moves.items():
        lid = ident(row, "INVUSELINEID")
        if not blank(row.get("INVUSELINESPLITID")):
            sid = ident(row, "INVUSELINESPLITID")
            require(sid in splits, "Splitul explicit lipseste pentru MTR %s." % mid)
            require(ident(splits[sid], "INVUSELINEID") == lid and
                    all(text(splits[sid].get(k)) == text(row.get(k)) for k in ("ITEMNUM", "ITEMSETID", "FROMSTORELOC")),
                    "Splitul explicit nu e pe linia MTR %s." % mid)
            result[mid] = sid
            used.add(sid)
            continue
        choices = [sid for sid, split in splits.items()
                   if ident(split, "INVUSELINEID") == lid and sid not in used and
                   all(text(split.get(k)) == text(row.get(k)) for k in ("ITEMNUM", "ITEMSETID", "FROMSTORELOC")) and
                   equal(split["QUANTITY"], row["QUANTITY"])]
        if len(choices) == 1:
            result[mid] = choices[0]
            used.add(choices[0])
    return result
def match_shipments(data, split_map):
    if data.get("direct"):
        require(not data["shipments"] and not data["shiplines"],
                "Transfer intern nu trebuie sa aiba expediere.")
        return {}
    shipments = rowmap(data["shipments"], "SHIPMENTID")
    require(bool(shipments), "Expedierea lipseste.")
    groups = {}
    for sl in data["shiplines"]:
        sid = ident(sl, "SHIPMENTID")
        require(sid in shipments, "Linie cu expediere inexistenta.")
        require(text(sl["SHIPMENTNUM"]) == text(shipments[sid]["SHIPMENTNUM"]), "Numar de expediere neconform.")
        key = ident(sl, "SHIPMENTLINEID")
        groups[key] = dict(row=sl, moves=[])
    require(set(ident(g["row"], "SHIPMENTID") for g in groups.values()) == set(shipments),
            "Exista antet de expediere fara linii.")
    for row in data["transfers"]:
        mid, lid = ident(row, "MATRECTRANSID"), ident(row, "INVUSELINEID")
        eligible = [key for key, g in groups.items() if ident(g["row"], "INVUSELINEID") == lid and not g["moves"]]
        if not blank(row.get("SHIPMENTNUM")):
            eligible = [key for key in eligible if text(groups[key]["row"]["SHIPMENTNUM"]) == text(row["SHIPMENTNUM"])]
        qty_ok = [key for key in eligible if equal(groups[key]["row"]["SHIPPEDQTY"], row["QUANTITY"])]
        if qty_ok:
            eligible = qty_ok
        if mid in split_map:
            split_ok = [key for key in eligible if not blank(groups[key]["row"].get("INVUSELINESPLITID")) and
                        ident(groups[key]["row"], "INVUSELINESPLITID") == split_map[mid]]
            if len(split_ok) == 1:
                eligible = split_ok
        require(len(eligible) == 1, "Expediere lipsa/ambigua pentru MTR %s." % mid)
        groups[eligible[0]]["moves"].append(row)
    for key, group in groups.items():
        require(group["moves"] and equal(total(group["moves"], "QUANTITY"), group["row"]["SHIPPEDQTY"]),
                "Cantitatea expedierii nu corespunde miscarilor pentru SHIPMENTLINE %s." % key)
        anchor = group["row"].get("INVUSELINESPLITID")
        if not blank(anchor):
            require(any(ident(r, "INVUSELINEID") == ident(group["row"], "INVUSELINEID") for r in group["moves"]),
                    "Splitul de ancorare al expedierii nu e pe linia miscarilor.")
    return groups

def _ext_fill_plan(run_ctx, data, plan, moves, lines, source, site, org, received, direct):
    from java.util import HashMap
    ctxmap = HashMap()
    ctxmap.put("ext_action", "fill_plan")
    ctxmap.put("run_ctx", run_ctx)
    ctxmap.put("data", data)
    ctxmap.put("plan", plan)
    ctxmap.put("moves", moves)
    ctxmap.put("lines", lines)
    ctxmap.put("source", source)
    ctxmap.put("site", site)
    ctxmap.put("org", org)
    ctxmap.put("received", bool(received))
    ctxmap.put("direct", bool(direct))
    service.invokeScript("CXCANTRANEXT", ctxmap)


def validate(data, ctx):
    h, scope = data["header"], data["scope"]
    header_scope(h, ctx)
    lines = rowmap(data["lines"], "INVUSELINEID")
    direct = bool(data.get("direct"))
    move_rows = data["direct_moves"] if direct else data["transfers"]
    moves = rowmap(move_rows, "MATRECTRANSID")
    require(bool(lines) and bool(moves), "Fara linii/miscari.")
    for key in ("matuse", "reservations", "workflow", "line_links"):
        require(not data[key], "Dependente: " + key + ".")
    source, site, org = text(h["FROMSTORELOC"]), text(h["SITEID"]), text(h["ORGID"])
    received = text(h["RECEIPTS"]) == "COMPLETE"
    locations = dict(((text(r["SITEID"]), text(r["LOCATION"])), r) for r in data["locations"])
    require(len(locations) == len(set((c[2], c[3]) for c in scope["combinations"])),
            "Locatie lipsa/duplicata.")
    require(set(text(r["ITEMNUM"]) for r in data["items"]) == set(scope["items"]) and
            len(data["items"]) == len(scope["items"]), "Articol lipsa.")
    line_sites = set(text(r.get("TOSITEID")) or site for r in data["lines"])
    line_sites.update(text(r.get("SITEID")) for r in data["receipts"] if not blank(r.get("SITEID")))
    for sl in data["shipments"]:
        require(not direct, "Transfer intern nu trebuie sa aiba expediere.")
        require(text(sl["INVUSENUM"]) == ctx["bon"] and text(sl["FROMSITEID"]) == site and
                text(sl["SITEID"]) in line_sites | set([site]) and text(sl["ORGID"]) == org and
                text(sl["STATUS"]) in ("NEW", "COMP", "COMPLETE"),
                "Expediere neconforma.")
    for lid, line in lines.items():
        require(text(line["INVUSENUM"]) == ctx["bon"] and text(line["SITEID"]) == site and
                text(line["ITEMSETID"]) == scope["itemset"] and text(line["USETYPE"]) == "TRANSFER" and
                text(line["FROMSTORELOC"]) == source and text(line["TOSTORELOC"]) != source and
                number(line["QUANTITY"]).signum() > 0,
                "Linie neconforma %s." % lid)
        require(all(blank(line.get(k)) for k in ("REQUESTNUM", "FROMBIN", "FROMLOT", "FROMCONDITIONCODE")),
                "Linia %s bin/lot/rezervare." % lid)
        if direct:
            pass
        elif received and data["returns"]:
            require(equal(line.get("RECEIVEDQTY") or "0", line["QUANTITY"]) and
                    (blank(line.get("RETURNEDQTY")) or equal(line["RETURNEDQTY"], "0") or equal(line["RETURNEDQTY"], line["QUANTITY"])),
                    "Linia %s receptie/retur invalid." % lid)
        elif received:
            require(equal(line.get("RECEIVEDQTY") or "0", line["QUANTITY"]) and
                    (blank(line.get("RETURNEDQTY")) or equal(line["RETURNEDQTY"], "0")),
                    "Linia %s receptie/retur invalid." % lid)
        else:
            require(all(blank(line.get(k)) or equal(line[k], "0") for k in ("RECEIVEDQTY", "RETURNEDQTY")),
                    "Linia %s are receptii." % lid)
        selected = [r for r in moves.values() if ident(r, "INVUSELINEID") == lid]
        require(selected and equal(total(selected, "QUANTITY"), line["QUANTITY"]), "Qty linie/miscari: %s." % lid)
    scale_rows = data["columns"]
    require(len(scale_rows) == 1, "Scala LINECOST ambigua.")
    scale = ident(scale_rows[0], "SCALE")
    require(0 <= scale <= 8, "Scala LINECOST invalida.")
    for mid, move in moves.items():
        lid = ident(move, "INVUSELINEID")
        require(lid in lines and ident(move, "INVUSEID") == ctx["id"], "MTR strain.")
        line = lines[lid]
        to_site = destination_site(line, site, data["receipts"])
        if direct:
            require(text(move["ISSUETYPE"]) == "TRANSFER" and
                    text(move["ITEMNUM"]) == text(line["ITEMNUM"]) and text(move["ITEMSETID"]) == scope["itemset"] and
                    text(move.get("SITEID") or to_site) in (site, to_site) and
                    text(move.get("FROMSITEID") or site) == site and text(move["ORGID"]) == org and
                    text(move["FROMSTORELOC"]) == source and text(move["TOSTORELOC"]) == text(line["TOSTORELOC"]) and
                    number(move["QUANTITY"]).signum() > 0 and number(move["UNITCOST"]).signum() >= 0,
                    "MTR %s TRANSFER intern neconform." % mid)
        else:
            paired = [r for r in data["receipts"] if ident(r, "RECEIPTREF") == mid]
            ref_ok = blank(move.get("RECEIPTREF")) or (len(paired) == 1 and ident(move, "RECEIPTREF") == ident(paired[0], "MATRECTRANSID"))
            route_to = set([text(line["TOSTORELOC"])])
            if paired:
                route_to.add(text(paired[0]["TOSTORELOC"]))
            require(text(move["ISSUETYPE"]) == "SHIPTRANSFER" and ref_ok and
                    text(move["ITEMNUM"]) == text(line["ITEMNUM"]) and text(move["ITEMSETID"]) == scope["itemset"] and
                    text(move["SITEID"]) in (site, to_site) and text(move["FROMSITEID"]) == site and text(move["ORGID"]) == org and
                    text(move["FROMSTORELOC"]) == source and text(move["TOSTORELOC"]) in route_to and
                    number(move["QUANTITY"]).signum() > 0 and number(move["UNITCOST"]).signum() >= 0,
                    "MTR %s SHIPTRANSFER neconform." % mid)
        require(all(blank(move.get(k)) for k in ("FROMBIN", "FROMLOT", "FROMCONDITIONCODE")),
                "MTR %s are bin/lot/condition neacoperit." % mid)
        require(blank(move.get("CONSIGNMENT")) or equal(move["CONSIGNMENT"], "0"), "Consignatie.")
        require(blank(move.get("CXSENTEBS")) or equal(move["CXSENTEBS"], "0"), "MTR %s EBS." % mid)
        # ponytail: LOADEDCOST poate diferi de LINECOST (costuri incarcate Maximo); nu blocheaza anularea
        require(equal(move["CONVERSION"], "1") and not blank(move["RECEIVEDUNIT"]) and
                equal(move["ACTUALCOST"], move["UNITCOST"]),
                "Conv/pret MTR %s." % mid)
        expected = number(move["QUANTITY"]).multiply(number(move["UNITCOST"])).setScale(scale, RoundingMode.HALF_UP)
        require(equal(expected, move["LINECOST"]), "LINECOST neconform MTR %s." % mid)
    for split in data["splits"]:
        require(ident(split, "INVUSELINEID") in lines and text(split["INVUSENUM"]) == ctx["bon"] and
                text(split["SITEID"]) == site and text(split["ORGID"]) == org and all(blank(split.get(k)) for k in
                ("FROMBIN", "FROMLOT", "FROMCONDITIONCODE")) and
                (blank(split.get("RETURNQTY")) or equal(split["RETURNQTY"], "0") or
                 (bool(data["returns"]) and equal(split["RETURNQTY"], split["QUANTITY"]))),
                "Split neconform.")
    split_map = match_splits(data)
    groups = match_shipments(data, split_map)
    for group in groups.values():
        row, line = group["row"], lines[ident(group["row"], "INVUSELINEID")]
        to_site = destination_site(line, site, data["receipts"])
        ship_to = set([text(line["TOSTORELOC"])])
        for rec in data["receipts"]:
            if ident(rec, "INVUSELINEID") == ident(line, "INVUSELINEID"):
                ship_to.add(text(rec["TOSTORELOC"]))
        require(text(row["SITEID"]) in (site, to_site) and text(row["FROMSITEID"]) == site and text(row["ORGID"]) == org and
                text(row["FROMSTORELOC"]) == source and text(row["TOSTORELOC"]) in ship_to and
                text(row["ITEMNUM"]) == text(line["ITEMNUM"]) and text(row["ITEMSETID"]) == scope["itemset"] and
                blank(row.get("RECTRANSID")), "SHIPMENTLINE neconforma.")
    for mid, move in moves.items():
        related = [r for r in data["journal"] if ident(r, "CXREFID") == mid]
        if direct:
            require(1 <= len(related) <= 2, "Jurnal CXSTOCURI neconform pentru TRANSFER %s." % mid)
            for row in related:
                require(text(row.get("CXREF")) in ("TRANSFER", "MATRECTRANS") and
                        text(row["ITEMNUM"]) == text(move["ITEMNUM"]) and
                        equal(row["UNITCOST"], move["UNITCOST"]),
                        "Jurnal neconform %s; neconform" % mid)
        else:
            require(len(related) <= 1, "Jurnal duplicat MTR %s." % mid)
            for row in related:
                require(text(row["CXREF"]) == "SHIPTRANSFER" and text(row["ITEMNUM"]) == text(move["ITEMNUM"]) and
                        text(row["SITEID"]) == site and text(row["LOCATION"]) == source and
                        equal(row["UNITCOST"], move["UNITCOST"]) and
                        number(row["CXQTY"]).add(number(move["QUANTITY"])).signum() == 0,
                        "Jurnal neconform %s; neconform" % mid)
    if not received and not direct:
        require(not [r for r in data["fifo"] if
            (text(r.get("REFOBJECT")) == "MATRECTRANS" and not blank(r.get("REFOBJECTID")) and ident(r, "REFOBJECTID") in moves) or
            (text(r.get("REFOBJECT")) == "INVUSELINE" and not blank(r.get("REFOBJECTID")) and ident(r, "REFOBJECTID") in lines)],
            "FIFO pe expedieri; neacoperit.")
    plan = dict(restoration=[], balances=[], fifo_moves=[], assets=[], reopen=[], folosinta_close=[],
                assettrans_delete=[], value=unicode(total(move_rows, "LINECOST")), split_map=split_map,
                received=received, returned=bool(data["returns"]), direct=direct)
    _ext_fill_plan(ctx, data, plan, moves, lines, source, site, org, received, direct)
    plan["marker"] = "CXCANTRAN_%s_%s_%s_%s_V3" % (ctx["id"], min(moves), max(moves), len(moves))
    require(not any(plan["marker"] in (r.get("LDTEXT") or "") for r in data["header_ld"]),
            "Audit deja prezent.")
    return plan
def audit_document(data, plan, restored, user, operation_id):
    language = text(data["header"].get("LANGCODE")) or "RO"
    choices = [r for r in data["header_ld"] if text(r["LANGCODE"]) == language]
    require(len(choices) <= 1, "Descriere lunga antet duplicata pentru limba bonului.")
    old = (choices[0].get("LDTEXT") or "") if choices else ""
    before = dict(data)
    before["header_ld"] = [dict((k, v) for k, v in r.items() if k != "LDTEXT") for r in data["header_ld"]]
    payload = dict(marker=plan["marker"], version=VERSION, operation=operation_id, user=user,
        final_status="CANCELLED", fifo_rule="MUTARE_LOCATIE_SAU_RECONSTRUCTIE_SursaUnica",
        new_fifo=restored, before=before, restoration_plan=plan,
        journal_followup="CURBAL: Check FIFO.")
    document = ((old + "\n") if old else "") + plan["marker"] + "_BEGIN\n" + json_text(payload) + "\n" + plan["marker"] + "_END"
    require(len(document) < MAX_AUDIT, "Audit peste limita pentru aceasta operatie.")
    return document, language, choices
def status_memo(operation_id):
    value = "CXCANTRAN " + VERSION + "; op=" + operation_id + "; CANCELLED"
    require(len(value) <= 50, "Nota de status depaseste limita MEMO(50).")
    return value
def kept_child(row, plan):
    kept = set(ident(r, "INVTRANSID") for r in plan.get("invtrans_keep", []))
    return text(row.get("LDOWNERTABLE")) == "INVTRANS" and not blank(row.get("LDKEY")) and ident(row, "LDKEY") in kept
def apply(db, ctx, data, plan, user, operation_id):
    restored = []
    for move in plan.get("fifo_moves", []):
        # ponytail: UNITCOST din plan (CXSTOCURI) cand ship/rcpt diferau
        if move.get("UNITCOST") is not None and move.get("REFOBJECTID"):
            db.write("UPDATE INVLIFOFIFOCOST SET LOCATION=?, SITEID=?, UNITCOST=?, REFOBJECT='MATRECTRANS', REFOBJECTID=? "
                     "WHERE INVLIFOFIFOCOSTID=? AND LOCATION=? AND SITEID=? AND ROWSTAMP=?",
                     (move["LOCATION"], move["SITEID"], number(move["UNITCOST"]), move["REFOBJECTID"], move["ID"],
                      move["FROM_LOCATION"], move["FROM_SITE"], number(move["ROWSTAMP"])), 1)
        elif move.get("UNITCOST") is not None:
            db.write("UPDATE INVLIFOFIFOCOST SET LOCATION=?, SITEID=?, UNITCOST=? WHERE INVLIFOFIFOCOSTID=? "
                     "AND LOCATION=? AND SITEID=? AND ROWSTAMP=?",
                     (move["LOCATION"], move["SITEID"], number(move["UNITCOST"]), move["ID"],
                      move["FROM_LOCATION"], move["FROM_SITE"], number(move["ROWSTAMP"])), 1)
        elif move.get("REFOBJECTID"):
            db.write("UPDATE INVLIFOFIFOCOST SET LOCATION=?, SITEID=?, REFOBJECT='MATRECTRANS', REFOBJECTID=? "
                     "WHERE INVLIFOFIFOCOSTID=? AND LOCATION=? AND SITEID=? AND ROWSTAMP=?",
                     (move["LOCATION"], move["SITEID"], move["REFOBJECTID"], move["ID"],
                      move["FROM_LOCATION"], move["FROM_SITE"], number(move["ROWSTAMP"])), 1)
        else:
            db.write("UPDATE INVLIFOFIFOCOST SET LOCATION=?, SITEID=? WHERE INVLIFOFIFOCOSTID=? "
                     "AND LOCATION=? AND SITEID=? AND ROWSTAMP=?",
                     (move["LOCATION"], move["SITEID"], move["ID"], move["FROM_LOCATION"], move["FROM_SITE"], number(move["ROWSTAMP"])), 1)
    for asset in plan.get("assets", []):
        db.write("UPDATE ASSET SET LOCATION=?, SITEID=? WHERE ASSETNUM=? AND SITEID=? AND LOCATION=?",
                 (asset["LOCATION"], asset["SITEID"], asset["ASSETNUM"], asset["FROM_SITE"], asset["FROM_LOCATION"]), 1)
    for row in plan["restoration"]:
        new_id = db.next_id("INVLIFOFIFOCOSTSEQ")
        db.write("INSERT INTO INVLIFOFIFOCOST (INVLIFOFIFOCOSTID, ORGID, ITEMNUM, ITEMSETID, SITEID, "
            "LOCATION, COSTTYPE, COSTDATE, QUANTITY, UNITCOST, CONDITIONCODE, CONDRATE, REFOBJECT, REFOBJECTID, CONTENTUID) "
            "VALUES (?,?,?,?,?,?,'FIFO',?,?,?,NULL,100,?,?,HEX(GENERATE_UNIQUE()))",
            (new_id, row["ORGID"], row["ITEMNUM"], row["ITEMSETID"], row["SITEID"], row["LOCATION"],
             Timestamp.valueOf(row["COSTDATE"]), number(row["QUANTITY"]), number(row["UNITCOST"]),
             row["REFOBJECT"], row["REFOBJECTID"]), 1)
        restored.append(dict(ID=new_id, RESTORATION=row))
    for change in plan["balances"]:
        row = rowmap(data["balances"], "INVBALANCESID")[change["ID"]]
        db.write("UPDATE INVBALANCES SET CURBAL=CURBAL+? WHERE INVBALANCESID=? AND ROWSTAMP=? AND CURBAL+?>=0",
                 (number(change["QUANTITY"]), change["ID"], number(row["ROWSTAMP"]), number(change["QUANTITY"])), 1)
    document, language, choices = audit_document(data, plan, restored, user, operation_id)
    if choices:
        db.write("UPDATE LONGDESCRIPTION SET LDTEXT=? WHERE LONGDESCRIPTIONID=? AND ROWSTAMP=?",
                 (document, number(choices[0]["LONGDESCRIPTIONID"]), number(choices[0]["ROWSTAMP"])), 1)
    else:
        db.write("INSERT INTO LONGDESCRIPTION (LONGDESCRIPTIONID, LDKEY, LDOWNERTABLE, LDOWNERCOL, LDTEXT, LANGCODE, CONTENTUID) "
            "VALUES (?,?,'INVUSE','DESCRIPTION',?,?,HEX(GENERATE_UNIQUE()))",
            (db.next_id("LONGDESCRIPTIONSEQ"), ctx["id"], document, language), 1)
    for row in plan.get("reopen", []):
        db.write("UPDATE CXFOLOSINTA SET CXLADATA=NULL, CXREFMBOTO=NULL, CXREFIDTO=NULL "
                 "WHERE CXFOLOSINTAID=? AND ROWSTAMP=?", (ident(row, "CXFOLOSINTAID"), number(row["ROWSTAMP"])), 1)
    for row in plan.get("folosinta_close", []):
        db.write("UPDATE CXFOLOSINTA SET CXLADATA=CURRENT TIMESTAMP, CXREFMBO=NULL, CXREFID=NULL, "
                 "CXREFMBOTO=NULL, CXREFIDTO=NULL WHERE CXFOLOSINTAID=? AND ROWSTAMP=? AND CXLADATA IS NULL",
                 (ident(row, "CXFOLOSINTAID"), number(row["ROWSTAMP"])), 1)
    for table, key, rows in (
        ("ASSETTRANS", "ASSETTRANSID", plan.get("assettrans_delete", [])),
        ("LONGDESCRIPTION", "LONGDESCRIPTIONID", [r for r in data["child_ld"] if not kept_child(r, plan)]),
        ("SHIPMENTLINE", "SHIPMENTLINEID", data["shiplines"]),
        ("SHIPMENT", "SHIPMENTID", data["shipments"]),
        ("INVLIFOFIFOCOST", "INVLIFOFIFOCOSTID", plan.get("fifo_delete", [])),
        ("CXSTOCURI", "CXSTOCURIID", data["journal"]),
        ("INVTRANS", "INVTRANSID", [r for r in data["invtrans"] if ident(r, "INVTRANSID") not in
            set(ident(k, "INVTRANSID") for k in plan.get("invtrans_keep", []))]),
        ("MATRECTRANS", "MATRECTRANSID", data["mtr"]),
        ("INVUSELINESPLIT", "INVUSELINESPLITID", data["splits"])):
        db.delete_rows(table, key, rows)
    db.write("INSERT INTO INVUSESTATUS (INVUSESTATUSID, INVUSENUM, SITEID, ORGID, STATUS, CHANGEBY, CHANGEDATE, MEMO) "
        "VALUES (?,?,?,?,'CANCELLED',?,CURRENT TIMESTAMP,?)",
        (db.next_id("INVUSESTATUSSEQ"), ctx["bon"], ctx["site"], data["header"]["ORGID"], user, status_memo(operation_id)), 1)
    db.write("UPDATE INVUSE SET STATUS='CANCELLED', STATUSDATE=CURRENT TIMESTAMP, CHANGEBY=?, CHANGEDATE=CURRENT TIMESTAMP, "
        "HASLD=1 WHERE INVUSEID=? AND STATUS IN ('SHIPPED','COMPLETE') AND ROWSTAMP=?",
        (user, ctx["id"], number(data["header"]["ROWSTAMP"])), 1)
    return restored
class SqlPlan(object):
    def __init__(self):
        self.counter = -1
        self.statements = []
    def next_id(self, name):
        self.counter -= 1
        return self.counter
    def write(self, sql, values, expected):
        self.statements.append((sql, values))
    def delete_rows(self, table, key, rows):
        for row in rows:
            self.write("DELETE FROM " + table + " WHERE " + key + "=? AND ROWSTAMP=?",
                       (number(row[key]), number(row["ROWSTAMP"])), 1)
def preflight(db, ctx, data, plan, user, operation_id):
    collector = SqlPlan()
    apply(collector, ctx, data, plan, user, operation_id)
    for sql, values in collector.statements:
        db.check_parameters(sql, values)
def verify(db, ctx, before, plan, restored):
    after = collect(db, ctx, lock=True, scope=before["scope"])
    h = after["header"]
    require(text(h["STATUS"]) == "CANCELLED", "Control final antet esuat: statusul nu este CANCELLED.")
    same_rows(before["lines"], after["lines"], "INVUSELINEID")
    for key in ("splits", "mtr", "shipments", "shiplines", "journal", "matuse",
                "assettrans", "invtrans_journal", "folosinta", "reservations", "workflow", "line_links"):
        require(not after[key], "Efecte reziduale in " + key + "; se revine integral.")
    kept = set(ident(r, "INVTRANSID") for r in plan.get("invtrans_keep", []))
    require(set(ident(r, "INVTRANSID") for r in after["invtrans"]) == kept, "INVTRANS neasteptat dupa anulare.")
    same_rows([r for r in before["invtrans"] if ident(r, "INVTRANSID") in kept], after["invtrans"], "INVTRANSID")
    require(not [r for r in after["child_ld"] if not kept_child(r, plan)], "Efecte reziduale in child_ld; se revine integral.")
    same_rows([r for r in before["child_ld"] if kept_child(r, plan)],
              [r for r in after["child_ld"] if kept_child(r, plan)], "LONGDESCRIPTIONID")
    for table, key in (("inventories", "INVENTORYID"), ("locations", "LOCATIONSID"),
                       ("proof_mtr", "MATRECTRANSID"), ("proof_children", "MATRECTRANSID"),
                       ("proof_initial", "CXSTOCURIID"), ("proof_headers", "INVUSEID")):
        same_rows(before[table], after[table], key)
    same_rows(before["balances"], after["balances"], "INVBALANCESID", ("CURBAL", "ROWSTAMP"))
    changes = dict((r["ID"], r["QUANTITY"]) for r in plan["balances"])
    old_balances = rowmap(before["balances"], "INVBALANCESID")
    for row in after["balances"]:
        bid = ident(row, "INVBALANCESID")
        require(equal(number(old_balances[bid]["CURBAL"]).add(number(changes.get(bid, "0"))), row["CURBAL"]),
                "Control sold sursa/destinatie esuat pentru INVBALANCESID %s." % bid)
    newids = set(r["ID"] for r in restored)
    moved = set(m["ID"] for m in plan.get("fifo_moves", []))
    dropped = set(ident(r, "INVLIFOFIFOCOSTID") for r in plan.get("fifo_delete", []))
    same_rows([r for r in before["fifo"] if ident(r, "INVLIFOFIFOCOSTID") not in moved and ident(r, "INVLIFOFIFOCOSTID") not in dropped],
              [r for r in after["fifo"] if ident(r, "INVLIFOFIFOCOSTID") not in newids and ident(r, "INVLIFOFIFOCOSTID") not in moved],
              "INVLIFOFIFOCOSTID")
    after_fifo = rowmap(after["fifo"], "INVLIFOFIFOCOSTID")
    for move in plan.get("fifo_moves", []):
        row = after_fifo.get(move["ID"])
        require(row is not None and text(row["LOCATION"]) == move["LOCATION"] and text(row["SITEID"]) == move["SITEID"],
                "FIFO %s nu a fost mutat in sursa." % move["ID"])
        if move.get("REFOBJECTID"):
            require(text(row.get("REFOBJECT")) == "MATRECTRANS" and ident(row, "REFOBJECTID") == move["REFOBJECTID"],
                    "FIFO %s nu a revenit pe receptia originala a activului." % move["ID"])
    same_rows(before["proof_fifo"], [r for r in after["proof_fifo"] if ident(r, "INVLIFOFIFOCOSTID") not in newids], "INVLIFOFIFOCOSTID")
    created = rowmap([r for r in after["fifo"] if ident(r, "INVLIFOFIFOCOSTID") in newids], "INVLIFOFIFOCOSTID")
    require(set(created) == newids and len(created) == len(plan["restoration"]), "Straturi lipsa sau duplicate.")
    for entry in restored:
        row, expected = created[entry["ID"]], entry["RESTORATION"]
        require(all(text(row[k]) == text(expected[k]) for k in ("ITEMNUM", "ITEMSETID", "SITEID", "ORGID", "LOCATION")) and
            equal(row["QUANTITY"], expected["QUANTITY"]) and equal(row["UNITCOST"], expected["UNITCOST"]) and
            Timestamp.valueOf(row["COSTDATE"]).compareTo(Timestamp.valueOf(expected["COSTDATE"])) == 0 and
            text(row["REFOBJECT"]) == expected["REFOBJECT"] and
            (None if blank(row["REFOBJECTID"]) else ident(row, "REFOBJECTID")) == expected["REFOBJECTID"] and
            text(row["COSTTYPE"]) == "FIFO" and blank(row["CONDITIONCODE"]), "Strat restaurat neconform.")
    for change in plan["balances"]:
        item, loc, loc_site = change["ITEMNUM"], change["LOCATION"], change["SITEID"]
        old = [r for r in before["fifo"] if text(r["ITEMNUM"]) == item and text(r["LOCATION"]) == loc and text(r["SITEID"]) == loc_site]
        new = [r for r in after["fifo"] if text(r["ITEMNUM"]) == item and text(r["LOCATION"]) == loc and text(r["SITEID"]) == loc_site]
        require(equal(total(old, "QUANTITY").add(number(change["QUANTITY"])), total(new, "QUANTITY")),
                "Delta FIFO neconforma pentru %s / %s." % (item, loc))
    for asset in plan.get("assets", []):
        found = db.query("SELECT LOCATION, SITEID FROM ASSET WHERE ASSETNUM=? AND SITEID=?", (asset["ASSETNUM"], asset["SITEID"]))
        require(len(found) == 1 and text(found[0]["LOCATION"]) == asset["LOCATION"],
                "Activul %s nu a revenit in sursa." % asset["ASSETNUM"])
    old_status = rowmap(before["status_history"], "INVUSESTATUSID")
    same_rows(before["status_history"], [r for r in after["status_history"] if ident(r, "INVUSESTATUSID") in old_status], "INVUSESTATUSID")
    added = [r for r in after["status_history"] if ident(r, "INVUSESTATUSID") not in old_status]
    require(len(added) == 1 and text(added[0]["STATUS"]) == "CANCELLED", "Istoric status neconform.")
    require(any(plan["marker"] + "_END" in (r.get("LDTEXT") or "") for r in after["header_ld"]), "Audit nesalvat.")
    return after
def check_result_message(root):
    messages = MXServer.getMXServer().getMboSet("MAXMESSAGES", root.getUserInfo())
    try:
        messages.setWhere("msggroup='CXCHECKFIFO' and msgkey='RESULT'")
        messages.reset()
        row = messages.getMbo(0)
        require(row is not None and messages.getMbo(1) is None, "Mesajul CXCHECKFIFO/RESULT lipseste sau este duplicat.")
        require(unicode(row.getString("VALUE")).strip() == "{0}" and row.getString("DISPLAYMETHOD") == "MSGBOX",
                "Mesajul CXCHECKFIFO/RESULT necesita sablonul {0} si MSGBOX.")
    finally:
        messages.close()
def summary(ctx, data, plan, executed):
    title = ("OK: " if executed else "CHECK OK: ") + ctx["bon"] + "/" + ctx["site"]
    lines = [title, "Linii: %s; miscari: %s; expedieri: %s; FIFO noi: %s; FIFO mutate: %s; splituri: %s." %
             (len(data["lines"]), len(data["mtr"]), len(data["shipments"]), len(plan["restoration"]),
              len(plan.get("fifo_moves", [])), len(data["splits"]))]
    lines.append("CURBAL: Check FIFO manual.")
    if plan.get("returned"):
        receipt = "Retur integral; FIFO raman."
    elif plan.get("received"):
        receipt = "COMPLETE; FIFO mutat daca e cazul."
    else:
        receipt = "NONE; FIFO reconstruit."
    lines.append("Valoare: " + plan["value"] + ". Receptie: " + receipt)
    if executed:
        lines.extend(["CANCELLED; INVUSELINE pastrat.",
                      "Check FIFO pe sursa/destinatie."])
    else:
        lines.extend(["CHECK: fara scrieri.",
                      "EXECUTE revalideaza."])
    return "\n".join(lines)
def canonical(value):
    if isinstance(value, dict):
        return dict((k, canonical(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        children = [canonical(v) for v in value]
        return sorted(children, key=lambda child: json_text(child)) if all(isinstance(v, dict) for v in children) else children
    return value
def review_token(ctx, data, plan):
    payload = json_text(canonical(dict(version=VERSION, probe=CONFIRMATION_PROBE, context=ctx, data=data, plan=plan)))
    digest = MessageDigest.getInstance("SHA-256").digest(String(payload).getBytes("UTF-8"))
    return "".join("%02x" % (int(v) & 255) for v in digest)
def display_number(value):
    return number(value).setScale(3, RoundingMode.HALF_UP).toPlainString().replace(".", ",")
def confirmation_text(ctx, data, plan):
    h = data["header"]
    destination = sorted(set(text(r["TOSTORELOC"]) for r in data["lines"]))
    lines = ["CONFIRMA ANULAREA TRANSFERULUI", "Bon Maximo: %s / Site: %s" % (ctx["bon"], ctx["site"]),
             "Bon CFR: " + (text(h.get("CXBONCONSUM")) or "-"),
             "Din gestiune: " + text(h["FROMSTORELOC"]), "Catre: " + ", ".join(destination),
             "CURBAL neschimbat; Check FIFO dupa anulare."]
    lines.append("Valoare tranzactii: " + display_number(plan["value"]))
    if not equal(h["CXTOTALCOST"], plan["value"]):
        lines.append("Total afisat pe bon: " + display_number(h["CXTOTALCOST"]))
    if plan.get("returned"):
        effect = "Sterg SHIP* ; FIFO raman."
    elif plan.get("received"):
        effect = "Sterg split/expediere/MTR; FIFO in sursa."
    else:
        effect = "Sterg split/expediere/MTR; FIFO reconstruit."
    lines.extend(["Status CANCELLED; INVUSELINE raman.", effect,
                  "Continui anularea?"])
    result = "\n".join(lines)
    require(len(result) <= 8000, "Prea multe detalii pentru confirmare; nu se executa anularea.")
    return result
def check_confirmation_message(root):
    messages = MXServer.getMXServer().getMboSet("MAXMESSAGES", root.getUserInfo())
    try:
        messages.setWhere("msggroup='" + CONFIRM_GROUP + "' and msgkey='" + CONFIRM_KEY + "'")
        messages.reset()
        row = messages.getMbo(0)
        require(row is not None and messages.getMbo(1) is None, "Mesajul de confirmare lipseste sau este duplicat.")
        require(unicode(row.getString("VALUE")).strip() == "{0}" and row.getString("DISPLAYMETHOD") == "MSGBOX" and
                row.getBoolean("YES") and row.getBoolean("NO") and
                not any(row.getBoolean(k) for k in ("OK", "CANCEL", "CLOSE")),
                "Mesajul de confirmare necesita {0}, MSGBOX si numai butoanele Da/Nu.")
    finally:
        messages.close()
def run(root, script_service, mode="CHECK", expected_review=None, include_review=False):
    require(mode in ("CHECK", "EXECUTE"), "Mod nepermis.")
    require(mode != "EXECUTE" or bool(expected_review), "Lipseste confirmarea explicita a datelor.")
    require(not include_review or mode == "CHECK", "Detaliile confirmarii sunt disponibile numai in CHECK.")
    ctx = context(root)
    require(ctx["id"] > 0, "Salveaza bonul inainte de actiune.")
    allowed = root.sigopGranted(APP, "CXCANTRAN")
    if mode == "CHECK":
        allowed = allowed or root.sigopGranted(APP, "CXCHECKBC")
    require(allowed, "Lipseste dreptul pentru aceasta actiune in " + APP)
    require(not root.getThisMboSet().toBeSaved(), "Salveaza sau renunta la modificarile nesalvate ale bonului.")
    check_result_message(root)
    mx = MXServer.getMXServer()
    user = root.getUserInfo().getUserName()
    ui = root.getUserInfo().clone()
    key = ui.getConnectionKey()
    key.setCommitOnConnectionFree(False)
    manager = mx.getDBManager()
    con, isolation, read_only = None, None, None
    completed = False
    committed = False
    try:
        con = manager.getConnection(key)
        require("DB2" in str(con.getMetaData().getDatabaseProductName()).upper(), "Executorul necesita DB2.")
        require(not con.getAutoCommit(), "Conexiunea nu are tranzactii manuale active.")
        isolation, read_only = con.getTransactionIsolation(), con.isReadOnly()
        con.setTransactionIsolation(Connection.TRANSACTION_SERIALIZABLE)
        con.setReadOnly(mode == "CHECK")
        db = Db2(con, writable=(mode == "EXECUTE"))
        sequences = db.query("SELECT SEQNAME FROM SYSCAT.SEQUENCES WHERE SEQSCHEMA=CURRENT SCHEMA "
            "AND SEQNAME IN ('INVLIFOFIFOCOSTSEQ','INVUSESTATUSSEQ','LONGDESCRIPTIONSEQ')")
        require(len(sequences) == 3, "Lipseste o secventa nativa necesara.")
        data = collect(db, ctx, lock=(mode == "EXECUTE"))
        plan = validate(data, ctx)
        token = review_token(ctx, data, plan) if mode == "EXECUTE" or include_review else None
        if mode == "EXECUTE":
            require(token == expected_review,
                    "Datele s-au schimbat dupa confirmare. Nu s-a executat anularea; apasa din nou butonul.")
        operation_id = str(mx.getDate().getTime())
        preflight(db, ctx, data, plan, user, operation_id)
        if mode == "EXECUTE":
            restored = apply(db, ctx, data, plan, user, operation_id)
            verify(db, ctx, data, plan, restored)
            con.commit()
            committed = True
        else:
            con.rollback()
        completed = True
        if include_review:
            return dict(token=token, context=ctx, message=confirmation_text(ctx, data, plan))
        return summary(ctx, data, plan, committed)
    except:
        if con is not None and not committed:
            try:
                con.rollback()
                completed = True
            except (Exception, JavaException) as rollback_error:
                script_service.log_error("CXCANTRAN: ROLLBACK ESUAT: " + unicode(rollback_error))
                raise Blocked("Rollback neconfirmat. Nu repetati operatia; verificati tranzactia pe server.")
        raise
    finally:
        if con is not None:
            if completed:
                try:
                    con.setReadOnly(read_only)
                    con.setTransactionIsolation(isolation)
                except (Exception, JavaException) as restore_error:
                    script_service.log_error("CXCANTRAN: restaurare conexiune, COMMIT=" + str(committed) + ": " + unicode(restore_error))
            try:
                manager.freeConnection(key)
            except (Exception, JavaException) as free_error:
                script_service.log_error("CXCANTRAN: eliberare conexiune, COMMIT=" + str(committed) + ": " + unicode(free_error))
def refresh_screen(root, script_service):
    expected = context(root)
    session = script_service.webclientsession()
    require(session is not None, "Sesiunea ecranului nu este disponibila.")
    app = session.getCurrentApp()
    require(app is not None, "Aplicatia nu este disponibila.")
    header = app.getAppBean()
    require(header is not None and context(header.getMbo()) == expected,
            "Ecranul nu mai afiseaza bonul procesat.")
    require(not header.getMbo().getThisMboSet().toBeSaved(),
            "Exista modificari nesalvate in ecran; nu le eliminam prin refresh.")
    current = header.getMboForUniqueId(root.getLong("INVUSEID"))
    require(current is not None and context(current) == expected,
            "Maximo nu a putut reincarca bonul procesat dupa identificatorul sau.")
    require(current.getString("STATUS") == "CANCELLED",
            "Antetul reincarcat nu confirma CANCELLED; verifica bonul.")
    header.fireDataChangedEvent()
    lines = app.getDataBean("main_invuselinetab_table")
    require(lines is not None, "Tabelul liniilor nu este disponibil in aceasta aplicatie.")
    lines.reloadTable()
    require(not lines.getMboSet().isEmpty(), "Tabelul reincarcat nu mai contine liniile INVUSELINE; verifica bonul.")
    lines.refreshTable()
    header.refreshTable()
def confirmation_gate(root, script_service, is_interactive):
    session = script_service.webclientsession()
    require(is_interactive and session is not None,
            "Anularea necesita confirmarea Da/Nu din interfata Maximo.")
    require(root.sigopGranted(APP, "CXCANTRAN"), "Lipseste dreptul CXCANTRAN.")
    check_confirmation_message(root)
    pending_key = "CXCANTRAN_CONFIRM_V22"
    ctx = context(root)
    identity = json_text(dict(document=ctx, user=root.getUserInfo().getUserName()))
    answer = script_service.yncuserinput()
    if answer == script_service.YNC_NULL:
        session.setAttribute(pending_key, String(""))
        reviewed = run(root, script_service, "CHECK", include_review=True)
        session.setAttribute(pending_key, String(identity + "\n" + reviewed["token"]))
        return dict(prompt=reviewed["message"])
    pending = text(session.getAttribute(pending_key)) or ""
    session.setAttribute(pending_key, String(""))
    session.clearUserInput()
    if answer in (script_service.YNC_NO, script_service.YNC_CANCEL):
        return None
    require(answer == script_service.YNC_YES, "Raspuns de confirmare nepermis.")
    parts = pending.split("\n")
    require(len(parts) == 2 and parts[0] == identity and len(parts[1]) == 64,
            "Confirmarea lipseste sau apartine altui bon. Apasa din nou butonul.")
    return dict(approved=parts[1])
def main(root, script_service, is_interactive=False):
    ctx = context(root)
    try:
        approved = confirmation_gate(root, script_service, is_interactive)
        if approved is None:
            return
        if "approved" in approved:
            require(not CONFIRMATION_PROBE, "PROBA DE CONFIRMARE: nu se executa anularea si nu s-au modificat date.")
            message = run(root, script_service, "EXECUTE", expected_review=approved["approved"])
    except (Exception, JavaException) as error:
        script_service.log_error("CXCANTRAN " + VERSION + ": " + unicode(error))
        script_service.error("CXANULARE", "NECESITASUPORT", [ctx["bon"], unicode(error)])
        return
    if "prompt" in approved:
        script_service.yncerror(CONFIRM_GROUP, CONFIRM_KEY, [approved["prompt"]])
        return
    try:
        refresh_screen(root, script_service)
    except (Exception, JavaException) as refresh_error:
        script_service.log_error("CXCANTRAN: COMMIT OK, refresh UI esuat: " + unicode(refresh_error))
        message += "\nAnularea este salvata. Nu repeta anularea. Redeschide acelasi bon dupa numar si site pentru actualizarea ecranului."
    script_service.error("CXCHECKFIFO", "RESULT", [message])
if globals().get("cxCancelRequest") is not None:
    require(cxCancelRequest.get("mode") == "CHECK" and cxCancelRequest.get("protocol") == "CXCANTRAN_CHECK_V1",
            "Invocarea bibliotecii permite numai protocolul CHECK.")
    try:
        answer = run(cxCancelRequest.get("document"), service, "CHECK")
        cxCancelRequest.put("result", dict(ok=True, version=VERSION, protocol="CXCANTRAN_CHECK_V1", message=answer))
    except (Exception, JavaException) as error:
        cxCancelRequest.put("result", dict(ok=False, version=VERSION, protocol="CXCANTRAN_CHECK_V1",
            message="VERIFICARE BLOCATA - nu s-au modificat date.\n" + unicode(error)))
elif globals().get("mbo") is not None:
    main(mbo, service, bool(globals().get("interactive", False)))
