# Ticket #1724 - verifica inlocuirea componentelor 5 si 6 din GLDEBITACCT.
# Ruleaza: python3 test_gldebit_activitate1724.py
import pathlib

src = pathlib.Path(__file__).with_name("CXINVUSELINETEST.py").read_text()
start = src.index("def glDebitActivitate1724")
end = src.index("def applyIssueDebitActivitate1724")
ns = {}
exec(src[start:end], ns)
gl = ns["glDebitActivitate1724"]

debit = "C07-E721-79403-6030000000-00000-0000-0000-0000-000000"
control = "C07-E721-79403-??????????-12102-2000-????-????-??????"
assert gl(debit, control) == "C07-E721-79403-6030000000-12102-2000-0000-0000-000000"

# suprascrie si o activitate aleasa manual
manual = "C07-E721-79403-6030000000-99999-1111-0000-0000-000000"
assert gl(manual, control) == "C07-E721-79403-6030000000-12102-2000-0000-0000-000000"

# ? sau gol: ramane zeroul de pe debit, componenta cealalta se copiaza
partial = "C07-E721-79403-??????????-?????-2000"
assert gl(debit, partial) == "C07-E721-79403-6030000000-00000-2000-0000-0000-000000"
gol = "C07-E721-79403-??????????--2000"
assert gl(debit, gol) == "C07-E721-79403-6030000000-00000-2000-0000-0000-000000"
ambele = "C07-E721-79403-??????????-?????-????"
assert gl(debit, ambele) == debit

# control fara componenta 6
scurt = "C07-E721-79403-??????????-12102"
assert gl(debit, scurt) == "C07-E721-79403-6030000000-12102-0000-0000-0000-000000"

# debit inca neformat: nu inventam componente
assert gl("???-????-?????-6030000000", control) == "???-????-?????-6030000000"
assert gl("", control) == ""
assert gl(debit, "") == debit

print("ok")
