#-------------------------------------------------------------
# Autoscript:       CXINVUSELINE_HELP
# AUTHOR:           Andreea
# Version:          4.0
#-------------------------------------------------------------
from psdi.mbo import Mbo, MboConstants
from psdi.server import MXServer
from psdi.security import UserInfo
from psdi.mbo import SqlFormat
from psdi.util import MXApplicationException
from psdi.webclient.system.session import WebClientSession
from java.io import FileOutputStream


delimitator='-'
# Define functions

def setDebitCreditAccountRec(contD, contC,app,mbo):
    if app in ['CXRECEIPTS','CXINVUSAGE2','CXSHIPREC']:	    
        mbo.setValue('GLDEBITACCT', contD+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
        # activitate pui 27000 si centru profit 8000
        mbo.setValue('GLCREDITACCT', contC+'-27000-0000-8000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)  

def setDebitCreditAccountRecAlimPublica(contD, contC,app,mbo):
    if app in ['CXRECEIPTS','CXINVUSAGE2','CXSHIPREC']:	    
        mbo.setValue('GLDEBITACCT', contD+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
        # activitate pui 00000 si centru profit 0000
        mbo.setValue('GLCREDITACCT', contC+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)

def setDebitCreditAccountRecNot7(contD, contC,app,mbo):
    if app in ['CXRECEIPTS','CXINVUSAGE2','CXSHIPREC']:	    
        mbo.setValue('GLDEBITACCT', contD+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
        # activitate pui 00000 si centru profit 0000
        mbo.setValue('GLCREDITACCT', contC+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)  


def setDebitCreditAccountRecDESEURIPERICULOASE(contD, contC,app,mbo):
    if app in ['CXRECEIPTS','CXINVUSAGE2','CXSHIPREC']:	    
        mbo.setValue('GLDEBITACCT', contD+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
        # activitate pui 27000 si centru profit 8000
        mbo.setValue('GLCREDITACCT', contC+'-00000-0000-8000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)  

def setDebitCreditAccountRecCXPIESERECUPERATE(contD, contC,app,mbo):
    if app in ['CXRECEIPTS','CXINVUSAGE2','CXSHIPREC']:	    
        mbo.setValue('GLDEBITACCT', contD+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
        # activitate pui 27000 si centru profit 8000
        mbo.setValue('GLCREDITACCT', contC+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)  


def setDebitCreditAccount(contD, contC,app,mbo):
    if app =='CXINVUSAGE2':
        if mbo.getString('USETYPE') in ['ISSUE','TRANSFER']:
            #service.log_info('*** contD *** ' + contD)
            #service.log_info('*** contC *** ' + contC)
            mbo.setValue('GLDEBITACCT', contD+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
            mbo.setValue('GLCREDITACCT', contC+'-00000-0000-0000-0000-000000', mbo.NOACCESSCHECK | mbo.NOVALIDATION)
                                               
def setFunctiuneU(cont451,app,mbo):
    if app =='CXINVUSAGE2':
        # la transfer sau consum alimentare locomotiva alta regionala
        #inlocuim functiunea din contul 451 cu cea de tip U conform regulilor definite in domeniul CXDECONTREG
        cont451 = cont451.split(delimitator, 2)
        #determina functiunea de tip U pe baza regionalei destinatie - comparam ultimele 2 caractere din cod regionala si 
        #cod functiune din domeniul CXDECONTREG
        codDestinatie = mbo.getString('TOSITEID')[-2:]
        functiuneU = mbo.getMboSet('$CXFUNCTIUNE_U', 'ALNDOMAIN', "domainid='CXDECONTREG' and siteid=:siteid and orgid=:orgid and RIGHT(value,2)='"+codDestinatie+"'").getMbo(0)
        if functiuneU:
            functiune = functiuneU.getString('VALUE')
            cont451 = cont451[0]+'-' + functiune + '-' + cont451[2]
            return cont451
        #else:
            #cont451 = cont451[0]+'-' + "???" + '-' + cont451[2]
            #return cont451
            
def setFunctiuneC(cont481,app,mbo):
    if app =='CXINVUSAGE2':
        #inlocuim functiunea din contul 481 cu cea de tip Central conform regulilor definite in domeniul CXBALANTE
        cont481 = cont481.split(delimitator, 2)
        #determina functiunea de tip Central pe baza legaturii dintre regionala sursa si cod functiune din domeniul CXBALANTE
        functiuneC = mbo.getMboSet('$CXFUNCTIUNE_U', 'ALNDOMAIN', "domainid='CXBALANTE' and siteid=:siteid and orgid=:orgid").getMbo(0)
        if functiuneC:
            functiune = functiuneC.getString('VALUE')
            cont481 = cont481[0]+'-' + functiune + '-' + cont481[2]
            return cont481
        #else:
            #cont481 = cont481[0]+'-' + '???' + '-' + cont481[2]
            #return cont481
            
    
def returnDebit(contDeTransformat,contDebitComplet):
    contTransformat = contDeTransformat.split(delimitator, 3) 
    contDebitComplet = contDebitComplet + '-' + contTransformat[3]
    return contDebitComplet

def returnCredit(contDeTransformatC,contCreditComplet):    
    contTransformatC = contDeTransformatC.split(delimitator, 3) 
    contCreditComplet = contCreditComplet + '-' + contTransformatC[3]
    return contCreditComplet