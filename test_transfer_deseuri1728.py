# Ticket #1728 - recunoasterea transferului de deseuri nepericuloase, cod 45.
# Ruleaza: python3 test_transfer_deseuri1728.py
import pathlib

src = pathlib.Path(__file__).with_name("CXINVUSELINETEST.py").read_text()
start = src.index("def esteTransferDeseuri1728")
end = src.index("#####################################\n# Running Code")
ns = {}
exec(src[start:end], ns)
rec = ns["esteTransferDeseuri1728"]

# bon 15298: ambele gestiuni de deseuri, cod 45, sursa nu e piese defecte
assert rec(True, True, False, "45") is True
# doar sursa, sau doar destinatia
assert rec(True, False, False, "45") is True
assert rec(False, True, False, "45") is True
# piese defecte -> deseuri ramane pe regula veche
assert rec(True, True, True, "45") is False
assert rec(False, True, True, "45") is False
# alt cod tip gestiune, sau nici o gestiune de deseuri
assert rec(True, True, False, "21") is False
assert rec(False, False, False, "45") is False

print("ok")
