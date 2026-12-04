# CXGLINVUSE: Action Launch Point CXGLINVUSEWF, object INVUSE.
from psdi.mbo import GLFormat, SqlFormat
from psdi.server import MXServer


def get_segment(segments, index):
    if index < len(segments) and segments[index]:
        return segments[index].strip()
    return ""


def has_required_segments(gl_format, segments):
    for index in range(gl_format.getSegmentCount()):
        if not gl_format.isSegmentRequired(index):
            continue
        value = get_segment(segments, index)
        if not value or value == gl_format.segmentPlaceHolder(index):
            return False
    return True


def validate_issue_debit(gl_format, segments, document_number, line_number):
    ledger_account = get_segment(segments, 3)
    activity = get_segment(segments, 4)
    if not ledger_account.startswith("6") or not activity.startswith("1"):
        return
    analysis = get_segment(segments, 5)
    if not analysis or analysis == "0000" or analysis == gl_format.segmentPlaceHolder(5):
        service.error("cfrinvuse", "glanalysisrequired", [
            document_number,
            line_number,
            ledger_account,
            activity,
        ])


def is_labor_to_labor_without_accounting(line):
    # Aceeasi regula ca la formarea conturilor: TRANSFER in acelasi site,
    # intre doua locatii LABOR, fara destinatie CASARE.
    if line.getString("USETYPE") != "TRANSFER":
        return False
    site_id = line.getString("SITEID")
    if not site_id or line.getString("TOSITEID") != site_id:
        return False
    if not line.getString("FROMSTORELOC") or not line.getString("TOSTORELOC"):
        return False
    if "CASARE" in line.getString("TOSTORELOC").upper():
        return False
    source = line.getMboSet(
        "$CXGLINVUSE_FROM", "LOCATIONS",
        "location = :fromstoreloc and siteid = :siteid and orgid = :orgid"
    ).getMbo(0)
    if source is None or source.getString("TYPE") != "LABOR":
        return False
    destination = line.getMboSet(
        "$CXGLINVUSE_TO", "LOCATIONS",
        "location = :tostoreloc and siteid = :tositeid and orgid = :orgid"
    ).getMbo(0)
    return destination is not None and destination.getString("TYPE") == "LABOR"


def validate_gl_accounts(document):
    document_number = document.getString("INVUSENUM")
    org_id = document.getString("ORGID")
    lines = document.getMboSet("INVUSELINE")
    fields = (
        ("GLDEBITACCT", "Cont de debit GL"),
        ("GLCREDITACCT", "Cont de credit GL"),
    )
    verified_accounts = set()
    server = MXServer.getMXServer()
    accounts = server.getMboSet("CHARTOFACCOUNTS", server.getSystemUserInfo())
    try:
        index = 0
        line = lines.getMbo(index)
        while line is not None:
            if not line.toBeDeleted():
                line_number = line.getString("INVUSELINENUM")
                is_issue = line.isIssue()
                # Exceptia se aplica doar cand AMBELE conturi sunt goale.
                allow_empty_accounts = (
                    not line.getString("GLDEBITACCT").strip()
                    and not line.getString("GLCREDITACCT").strip()
                    and is_labor_to_labor_without_accounting(line)
                )
                for attribute, label in fields:
                    account = line.getString(attribute)
                    params = [
                        document_number,
                        line_number,
                        label,
                        account if account.strip() else "(gol)",
                        org_id,
                    ]
                    if not account.strip():
                        if allow_empty_accounts:
                            continue
                        service.error("cfrinvuse", "glaccountincomplete", params)

                    gl_format = GLFormat(account, False, org_id)
                    segments = gl_format.getSegments()
                    if is_issue and attribute == "GLDEBITACCT":
                        validate_issue_debit(gl_format, segments, document_number, line_number)
                    if not has_required_segments(gl_format, segments):
                        service.error("cfrinvuse", "glaccountincomplete", params)
                    if account in verified_accounts:
                        continue
                    query = SqlFormat("orgid = :1 and glaccount = :2")
                    query.setObject(1, "CHARTOFACCOUNTS", "ORGID", org_id)
                    query.setObject(2, "CHARTOFACCOUNTS", "GLACCOUNT", account)
                    accounts.setWhere(query.format())
                    accounts.reset()
                    if accounts.isEmpty():
                        service.error("cfrinvuse", "glaccountmissing", params)
                    verified_accounts.add(account)
            index += 1
            line = lines.getMbo(index)
    finally:
        try:
            accounts.cleanup()
        finally:
            accounts.close()

validate_gl_accounts(mbo)
