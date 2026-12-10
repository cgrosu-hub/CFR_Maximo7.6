#-------------------------------------------------------------
# AUTOSCRIPT: CXCANTRANEXT (library, fara launch point)
# VERSION: 3.0.22 - activ deja pe site sursa (ex. custodie CT) = OK la anulare
# Invocare din CXCANTRAN: service.invokeScript("CXCANTRANEXT", ctx)
# ext_action:
#   fill_plan - data, plan, moves, lines, source, site, org, received, direct
#-------------------------------------------------------------
from java.math import BigDecimal, RoundingMode
from java.sql import Timestamp
from java.lang import Exception as JavaException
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

def total(rows, field):
    result = ZERO
    for row in rows:
        result = result.add(number(row[field]))
    return result

def ident(row, field):
    return int(row[field])

def rowmap(rows, key):
    result = dict((ident(row, key), row) for row in rows)
    require(len(result) == len(rows), "Chei duplicate: " + key)
    return result

def csv(values):
    return ",".join(str(int(value)) for value in values)

def ids(values):
    return csv(sorted(set(int(v) for v in values))) if values else "-1"

def resolve_origins(data, plan):
    h, scope = data["header"], data["scope"]
    proof_headers = rowmap(data["proof_headers"], "INVUSEID")
    allocations = {}
    for move in data["transfers"]:
        mid, item, price = ident(move, "MATRECTRANSID"), text(move["ITEMNUM"]), move["UNITCOST"]
        require(not blank(move.get("ACTUALDATE")) and not blank(move.get("TRANSDATE")),
                "Data documentului/postarii lipseste pentru MTR %s." % mid)
        current_date, current_post = Timestamp.valueOf(move["ACTUALDATE"]), Timestamp.valueOf(move["TRANSDATE"])
        choices = []
        for proof in data["proof_mtr"]:
            if text(proof["ITEMNUM"]) != item or not equal(proof["UNITCOST"], price):
                continue
            if blank(proof.get("ACTUALDATE")) or blank(proof.get("TRANSDATE")):
                raise Blocked("Intrare fara date suficiente pentru articolul %s, pret %s." % (item, price))
            if Timestamp.valueOf(proof["ACTUALDATE"]).compareTo(current_date) > 0 or \
               Timestamp.valueOf(proof["TRANSDATE"]).compareTo(current_post) > 0:
                continue
            pid = ident(proof, "MATRECTRANSID")
            require(number(proof["QUANTITY"]).signum() > 0 and blank(proof.get("ROTASSETNUM")) and
                    all(blank(proof.get(k)) for k in ("TOBIN", "TOLOT", "CONDITIONCODE")),
                    "Intrare de origine pe dimensiuni/tip neacoperit: MTR %s." % pid)
            require(text(proof.get("ORGID")) == text(h["ORGID"]) and
                    text(proof.get("STATUS")) in (None, "", "COMP", "COMPLETE"),
                    "Intrare de origine cu organizatie/status neacoperit: MTR %s." % pid)
            require(text(proof.get("FROMSTORELOC")) != text(h["FROMSTORELOC"]),
                    "Intrare circulara neacoperita: MTR %s." % pid)
            require(not [r for r in data["proof_children"] if ident(r, "RECEIPTREF") == pid],
                    "Intrarea MTR %s are inversari/referinte ulterioare; provenienta necesita clarificare." % pid)
            if not blank(proof.get("INVUSEID")):
                ph = proof_headers.get(ident(proof, "INVUSEID"))
                require(ph is not None and text(ph["STATUS"]) in ("COMPLETE", "SHIPPED"),
                        "Bonul intrarii de origine lipseste sau nu este validat.")
            choices.append(dict(kind="MATRECTRANS", id=pid, date=proof["ACTUALDATE"],
                                capacity=proof["QUANTITY"], refobject="MATRECTRANS", refid=pid))
        for proof in data["proof_initial"]:
            if text(proof["ITEMNUM"]) != item or not equal(proof["UNITCOST"], price):
                continue
            require(not blank(proof.get("CXDOCUMENTDATE")), "INITIAL fara data pentru articolul " + item)
            if Timestamp.valueOf(proof["CXDOCUMENTDATE"]).compareTo(current_date) > 0:
                continue
            require((blank(proof.get("CXQTY")) or equal(proof["CXQTY"], "0")) and
                    not blank(proof.get("CXCURBAL")) and number(proof["CXCURBAL"]).signum() > 0,
                    "INITIAL nu este o baza pozitiva de deschidere pentru articolul " + item)
            sets = set(text(r["ITEMSETID"]) for r in data["inventory_sets"] if text(r["ITEMNUM"]) == item)
            require(sets == set([scope["itemset"]]), "INITIAL fara ITEMSET neambiguu pentru articolul " + item)
            choices.append(dict(kind="CXSTOCURI", id=ident(proof, "CXSTOCURIID"), date=proof["CXDOCUMENTDATE"],
                                capacity=proof["CXCURBAL"], refobject=None, refid=None))
        require(len(choices) == 1,
                "Provenienta FIFO %s la pret %s: %s surse posibile. Nu alegem o data/origine arbitrara."
                % (item, price, len(choices)))
        proof = choices[0]
        key = (proof["kind"], proof["id"])
        allocations.setdefault(key, []).append(move)
        plan["restoration"].append(dict(MTR=mid, ITEMNUM=item, ITEMSETID=scope["itemset"],
            SITEID=text(h["SITEID"]), ORGID=text(h["ORGID"]), LOCATION=text(h["FROMSTORELOC"]),
            QUANTITY=move["QUANTITY"], UNITCOST=price, COSTDATE=proof["date"],
            REFOBJECT=proof["refobject"], REFOBJECTID=proof["refid"], PROOF_TYPE=proof["kind"], PROOF_ID=proof["id"]))
    for key, allocated in allocations.items():
        if key[0] == "MATRECTRANS":
            proof = [r for r in data["proof_mtr"] if ident(r, "MATRECTRANSID") == key[1]][0]
            existing = [r for r in data["proof_fifo"] if ident(r, "REFOBJECTID") == key[1]]
            capacity = proof["QUANTITY"]
        else:
            proof = [r for r in data["proof_initial"] if ident(r, "CXSTOCURIID") == key[1]][0]
            existing = [r for r in data["fifo"] if text(r["LOCATION"]) == text(h["FROMSTORELOC"]) and
                text(r["ITEMNUM"]) == text(proof["ITEMNUM"]) and equal(r["UNITCOST"], proof["UNITCOST"]) and
                blank(r.get("REFOBJECT")) and blank(r.get("REFOBJECTID")) and
                Timestamp.valueOf(r["COSTDATE"]).compareTo(Timestamp.valueOf(proof["CXDOCUMENTDATE"])) == 0]
            capacity = proof["CXCURBAL"]
        require(all(number(r["QUANTITY"]).signum() >= 0 for r in existing), "Straturi de origine cu cantitati negative.")
        require(total(allocated, "QUANTITY").add(total(existing, "QUANTITY")).compareTo(number(capacity)) <= 0,
                "Restituirea plus straturile ramase depasesc intrarea/INITIAL identificat: %s/%s." % key)

