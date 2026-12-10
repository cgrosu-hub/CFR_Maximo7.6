#-------------------------------------------------------------
# AUTOSCRIPT:			CXINVUSECODGEST
# DESCRIPTION:			Invuseline.Itemnum run action
#                       sets COMMODITYGROUP from INVENTORY.CXCODTIPGESTIUNE
#                       sets CXCODCUSTODIE from INVENTORY.CXCODCUSTODIE
#                       permite modificarea valorilor de catre utilizator
# AUTHOR:				Fernando Prajitura
# Created:				31 oct 2024
# LOGLEVEL:				ERROR
#-------------------------------------------------------------

from psdi.mbo import Mbo, MboConstants
from psdi.server import MXServer
from psdi.security import UserInfo
from psdi.mbo import SqlFormat
from psdi.webclient.system.session import WebClientSession
from java.io import FileOutputStream

service.log_info('*** Starting Script CXINVUSECODGEST ***')


#####################################
# Running Code
#####################################

mxServer = MXServer.getMXServer()

#variabila folosita pt a genera nota contabila corecta in cazul suprascrierii codului tip gestiune cu cel din inventar
codTipGestiuneInventar = '00'

    
# set cod tip gestiune din inventar daca are valoare acolo
articolInventar = mbo.getMboSet('$CXArtInventar', 'INVENTORY', "location=:fromstoreloc and siteid=:siteid and itemnum=:itemnum").getMbo(0)
if articolInventar:
    if not articolInventar.isNull('CXCODTIPGESTIUNE'):
        # scos randul de mai jos pentru a seta commoditygroup sa fie primar, nu secundar
        #mbo.setValue('COMMODITYGROUP', articolInventar.getString('CXCODTIPGESTIUNE'))
        mbo.setValue('CXCODCUSTODIE', articolInventar.getString('CXCODTIPGESTIUNE'))
        
    # nu se mai foloseste codcustodie, doar primar si secundar
    # aduce cod custodie daca exista in inventory
    #if not articolInventar.isNull('CXCODCUSTODIE'):
                #mbo.setValue('CXCODCUSTODIE', articolInventar.getString('CXCODCUSTODIE'), mbo.NOACCESSCHECK | mbo.NOVALIDATION)