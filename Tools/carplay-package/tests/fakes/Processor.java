package de.vw.mib.asl.internal.smartphoneintegration.processor;

import de.vw.mib.asl.internal.smartphoneintegration.target.HsmTarget;

/** Test double with the members the reconnect action calls. Not taken from the firmware. */
public final class Processor {
    public static Processor current=new Processor();
    public static HsmTarget target=new HsmTarget();
    /** Technology 2 is CarPlay here, so a test sees whether the mapped value is used. */
    public int mapTechnologyToServiceType(int technology){return technology+1;}
    public static Processor getInstance(){return current;}
    public HsmTarget getTarget(){return target;}
}