def balance_row(data, item, loc_site, location, org):
    rows = [r for r in data["balances"] if text(r["ITEMNUM"]) == item and text(r["SITEID"]) == loc_site and text(r["LOCATION"]) == location]
    require(len(rows) == 1 and text(rows[0]["ORGID"]) == org and all(blank(rows[0].get(k)) for k in ("BINNUM", "LOTNUM", "CONDITIONCODE")) and
            equal(rows[0].get("STAGEDCURBAL") or "0", "0") and equal(rows[0].get("STAGINGBIN") or "0", "0"),
            "Sold lipsa/multiplu sau cu bin/lot/condition/staging pentru %s / %s." % (item, location))
    return rows[0]

def add_balance(plan, row, item, location, loc_site, delta):
    bid = ident(row, "INVBALANCESID")
    for existing in plan["balances"]:
        if existing["ID"] == bid:
            existing["QUANTITY"] = unicode(number(existing["QUANTITY"]).add(number(delta)))
            return
    plan["balances"].append(dict(ID=bid, ITEMNUM=item, LOCATION=location, SITEID=loc_site, QUANTITY=unicode(delta)))

def plan_stock_and_effects(data, ctx, plan, moves, lines, source, site, org, received):
    scope = data["scope"]
    for item in scope["items"]:
        inv = [r for r in data["inventories"] if text(r["ITEMNUM"]) == item and text(r["LOCATION"]) == source and text(r["SITEID"]) == site]
        require(len(inv) == 1 and text(inv[0]["COSTTYPE"]) == "FIFO" and text(inv[0]["STATUS"]) == "ACTIVE" and text(inv[0]["ORGID"]) == org,
                "Inventarul sursa nu este FIFO activ pentru articolul " + item)
        require(blank(inv[0].get("CONSIGNMENT")) or equal(inv[0]["CONSIGNMENT"], "0"), "Inventar in consignatie neacoperit.")
        selected = [r for r in moves.values() if text(r["ITEMNUM"]) == item]
        require(all(text(r["RECEIVEDUNIT"]) == text(inv[0].get("ISSUEUNIT")) for r in selected),
                "Unitatea tranzactiei difera de unitatea inventarului pentru articolul " + item)
    mids = set(moves)
    known = (mids | set(ident(r, "MATRECTRANSID") for r in data["receipts"]) |
             set(ident(r, "MATRECTRANSID") for r in data["returns"]) |
             set(ident(r, "MATRECTRANSID") for r in data.get("holding") or []))
    dest_fol = set()
    for row in data["folosinta"]:
        if text(row.get("CXREFMBO")) == "MATRECTRANS" and ident(row, "CXREFID") in known:
            dest_fol.add(ident(row, "CXFOLOSINTAID"))
    for row in data["folosinta"]:
        ref_mbo, ref_to = text(row.get("CXREFMBO")), text(row.get("CXREFMBOTO"))
        if ref_mbo == "MATRECTRANS":
            require(ident(row, "CXREFID") in known,
                    "CXFOLOSINTA %s nu apartine bonului." % row["CXFOLOSINTAID"])
            require(row.get("CXLADATA") is None and blank(row.get("CXREFMBOTO")) and blank(row.get("CXREFIDTO")),
                    "CXFOLOSINTA %s nu mai este varful lantului; anularea este blocata." % row["CXFOLOSINTAID"])
            plan["folosinta_close"].append(row)
        elif ref_to == "MATRECTRANS":
            require(not blank(row.get("CXREFIDTO")) and ident(row, "CXREFIDTO") in set(ident(r, "MATRECTRANSID") for r in data["mtr"]),
                    "CXFOLOSINTA sursa %s nu este inchisa de acest bon." % row["CXFOLOSINTAID"])
            plan["reopen"].append(row)
        elif ref_to == "CXFOLOSINTA":
            require(not blank(row.get("CXREFIDTO")) and ident(row, "CXREFIDTO") in dest_fol,
                    "CXFOLOSINTA sursa %s nu indica varful acestui transfer." % row["CXFOLOSINTAID"])
            plan["reopen"].append(row)
        else:
            require(False, "CXFOLOSINTA %s are o legatura neacoperita." % row["CXFOLOSINTAID"])
    for row in data["assettrans"]:
        require(not blank(row.get("MATRECTRANSID")) and ident(row, "MATRECTRANSID") in set(ident(r, "MATRECTRANSID") for r in data["mtr"]),
                "ASSETTRANS %s nu apartine bonului." % row["ASSETTRANSID"])
        later = [r for r in data["asset_history"] if text(r["ASSETNUM"]) == text(row["ASSETNUM"]) and ident(r, "ASSETTRANSID") > ident(row, "ASSETTRANSID")]
        require(not later, "Activul %s are miscari dupa acest bon." % row["ASSETNUM"])
        plan["assettrans_delete"].append(row)
    if not received:
        for move in moves.values():
            rot = text(move.get("ROTASSETNUM"))
            if not rot:
                continue
            require(equal(move["QUANTITY"], "1"), "Rotativul %s nu are qty=1." % rot)
            hits = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and text(a["SITEID"]) == site]
            require(len(hits) == 1, "Activul %s lipseste in site-ul %s." % (rot, site))
            if text(hits[0]["LOCATION"]) != source:
                plan["assets"].append(dict(ASSETNUM=rot, FROM_SITE=site, FROM_LOCATION=text(hits[0]["LOCATION"]),
                                            SITEID=site, LOCATION=source))

