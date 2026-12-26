package de.vw.mib.asl.baseservice.phoneconnectionmanager;

/** Test double, see Processor. The real service type value is read from the firmware at run time. */
public interface PhoneConnectionManagerBaseServiceAPI {
    Requests requests();
    interface Requests {void reconnectService(Response response,String id,int service);}
    interface Response {class Adapter implements Response {}}
    interface Enumerations {interface ServiceType {int SERVICETYPE_CARPLAY=30;}}
}
