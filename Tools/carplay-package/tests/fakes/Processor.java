package de.vw.mib.asl.internal.smartphoneintegration.processor;

import de.vw.mib.asl.baseservice.phoneconnectionmanager.PhoneConnectionManagerBaseServiceAPI;

/** Test double with the members the reconnect action resolves by name. Not taken from the firmware. */
public final class Processor {
    public static Processor current=new Processor();
    public static Device device;
    public static String request;

    public static Processor getInstance(){return current;}
    public Target getTarget(){return new Target();}
    public int mapTechnologyToServiceType(int technology){return technology*10;}

    static final class Target extends BaseTarget {
        Properties getGlobalProperties(){return new Properties();}
    }
    static class BaseTarget {
        public PhoneConnectionManagerBaseServiceAPI getPhoneConnectionManagerBaseService(){return new Manager();}
    }
    static final class Properties {public Device getCurrentConnectedDevice(){return device;}}
    public static final class Device {
        final String id;final int technology;
        public Device(String id,int technology){this.id=id;this.technology=technology;}
        public String getUniqueDeviceID(){return id;}
        public int getCurrentConnectedTechnology(){return technology;}
    }
    private static final class Manager implements PhoneConnectionManagerBaseServiceAPI {
        public Requests requests(){
            return new Requests(){
                public void reconnectService(Response response,String id,int service){
                    if(id.equals("throws"))throw new IllegalStateException("service gone");
                    request=response.getClass().getSimpleName()+" "+id+" "+service;
                }
            };
        }
    }
}