def rotating_origin(data, rot, item, source, site, unitcost):
    own = set(ident(r, "MATRECTRANSID") for r in data["mtr"])
    receive_types = set(["RECEIPT", "SHIPRECEIPT", "TRANSFER"])
    hits = [r for r in data["origin_mtr"] if text(r.get("ROTASSETNUM")) == rot and text(r.get("ITEMNUM")) == item and
            text(r.get("TOSTORELOC")) == source and text(r.get("SITEID")) == site and
            ident(r, "MATRECTRANSID") not in own and text(r.get("ISSUETYPE")) in receive_types and
            equal(r.get("QUANTITY"), "1") and equal(r.get("UNITCOST"), unitcost)]
    if len(hits) > 1:
        bare = [r for r in hits if blank(r.get("INVUSEID"))]
        if bare:
            hits = bare
    if len(hits) > 1:
        receipt_only = [r for r in hits if text(r.get("ISSUETYPE")) == "RECEIPT"]
        if receipt_only:
            hits = receipt_only
    if len(hits) > 1:
        history = [h for h in (data.get("asset_history") or []) if text(h.get("ASSETNUM")) == rot]
        own_at = [h for h in history if not blank(h.get("MATRECTRANSID")) and ident(h, "MATRECTRANSID") in own]
        before_id = min(ident(h, "ASSETTRANSID") for h in own_at) if own_at else None
        into_source = [h for h in history
                       if text(h.get("TOLOC")) == source and text(h.get("SITEID")) == site and
                       not blank(h.get("MATRECTRANSID")) and ident(h, "MATRECTRANSID") not in own and
                       (before_id is None or ident(h, "ASSETTRANSID") < before_id)]
        if into_source:
            last = max(into_source, key=lambda h: ident(h, "ASSETTRANSID"))
            matched = [r for r in hits if ident(r, "MATRECTRANSID") == ident(last, "MATRECTRANSID")]
            if matched:
                hits = matched
    if len(hits) > 1:
        latest = max(ident(r, "MATRECTRANSID") for r in hits)
        hits = [r for r in hits if ident(r, "MATRECTRANSID") == latest]
    require(len(hits) == 1,
            "Receptia originala a activului %s in %s nu este unica (gasite %s)." % (rot, source, len(hits)))
    return ident(hits[0], "MATRECTRANSID")

