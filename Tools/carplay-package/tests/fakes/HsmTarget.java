package de.vw.mib.asl.internal.smartphoneintegration.target;

import de.vw.mib.asl.baseservice.phoneconnectionmanager.PhoneConnectionManagerBaseServiceAPI;
import de.vw.mib.asl.internal.smartphoneintegration.common.SmartPhoneIntegrationGlobalProperyAccessor;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;

/** Test double, see Processor. The phone manager behind it implements the head unit's real interfaces. */
public final class HsmTarget implements InvocationHandler {
    public String request;
    public SmartPhoneIntegrationGlobalProperyAccessor getGlobalProperties(){return new SmartPhoneIntegrationGlobalProperyAccessor();}
    public PhoneConnectionManagerBaseServiceAPI getPhoneConnectionManagerBaseService(){return proxy(PhoneConnectionManagerBaseServiceAPI.class);}
    private <T> T proxy(Class<T> type){return type.cast(Proxy.newProxyInstance(type.getClassLoader(),new Class<?>[]{type},this));}
    @Override public Object invoke(Object self,Method method,Object[] args){
        if(method.getName().equals("requests"))return proxy(PhoneConnectionManagerBaseServiceAPI.Requests.class);
        if(!method.getName().equals("reconnectService"))throw new AssertionError(method);
        if(args[1].equals("throws"))throw new IllegalStateException("service gone");
        request=args[0].getClass().getSimpleName()+" "+args[1]+" "+args[2];
        return null;
    }
}
