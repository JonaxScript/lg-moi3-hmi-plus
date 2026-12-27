package de.vw.mib.asl.internal.smartphoneintegration.common;

/** Test double, see Processor. */
public final class SmartPhoneIntegrationGlobalProperyAccessor {
    public static DeviceASLExtended device;
    public DeviceASLExtended getCurrentConnectedDevice(){return device;}
}