def destination_site(line, site, receipts):
    declared = text(line.get("TOSITEID"))
    if declared:
        return declared
    found = set(text(r.get("SITEID")) for r in receipts if ident(r, "INVUSELINEID") == ident(line, "INVUSELINEID") and not blank(r.get("SITEID")))
    if len(found) == 1:
        return list(found)[0]
    return site

def pair_holding_moves(data, lines, source):
    holdings = data.get("holding") or []
    if not holdings:
        return {}
    locations = dict(((text(r["SITEID"]), text(r["LOCATION"])), r) for r in data["locations"])
    used = set()
    pairs = {}
    for rec in data["receipts"]:
        rid = ident(rec, "MATRECTRANSID")
        line = lines[ident(rec, "INVUSELINEID")]
        to_loc = text(line["TOSTORELOC"])
        hold_loc = text(rec["TOSTORELOC"])
        require(hold_loc and hold_loc not in (source, to_loc),
                "SHIPRECEIPT %s nu are locatie HOLDING distincta." % rid)
        hold_site = text(rec.get("SITEID"))
        hold_row = locations.get((hold_site, hold_loc))
        require(hold_row is not None and text(hold_row.get("TYPE")) == "HOLDING",
                "Locatia %s/%s nu este HOLDING pentru receptia %s." % (hold_site, hold_loc, rid))
        by_ref = [h for h in holdings if not blank(h.get("RECEIPTREF")) and ident(h, "RECEIPTREF") == rid]
        candidates = by_ref
        if not candidates:
            candidates = []
            for h in holdings:
                if ident(h, "MATRECTRANSID") in used:
                    continue
                if (ident(h, "INVUSELINEID") == ident(rec, "INVUSELINEID") and
                    text(h["FROMSTORELOC"]) == hold_loc and text(h["TOSTORELOC"]) == to_loc and
                    text(h["ITEMNUM"]) == text(rec["ITEMNUM"]) and equal(h["QUANTITY"], rec["QUANTITY"])):
                    # ponytail: UNITCOST ship/rcpt/holding pot diferi; la anulare stergem MTR oricum
                    if not blank(h.get("ROTASSETNUM")) or not blank(rec.get("ROTASSETNUM")):
                        if text(h.get("ROTASSETNUM")) != text(rec.get("ROTASSETNUM")):
                            continue
                    candidates.append(h)
        require(len(candidates) == 1, "TRANSFER holding neunic pentru SHIPRECEIPT %s (gasite %s)." % (rid, len(candidates)))
        chosen = candidates[0]
        require(text(chosen["FROMSTORELOC"]) == hold_loc and text(chosen["TOSTORELOC"]) == to_loc and
                equal(chosen["QUANTITY"], rec["QUANTITY"]),
                "TRANSFER %s nu inchide receptia %s din HOLDING spre destinatie." % (chosen["MATRECTRANSID"], rid))
        used.add(ident(chosen, "MATRECTRANSID"))
        pairs[rid] = chosen
    require(len(used) == len(holdings), "Exista TRANSFER holding fara SHIPRECEIPT pereche.")
    return pairs

