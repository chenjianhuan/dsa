# -*- coding: utf-8 -*-

Search_Doctor_RequestXML = {
    "requestXML": "<Request><terminalId>wx_mini_client</terminalId><keyWord>keyWord*</keyWord><hospitalId/></Request>"
}
Search_Doctor_Method = "patient.opregister.SearchLocOrDoctor.ih"

Get_Doctor_Info_requestXML = {
    "requestXML": "<Request><terminalId>wx_mini_client</terminalId><regNo>regNo*</regNo><departmentCode/><doctorCode>doctorCode*</doctorCode></Request>"
}
Get_Doctor_Info_Method = 'patient.opregister.GetDoctorCenterInfo.ih'

Go_Homepage_RequestXML = {
    "requestXML": "<Request><terminalId>wx_mini_client</terminalId><departmentCode>departmentCode*</departmentCode><clinicGroupId>clinicGroupId*</clinicGroupId><doctorCode>doctorCode*</doctorCode><visitType>N</visitType></Request>"
}
Go_Homepage_Method = "patient.opregister.getdoctorschedule"

Lock_Body = {
    "body": {
        "apiCode": "patient.opregister.lockorder.ih",
        "apiVersion": "v2.0",
        "force": 0,
        "data": {

            "requestXML": "<Request><terminalId>wx_mini_client</terminalId><authToken>authToken#</authToken><regNo>regNo#</regNo><scheduleCode>scheduleCode#</scheduleCode><scheduleDate>scheduleDate#</scheduleDate><scheduleToken>scheduleToken#</scheduleToken><force>0</force></Request>"
        }
    }
}

Lock_Method = "gateway.message-queue.api-queuing"