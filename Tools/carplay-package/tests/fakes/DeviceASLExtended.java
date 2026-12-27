package de.vw.mib.asl.internal.smartphoneintegration.common;

/** Test double, see Processor. */
public final class DeviceASLExtended {
    private final String id;
    private final int technology;
    public DeviceASLExtended(String id,int technology){this.id=id;this.technology=technology;}
    public String getUniqueDeviceID(){return id;}
    public int getCurrentConnectedTechnology(){return technology;}
}