def plan_receipts(data, plan, moves, lines, source, site, apply_stock=True):
    by_transfer = {}
    for rec in data["receipts"]:
        require(not blank(rec.get("RECEIPTREF")), "SHIPRECEIPT fara RECEIPTREF: %s." % rec["MATRECTRANSID"])
        by_transfer.setdefault(ident(rec, "RECEIPTREF"), []).append(rec)
    require(set(by_transfer) == set(moves), "SHIPRECEIPT nu acopera exact expedierile bonului.")
    holding_pairs = pair_holding_moves(data, lines, source)
    plan["holding_pairs"] = holding_pairs
    for mid, move in moves.items():
        pair = by_transfer[mid]
        require(len(pair) == 1, "Mai multe SHIPRECEIPT pentru SHIPTRANSFER %s." % mid)
        rec = pair[0]
        line = lines[ident(move, "INVUSELINEID")]
        to_site = destination_site(line, site, data["receipts"])
        to_loc = text(line["TOSTORELOC"])
        hold = holding_pairs.get(ident(rec, "MATRECTRANSID"))
        rec_dest = text(hold["FROMSTORELOC"]) if hold else to_loc
        # ponytail: nu cerem UNITCOST egal ship/rcpt — MTR se sterg; FIFO revine cu UNITCOST din ship
        require(text(rec["ITEMNUM"]) == text(move["ITEMNUM"]) and equal(rec["QUANTITY"], move["QUANTITY"]) and
                text(rec["FROMSTORELOC"]) == source and
                text(rec["TOSTORELOC"]) == rec_dest,
                "SHIPRECEIPT %s nu corespunde expedierii %s." % (rec["MATRECTRANSID"], mid))
        if hold:
            require(text(hold["TOSTORELOC"]) == to_loc,
                    "TRANSFER holding %s nu ajunge in destinatia liniei." % hold["MATRECTRANSID"])
            require(text(rec["SITEID"]) in (text(hold.get("SITEID")), text(hold.get("FROMSITEID")), to_site),
                    "SHIPRECEIPT %s are site neconform pe HOLDING." % rec["MATRECTRANSID"])
            to_site = text(hold.get("SITEID")) or to_site
        else:
            require(text(rec["SITEID"]) == to_site, "SHIPRECEIPT %s nu corespunde expedierii %s." % (rec["MATRECTRANSID"], mid))
        related = [r for r in data["journal"] if ident(r, "CXREFID") == ident(rec, "MATRECTRANSID")]
        # CXSTOCURI poate fi pe HOLDING (MTR.TOSTORELOC) sau pe destinatia finala (linie/holding.TO)
        allowed_jloc = set([text(rec["TOSTORELOC"]), to_loc])
        if hold:
            allowed_jloc.add(text(hold["FROMSTORELOC"]))
            allowed_jloc.add(text(hold["TOSTORELOC"]))
        require(len(related) == 1 and text(related[0]["CXREF"]) == "SHIPRECEIPT" and
                text(related[0]["LOCATION"]) in allowed_jloc and
                equal(related[0]["CXQTY"], rec["QUANTITY"]),
                "Jurnalul SHIPRECEIPT nu corespunde pentru %s." % rec["MATRECTRANSID"])
        if not apply_stock:
            continue
        layer_refs = [ident(rec, "MATRECTRANSID")]
        if hold:
            layer_refs.append(ident(hold, "MATRECTRANSID"))
        ref_set = set(layer_refs)
        layers = [r for r in data["fifo"] if text(r.get("REFOBJECT")) == "MATRECTRANS" and not blank(r.get("REFOBJECTID")) and
                  ident(r, "REFOBJECTID") in ref_set]
        rot = text(move.get("ROTASSETNUM")) or text(rec.get("ROTASSETNUM")) or (text(hold.get("ROTASSETNUM")) if hold else None)
        from_loc, from_site = to_loc, to_site
        if layers and equal(total(layers, "QUANTITY"), rec["QUANTITY"]):
            places = set((text(r["SITEID"]), text(r["LOCATION"])) for r in layers)
            require(len(places) == 1,
                    "FIFO fragmentat pe locatii pentru SHIPRECEIPT %s." % rec["MATRECTRANSID"])
            from_site, from_loc = list(places)[0]
            if not (from_site == site and from_loc == source) and not (
                    hold and from_loc == text(rec["TOSTORELOC"]) and from_site == text(rec["SITEID"])):
                require(from_loc == to_loc and from_site == to_site,
                        "FIFO %s nu este in destinatia receptiei." % layers[0]["INVLIFOFIFOCOSTID"])
        elif not layers:
            if rot:
                at_source = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and
                             text(a["SITEID"]) == site and text(a["LOCATION"]) == source]
                require(at_source,
                        "FIFO lipsa pentru SHIPRECEIPT %s iar activul %s nu e in sursa."
                        % (rec["MATRECTRANSID"], rot))
            else:
                require(False,
                        "FIFO destinatie lipsa sau incomplet pentru SHIPRECEIPT %s. "
                        % rec["MATRECTRANSID"])
        else:
            require(False,
                    "FIFO destinatie lipsa sau incomplet pentru SHIPRECEIPT %s. "
                    % rec["MATRECTRANSID"])
        origin_id = None
        # pretul de pe layer la retur = din CXSTOCURI (jurnal), nu din SHIP.UNITCOST
        j_cost = related[0]["UNITCOST"]
        if rot and layers:
            require(equal(rec["QUANTITY"], "1") and len(layers) == 1, "Rotativul %s nu are un singur FIFO qty=1." % rot)
            try:
                origin_id = rotating_origin(data, rot, text(move["ITEMNUM"]), source, site, j_cost)
            except Blocked:
                # receptia originala pe sursa poate fi la alt pret (cel din SHIP)
                origin_id = rotating_origin(data, rot, text(move["ITEMNUM"]), source, site, move["UNITCOST"])
        for layer in layers:
            plan["fifo_moves"].append(dict(ID=ident(layer, "INVLIFOFIFOCOSTID"), ROWSTAMP=layer["ROWSTAMP"],
                                            LOCATION=source, SITEID=site, FROM_LOCATION=from_loc, FROM_SITE=from_site,
                                            REFOBJECTID=origin_id, UNITCOST=j_cost))
        if rot:
            at_source = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and
                         text(a["SITEID"]) == site and text(a["LOCATION"]) == source]
            # ponytail: custodie pe site sursa (ex. C0160102CT) — ASSET n-a ajuns pe dest; nu mutam
            at_from_site = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and text(a["SITEID"]) == site]
            if at_source or at_from_site:
                pass
            else:
                hits = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and text(a["SITEID"]) == to_site]
                require(len(hits) == 1 and text(hits[0]["LOCATION"]) == to_loc,
                        "Activul %s nu este in destinatia %s." % (rot, to_loc))
                plan["assets"].append(dict(ASSETNUM=rot, FROM_SITE=to_site, FROM_LOCATION=to_loc,
                                            SITEID=site, LOCATION=source))
    if not apply_stock:
        return

