################################################
#
# AUTOSCRIPT:  CXINVUSELINEFIFO
# OBJECT:     INVUSE / INVUSELINE
# APP:        CXINVUSAGE2
# USETYPE:    ISSUE, TRANSFER
#
# La salvare:
#  1) UNITCOST = pretul primului strat FIFO din INVLIFOFIFOCOST
#     - la introducerea liniei (toBeAdded / onadd): mereu
#     - ulterior: doar daca UNITCOST e gol (null)
#  2) Daca QUANTITY > cantitatea primului strat: avertizare (NU blocheaza)
#     cu straturile FIFO: data, cantitate, pret.
#     Mai multe linii -> un singur mesaj agregat.
#
# Launch points (Object):
#  - CXFIFOINVUSE     : INVUSE     / Save / Before Save
#  - CXFIFOINVUSELINE : INVUSELINE / Save / Before Save
#    (numele CXFIFO* e inainte de CXINITINVUSELINE alfabetic —
#     CXINVUSELINETEST recalculeaza CXTOTALCOST din LINECOST la Add)
#
# Compatibil cu:
#  - CXINVUSELINETEST / CXINITINVUSELINE (nu atinge UNITCOST)
#  - CXINVUSELINEACTUALDATE (doar ACTUALDATE)
#  - CXINVUSECODGEST (doar CXCODCUSTODIE pe ITEMNUM)
#
# Mesaj Maximo (WARNING, Display Method = MSGBOX sau similar):
#  Group: CXFIFO
#  Key:   LAYERSWARN
#  Value: {0}
#
################################################

from java.lang import Math
from java.text import SimpleDateFormat
from psdi.mbo import MboConstants
from psdi.util import MXApplicationException

APP_NAME = "CXINVUSAGE2"
ALLOWED_USE = ("ISSUE", "TRANSFER")
SKIP_STATUS = ("COMPLETE", "CANCELLED")
DATE_FMT = SimpleDateFormat("dd.MM.yyyy")
FLAGS = MboConstants.NOACCESSCHECK

# ponytail: bucket pe durata unui save UI (cheie=id(invuse)).
# Nu e lock global; suficient pentru save din CXINVUSAGE2.
_WARN = {}


def _log(msg):
    service.log_info("CXINVUSELINEFIFO: " + str(msg))


def _app_ok(target):
    candidates = []
    try:
        candidates.append(target.getThisMboSet().getParentApp())
    except Exception:
        pass
    try:
        owner = target.getOwner()
        if owner is not None:
            candidates.append(owner.getThisMboSet().getParentApp())
    except Exception:
        pass
    try:
        wcs = service.webclientsession()
        if wcs:
            candidates.append(wcs.getCurrentAppId())
    except Exception:
        pass
    for app in candidates:
        if app and str(app).upper() == APP_NAME:
            return True
    _log("skip app candidates=%s" % [str(a) for a in candidates if a])
    return False


def _is_new_line(line):
    try:
        if onadd:
            return True
    except NameError:
        pass
    try:
        return line.toBeAdded()
    except Exception:
        return False


def _fmt_num(value):
    if value is None:
        return "-"
    text = ("%.4f" % float(value)).rstrip("0").rstrip(".")
    if text == "-0":
        text = "0"
    return text.replace(".", ",")


def _fmt_date(value):
    if value is None:
        return "-"
    try:
        return DATE_FMT.format(value)
    except Exception:
        return str(value)


def _line_qty(line):
    if line.isNull("QUANTITY"):
        return 0.0
    return Math.abs(line.getDouble("QUANTITY"))


def _should_set_unitcost(line):
    if _is_new_line(line):
        return True
    return line.isNull("UNITCOST")


def _fifo_layers(line):
    """Straturi INVLIFOFIFOCOST cu sold > 0, ordine FIFO (COSTDATE, ID)."""
    if line.isNull("ITEMNUM") or line.isNull("SITEID") or line.isNull("FROMSTORELOC"):
        return []

    # Maximo pastreaza CONDITIONCODE fie null, fie ''; ambele = "fara conditie".
    cond = ""
    if not line.isNull("CONDITIONCODE"):
        cond = line.getString("CONDITIONCODE").strip()

    where = (
        "itemnum = :itemnum and siteid = :siteid and location = :fromstoreloc "
        "and quantity > 0"
    )
    if cond:
        where = where + " and conditioncode = :conditioncode"
    else:
        where = where + " and (conditioncode is null or conditioncode = '')"

    ms = None
    layers = []
    try:
        ms = line.getMboSet("$CXFIFOLAYERS", "INVLIFOFIFOCOST", where)
        ms.setOrderBy("COSTDATE ASC, INVLIFOFIFOCOSTID ASC")
        ms.reset()
        row = ms.moveFirst()
        while row is not None:
            layers.append({
                "qty": row.getDouble("QUANTITY"),
                "cost": row.getDouble("UNITCOST"),
                "date": None if row.isNull("COSTDATE") else row.getDate("COSTDATE"),
            })
            row = ms.moveNext()
    finally:
        if ms is not None:
            try:
                ms.cleanup()
            except Exception:
                pass
    _log(
        "straturi=%s item=%s loc=%s site=%s"
        % (len(layers), line.getString("ITEMNUM"), line.getString("FROMSTORELOC"), line.getString("SITEID"))
    )
    return layers


