# ponytail: self-check local pentru helperii din CXINVUSELINEFIFO (fara Maximo).
# python CXINVUSELINEFIFO_check.py


def fmt_num(value):
    if value is None:
        return "-"
    text = ("%.4f" % float(value)).rstrip("0").rstrip(".")
    if text == "-0":
        text = "0"
    return text.replace(".", ",")


def needs_layer_warn(first_qty, qty):
    if first_qty is None or qty <= 0:
        return False
    return qty > first_qty + 1e-9


assert fmt_num(9.41) == "9,41"
assert fmt_num(9.4100) == "9,41"
assert fmt_num(10) == "10"
assert needs_layer_warn(2.0, 4.0) is True
assert needs_layer_warn(2.0, 2.0) is False
assert needs_layer_warn(2.0, 1.5) is False
print("CXINVUSELINEFIFO_check OK")