def plan_direct_transfers(data, plan, moves, lines, source, site):
    for mid, move in moves.items():
        lid = ident(move, "INVUSELINEID")
        require(lid in lines, "TRANSFER %s pe linie inexistenta." % mid)
        line = lines[lid]
        to_site = text(line.get("TOSITEID")) or site
        to_loc = text(line["TOSTORELOC"])
        require(text(move["ITEMNUM"]) == text(line["ITEMNUM"]) and equal(move["QUANTITY"], line["QUANTITY"]) and
                text(move["FROMSTORELOC"]) == source and text(move["TOSTORELOC"]) == to_loc and
                text(move.get("FROMSITEID") or site) == site and
                text(move.get("SITEID") or to_site) in (site, to_site),
                "TRANSFER %s nu corespunde rutei liniei %s." % (mid, lid))
        journal = [r for r in data["journal"] if ident(r, "CXREFID") == mid]
        require(len(journal) >= 1 and all(
            text(r.get("CXREF")) in ("TRANSFER", "MATRECTRANS") for r in journal),
                "Jurnal CXSTOCURI lipsa/neconform pentru TRANSFER %s." % mid)
        rot = text(move.get("ROTASSETNUM")) or text(line.get("ROTASSETNUM"))
        layers = [r for r in data["fifo"] if text(r.get("REFOBJECT")) == "MATRECTRANS" and not blank(r.get("REFOBJECTID")) and
                  ident(r, "REFOBJECTID") == mid]
        origin_id = None
        if layers:
            require(equal(total(layers, "QUANTITY"), move["QUANTITY"]),
                    "FIFO incomplet pentru TRANSFER %s." % mid)
            places = set((text(r["SITEID"]), text(r["LOCATION"])) for r in layers)
            require(len(places) == 1, "FIFO fragmentat pentru TRANSFER %s." % mid)
            from_site, from_loc = list(places)[0]
            if not (from_site == site and from_loc == source):
                require(from_loc == to_loc and from_site == to_site,
                        "FIFO pentru TRANSFER %s nu e in destinatie/sursa." % mid)
            if rot:
                require(equal(move["QUANTITY"], "1") and len(layers) == 1,
                        "Rotativul %s nu are un singur FIFO qty=1." % rot)
                origin_id = rotating_origin(data, rot, text(move["ITEMNUM"]), source, site, move["UNITCOST"])
            for layer in layers:
                plan["fifo_moves"].append(dict(ID=ident(layer, "INVLIFOFIFOCOSTID"), ROWSTAMP=layer["ROWSTAMP"],
                                                LOCATION=source, SITEID=site, FROM_LOCATION=from_loc, FROM_SITE=from_site,
                                                REFOBJECTID=origin_id))
        elif rot:
            at_source = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and
                         text(a["SITEID"]) == site and text(a["LOCATION"]) == source]
            require(at_source, "FIFO lipsa pentru TRANSFER %s iar activul %s nu e in sursa." % (mid, rot))
        if rot:
            at_source = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and
                         text(a["SITEID"]) == site and text(a["LOCATION"]) == source]
            if not at_source:
                hits = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and text(a["SITEID"]) == to_site]
                require(len(hits) == 1 and text(hits[0]["LOCATION"]) == to_loc,
                        "Activul %s nu este in destinatia %s." % (rot, to_loc))
                plan["assets"].append(dict(ASSETNUM=rot, FROM_SITE=to_site, FROM_LOCATION=to_loc,
                                            SITEID=site, LOCATION=source))

