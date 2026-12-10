# ponytail: self-check local (fara Maximo). python3 CXALIGNFIFODATE_check.py

INBOUND_CXREF = (
    "INITIAL",
    "RECEIPT",
    "SHIPRECEIPT",
    "TRANSFER",
    "RETURN",
    "SHIPRETURN",
)


def inbound_sql_list():
    return ",".join(["'%s'" % x for x in INBOUND_CXREF])


assert "RECEIPT" in INBOUND_CXREF
assert "RETURN" in INBOUND_CXREF
assert "ISSUE" not in INBOUND_CXREF
assert "SHIPTRANSFER" not in INBOUND_CXREF
assert inbound_sql_list().startswith("'INITIAL'")
print("CXALIGNFIFODATE_check OK")
