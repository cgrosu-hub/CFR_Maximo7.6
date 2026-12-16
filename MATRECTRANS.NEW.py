################################################
#
# AUTOSCRIPT:       MATRECTRANS.NEW
# Elimina data implicita introdusa de sistem la receptia unei comenzi de achizitie
# pentru receptii transferuri, seteaza actual date to shipment.shipdate
#
################################################


appName = mbo.getThisMboSet().getParentApp()
if appName == 'CXRECEIPTS' and mbo.getString('ISSUETYPE') == 'RECEIPT':
#    mboValue = mbo.getMboValue('ACTUALDATE')
        #currDate = mboValue.getCurrentValue().asDate() 
#    prevDate2 = mboValue.getPreviousValue().asDate()
#    if not prevDate2 is not None:
    mbo.setValueNull('ACTUALDATE', mbo.NOACCESSCHECK | mbo.NOVALIDATION | mbo.NOACTION) 
    #mbo.setValueNull('ACTUALDATE', mbo.NOACCESSCHECK | mbo.NOVALIDATION | mbo.NOACTION)
    #dataPo = mbo.getOwner().getDate('ORDERDATE')
    #mbo.setValue('ACTUALDATE', dataPo, mbo.NOACCESSCHECK | mbo.NOVALIDATION)
#824
elif appName == 'CXSHIPREC' and mbo.getString('ISSUETYPE') == 'SHIPRECEIPT':
    #mbo.setValueNull('ACTUALDATE')
    dataBon = mbo.getOwner().getDate('SHIPDATE')
    mbo.setValue('ACTUALDATE', dataBon, mbo.NOACCESSCHECK | mbo.NOVALIDATION)