def plan_full_return(data, plan, moves, lines, source, site):
    receipts = rowmap(data["receipts"], "MATRECTRANSID")
    by_receipt = {}
    for ret in data["returns"]:
        require(not blank(ret.get("RECEIPTREF")), "SHIPRETURN fara RECEIPTREF: %s." % ret["MATRECTRANSID"])
        ref = ident(ret, "RECEIPTREF")
        require(ref in receipts, "SHIPRETURN %s nu indica o receptie a acestui bon." % ret["MATRECTRANSID"])
        by_receipt.setdefault(ref, []).append(ret)
    require(set(by_receipt) == set(receipts), "SHIPRETURN nu acopera exact receptiile bonului.")
    for rid, rec in receipts.items():
        pair = by_receipt[rid]
        require(len(pair) == 1, "Mai multe SHIPRETURN pentru SHIPRECEIPT %s." % rid)
        ret = pair[0]
        move = moves[ident(rec, "RECEIPTREF")]
        line = lines[ident(move, "INVUSELINEID")]
        to_site = destination_site(line, site, data["receipts"])
        to_loc = text(line["TOSTORELOC"])
        require(ident(ret, "INVUSELINEID") == ident(move, "INVUSELINEID") and
                (blank(ret.get("INVUSEID")) or ident(ret, "INVUSEID") == ident(data["header"], "INVUSEID")) and
                text(ret["ITEMNUM"]) == text(rec["ITEMNUM"]) and equal(ret["UNITCOST"], rec["UNITCOST"]) and
                number(ret["QUANTITY"]).add(number(rec["QUANTITY"])).signum() == 0 and
                number(ret["QUANTITY"]).signum() < 0 and text(ret["FROMSTORELOC"]) == source and
                text(ret["TOSTORELOC"]) == to_loc and text(ret.get("FROMSITEID")) == site and
                text(ret.get("SITEID")) in (site, to_site) and text(ret.get("STATUS")) in ("COMP", "COMPLETE"),
                "SHIPRETURN %s nu este returul integral al receptiei %s." % (ret["MATRECTRANSID"], rid))
        require(blank(ret.get("CXSENTEBS")) or equal(ret["CXSENTEBS"], "0"),
                "SHIPRETURN %s EBS." % ret["MATRECTRANSID"])
        rot = text(ret.get("ROTASSETNUM")) or text(rec.get("ROTASSETNUM")) or text(move.get("ROTASSETNUM"))
        if rot:
            hits = [a for a in data["assets"] if text(a["ASSETNUM"]) == rot and text(a["SITEID"]) == site]
            require(len(hits) == 1 and text(hits[0]["LOCATION"]) == source,
                    "Activul %s nu este inapoi in gestiunea sursa dupa retur." % rot)
        rows = [r for r in data["journal"] if ident(r, "CXREFID") == ident(ret, "MATRECTRANSID")]
        require(len(rows) == 2 and all(text(r["CXREF"]) == "SHIPRETURN" and text(r["ITEMNUM"]) == text(ret["ITEMNUM"]) and
                equal(r["UNITCOST"], ret["UNITCOST"]) for r in rows),
                "Jurnalul SHIPRETURN %s nu are exact doua randuri." % ret["MATRECTRANSID"])
        plus = [r for r in rows if text(r["LOCATION"]) == source and text(r["SITEID"]) == site and equal(r["CXQTY"], rec["QUANTITY"])]
        minus = [r for r in rows if text(r["LOCATION"]) == to_loc and equal(r["CXQTY"], ret["QUANTITY"])]
        require(len(plus) == 1 and len(minus) == 1, "Jurnalul SHIPRETURN %s nu inchide sursa si destinatia." % ret["MATRECTRANSID"])
    own = set(ident(r, "MATRECTRANSID") for r in data["mtr"])
    plan["fifo_delete"] = []
    seen = set()
    for layer in data["fifo"]:
        if text(layer.get("REFOBJECT")) != "MATRECTRANS" or blank(layer.get("REFOBJECTID")) or ident(layer, "REFOBJECTID") not in own:
            continue
        require(number(layer["QUANTITY"]).signum() == 0,
                "FIFO %s inca are cantitate pe tranzactia %s. Returul nu a inchis stratul."
                % (layer["INVLIFOFIFOCOSTID"], layer["REFOBJECTID"]))
        lid = ident(layer, "INVLIFOFIFOCOSTID")
        if lid not in seen:
            seen.add(lid)
            plan["fifo_delete"].append(layer)