def _set_unitcost(line, layers):
    if not layers:
        _log("fara straturi FIFO pentru linia %s" % line.getString("INVUSELINENUM"))
        return False
    if not _should_set_unitcost(line):
        _log(
            "skip UNITCOST (linie existenta, deja completat) linia=%s val=%s"
            % (line.getString("INVUSELINENUM"), line.getString("UNITCOST"))
        )
        return False
    first_cost = layers[0]["cost"]
    # UNITCOST = cost real; DISPLAYUNITCOST = coloana "pu Fifo" din CXINVUSAGE2.
    line.setValue("UNITCOST", first_cost, FLAGS)
    try:
        line.setValue("DISPLAYUNITCOST", first_cost, FLAGS)
    except Exception:
        pass
    # CXINITINVUSELINE aduna CXTOTALCOST din LINECOST; tin LINECOST aliniat.
    if not line.isNull("QUANTITY"):
        qty = line.getDouble("QUANTITY")
        line.setValue("LINECOST", first_cost * qty, FLAGS)
        try:
            line.setValue("DISPLAYLINECOST", first_cost * qty, FLAGS)
        except Exception:
            pass
    _log(
        "UNITCOST/DISPLAYUNITCOST=%s pe linia %s item=%s (primul strat qty=%s)"
        % (
            _fmt_num(first_cost),
            line.getString("INVUSELINENUM"),
            line.getString("ITEMNUM"),
            _fmt_num(layers[0]["qty"]),
        )
    )
    return True


def _warn_block(line, layers, qty):
    first = layers[0]
    lines_out = []
    lines_out.append(
        "Linia %s | Articol %s | Cerut %s > primul strat %s @ %s (%s)"
        % (
            line.getString("INVUSELINENUM") or "-",
            line.getString("ITEMNUM") or "-",
            _fmt_num(qty),
            _fmt_num(first["qty"]),
            _fmt_num(first["cost"]),
            _fmt_date(first["date"]),
        )
    )
    lines_out.append("Straturi FIFO (data | cantitate | pret):")
    for layer in layers:
        lines_out.append(
            "  %s | %s | %s"
            % (_fmt_date(layer["date"]), _fmt_num(layer["qty"]), _fmt_num(layer["cost"]))
        )
    return "\n".join(lines_out)


def _needs_layer_warn(layers, qty):
    if not layers or qty <= 0:
        return False
    return qty > layers[0]["qty"] + 1e-9


def _bucket_key(invuse):
    # id(mbo) e stabil pe durata aceluiasi save in memorie
    return str(id(invuse))


def _remember_warn(invuse, block):
    key = _bucket_key(invuse)
    _WARN.setdefault(key, []).append(block)


def _flush_warn(invuse):
    key = _bucket_key(invuse)
    blocks = _WARN.pop(key, None)
    if not blocks:
        return
    text = "\n\n".join([str(b) for b in blocks])
    invuse.getThisMboSet().addWarning(
        MXApplicationException("CXFIFO", "LAYERSWARN", [text])
    )
    _log("avertizare FIFO agregata (%s linii)" % len(blocks))


def _process_line(line, invuse_for_warn):
    if line.toBeDeleted():
        return
    usetype = line.getString("USETYPE")
    if usetype not in ALLOWED_USE:
        return
    if line.isNull("ITEMNUM") or line.isNull("FROMSTORELOC"):
        return

    layers = _fifo_layers(line)
    _set_unitcost(line, layers)

    qty = _line_qty(line)
    if _needs_layer_warn(layers, qty):
        block = _warn_block(line, layers, qty)
        if invuse_for_warn is not None:
            _remember_warn(invuse_for_warn, block)
        else:
            line.getThisMboSet().addWarning(
                MXApplicationException("CXFIFO", "LAYERSWARN", [block])
            )


def _process_invuse(invuse):
    status = invuse.getString("STATUS")
    if status in SKIP_STATUS:
        _log("skip STATUS=%s" % status)
        return

    line_set = invuse.getMboSet("INVUSELINE")
    idx = 0
    line = line_set.getMbo(idx)
    while line is not None:
        _process_line(line, invuse)
        idx += 1
        line = line_set.getMbo(idx)
    _flush_warn(invuse)


def _process_invuseline(line):
    owner = line.getOwner()
    if owner is not None and owner.getString("STATUS") in SKIP_STATUS:
        return
    # Aggregarea se face pe INVUSE Before Save; aici doar UNITCOST.
    # Daca nu exista owner (caz rar), procesam si avertizarea pe linie.
    if owner is None:
        _process_line(line, None)
        return

    usetype = line.getString("USETYPE")
    if usetype not in ALLOWED_USE:
        return
    if line.isNull("ITEMNUM") or line.isNull("FROMSTORELOC"):
        return
    layers = _fifo_layers(line)
    _set_unitcost(line, layers)


#####################################
# Running
#####################################
_log("start launchPoint=%s" % str(launchPoint))

if not _app_ok(mbo):
    _log("skip app != %s" % APP_NAME)
elif mbo.isBasedOn("INVUSE"):
    _process_invuse(mbo)
elif mbo.isBasedOn("INVUSELINE"):
    _process_invuseline(mbo)
else:
    _log("skip obiect necunoscut")

_log("end")
