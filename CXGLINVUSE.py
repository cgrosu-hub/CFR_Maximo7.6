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