def plan_invtrans(data, plan):
    parents = rowmap(data["mtr"], "MATRECTRANSID")
    grouped = {}
    plan["invtrans_keep"] = []
    for row in data["invtrans"]:
        mid = ident(row, "MATRECTRANSID")
        parent = parents.get(mid)
        require(parent is not None, "INVTRANS %s nu apartine bonului." % row["INVTRANSID"])
        kind = text(row.get("TRANSTYPE"))
        require(kind in ("TRANSFER", "SHIPTRANSFER", "SHIPRECEIPT", "INSERTITEM"),
                "INVTRANS %s are tipul %s; nu stergem ajustari de stoc." % (row["INVTRANSID"], kind))
        require(text(row.get("ITEMNUM")) == text(parent["ITEMNUM"]) and text(row.get("ORGID")) == text(parent["ORGID"]),
                "INVTRANS %s nu corespunde articolului tranzactiei." % row["INVTRANSID"])
        loc = text(row.get("STORELOC"))
        require(loc in (text(parent.get("FROMSTORELOC")), text(parent.get("TOSTORELOC"))) and
                text(row.get("SITEID")) in (text(parent.get("SITEID")), text(parent.get("FROMSITEID"))),
                "INVTRANS %s nu este pe ruta transferului." % row["INVTRANSID"])
        require(all(blank(row.get(k)) for k in ("BINNUM", "LOTNUM", "CONDITIONCODE")),
                "INVTRANS %s are bin/lot/condition." % row["INVTRANSID"])
        require(blank(row.get("CONSIGNMENT")) or equal(row.get("CONSIGNMENT"), "0"),
                "INVTRANS %s este consignatie." % row["INVTRANSID"])
        require(blank(row.get("CXSENTEBS")) or equal(row.get("CXSENTEBS"), "0"),
                "INVTRANS %s EBS." % row["INVTRANSID"])
        row_qty = number(row["QUANTITY"]).abs()
        if kind == "INSERTITEM" and row_qty.signum() == 0:
            plan["invtrans_keep"].append(row)
            continue
        require(row_qty.compareTo(number(parent["QUANTITY"]).abs()) == 0,
                "INVTRANS %s are alta cantitate decat tranzactia %s." % (row["INVTRANSID"], mid))
        grouped.setdefault(mid, []).append(row)
    for mid, rows in grouped.items():
        keys = set((text(r.get("TRANSTYPE")), text(r.get("STORELOC"))) for r in rows)
        require(len(rows) <= 2 and len(keys) == len(rows),
                "INVTRANS duplicat pentru tranzactia %s." % mid)
    require(not data["invtrans_journal"], "INVTRANS are jurnal CXSTOCURI; nu stergem o ajustare de stoc.")
    own = set(ident(r, "INVTRANSID") for r in data["invtrans"] if ident(r, "INVTRANSID") not in
              set(ident(k, "INVTRANSID") for k in plan["invtrans_keep"]))
    seen = set(ident(r, "INVLIFOFIFOCOSTID") for r in plan.get("fifo_delete", []))
    for layer in data["fifo"]:
        if text(layer.get("REFOBJECT")) != "INVTRANS" or blank(layer.get("REFOBJECTID")) or ident(layer, "REFOBJECTID") not in own:
            continue
        require(number(layer["QUANTITY"]).signum() == 0,
                "FIFO %s inca are cantitate pe INVTRANS %s." % (layer["INVLIFOFIFOCOSTID"], layer["REFOBJECTID"]))
        lid = ident(layer, "INVLIFOFIFOCOSTID")
        if lid not in seen:
            seen.add(lid)
            plan.setdefault("fifo_delete", []).append(layer)


# dispatch
try:
    _dispatch = ext_action
except NameError:
    _dispatch = None
if _dispatch == "fill_plan":
    plan_stock_and_effects(data, run_ctx, plan, moves, lines, source, site, org, received or direct)
    plan["balances"] = []
    if direct:
        plan_direct_transfers(data, plan, moves, lines, source, site)
    elif data["returns"]:
        plan_receipts(data, plan, moves, lines, source, site, apply_stock=False)
        plan_full_return(data, plan, moves, lines, source, site)
    elif received:
        plan_receipts(data, plan, moves, lines, source, site)
    else:
        resolve_origins(data, plan)
    plan_invtrans(data, plan)
elif _dispatch is not None:
    raise Exception("CXCANTRANEXT: ext_action invalid: %s" % str(_dispatch))
