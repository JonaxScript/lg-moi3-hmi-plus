package moi3.performance;

import de.vw.mib.asl.internal.smartphoneintegration.common.DeviceASLExtended;
import de.vw.mib.asl.internal.smartphoneintegration.common.SmartPhoneIntegrationGlobalProperyAccessor;
import de.vw.mib.asl.internal.smartphoneintegration.processor.Processor;
import java.lang.reflect.Field;

/** Presses "Reconnect CarPlay" of the shipped classes against a fake phone manager. */
public final class ReconnectCheck {
    private static void press(DeviceASLExtended device,String request,String status)throws Exception{
        SmartPhoneIntegrationGlobalProperyAccessor.device=device;Processor.target.request=null;
        Field field=CarplaySettings.class.getDeclaredField("reconnectStatus");field.setAccessible(true);field.set(null,null);
        CarplaySettings.select(CarplaySettings.RECONNECT,0);
        if(!status.equals(field.get(null))||!java.util.Objects.equals(request,Processor.target.request))
            throw new AssertionError(field.get(null)+" / "+Processor.target.request+", expected "+status+" / "+request);
    }
    public static void main(String[] args)throws Exception{
        System.setProperty("moi3.oncar","true");
        System.setProperty("moi3.cluster.settings.file",args[0]+"/cluster.ini");
        System.setProperty("moi3.carplay.ready.file",args[0]+"/ready");
        for(String[] file:new String[][]{{"ready","1\n"},{"map-sources.ini","cluster=native_navigation\nnavigation_tile=native_navigation\n"},
                {"map-selection.ini","cluster=carplay\nnavigation_tile=native_navigation\n"}})
            java.nio.file.Files.write(java.nio.file.Paths.get(args[0],file[0]),file[1].getBytes("US-ASCII"));
        ClusterMapSettings.reload();CarplaySettings.reload();
        press(new DeviceASLExtended("iPhone-1",2),"Adapter iPhone-1 3","maps.status.restartRequested");
        press(new DeviceASLExtended("Pixel",3),null,"vehicle.status.temporary");
        press(new DeviceASLExtended("",2),null,"vehicle.status.temporary");
        press(null,null,"vehicle.status.temporary");
        press(new DeviceASLExtended("throws",2),null,"maps.status.restartFailed");
        System.out.println("RECONNECT_OK 5 cases");
    }
}
