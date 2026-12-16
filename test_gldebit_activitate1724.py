# Ticket #1342 - copierea componentelor 5 si 6 doar daca pe debit sunt 00000 / 0000.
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

# valoare manuala: se pastreaza
manual = "C07-E721-79403-6030000000-99999-1111-0000-0000-000000"
assert gl(manual, control) == manual

# doar una e zero: se copiaza doar aceea
doar5 = "C07-E721-79403-6030000000-00000-1111-0000-0000-000000"
assert gl(doar5, control) == "C07-E721-79403-6030000000-12102-1111-0000-0000-000000"
doar6 = "C07-E721-79403-6030000000-99999-0000-0000-0000-000000"
assert gl(doar6, control) == "C07-E721-79403-6030000000-99999-2000-0000-0000-000000"

# ? sau gol pe gestiune: pe debit ramane 00000 / 0000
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
