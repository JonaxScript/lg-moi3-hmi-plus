package moi3.performance;

import com.lge.mib3oi.dsi.base.ServiceManager;
import de.vw.mib.asl.clientapi.ASLClientAPIRegistry;
import de.vw.mib.asl.clientapi.car.etrak.charging.EtrakChargingAPI;
import de.vw.mib.asl.framework.api.dsiproxy.DSIProxy;
import de.vw.mib.asl.framework.api.dsiproxy.DSIProxyFactory;
import de.vw.mib.asl.framework.api.dsiproxy.DSIServiceStateListener;
import org.dsi.ifc.base.DSIListener;
import org.dsi.ifc.cardrivingcharacteristics.CharismaViewOptions;
import org.dsi.ifc.cardrivingcharacteristics.DSICarDrivingCharacteristics;
import org.dsi.ifc.cardrivingcharacteristics.DSICarDrivingCharacteristicsListener;
import org.dsi.ifc.carhybrid.DSICarHybrid;
import org.dsi.ifc.carhybrid.DSICarHybridListener;
import org.dsi.ifc.carhybrid.HybridChargeTrend;
import org.dsi.ifc.generalvehiclestates.DSIGeneralVehicleStates;
import org.dsi.ifc.generalvehiclestates.DSIGeneralVehicleStatesListener;
import org.dsi.ifc.global.CarViewOption;
import org.dsi.ifc.powermanagement.ClampSignal;
import org.dsi.ifc.powermanagement.DSIPowerManagement;
import org.dsi.ifc.powermanagement.DSIPowerManagementListener;
import org.osgi.framework.ServiceReference;

/**
 * Reads the hybrid drive and sends the requests of the factory hybrid screen, in the factory's order. The service
 * handling and the meaning of the readbacks follow windowslucker1121's car-tested work for upstream issue #62.
 */
final class HybridVehicle implements HybridControl.Vehicle {
    private static final long RETRY_MS = 5000;
    /** The factory never requests a level; the vehicle moves its own target one step per tap. */
    private static final int FACTORY_LEVEL = 255;

    /**
     * The proxy drops a subscription to a service that is not registered yet, and the vehicle services register
     * after HMI+ starts. Subscribe only once the proxy reports the service, and again after each registration.
     */
    private abstract class Service implements DSIServiceStateListener {
        private final Class<?> type;
        private boolean watched, registered;
        private int registrations, subscription;
        private long retryAt = Long.MIN_VALUE;

        Service(Class<?> type) {this.type = type;}

        abstract void subscribe();
        abstract void invalidate();

        void connect() {
            if (now() < retryAt) return;
            try {
                if (!watched) {
                    proxy.addServiceStateListener(type, 0, this);
                    watched = true;
                }
                int current;
                synchronized (HybridVehicle.this) {
                    if (!registered || ready()) return;
                    current = registrations;
                }
                subscribe();
                synchronized (HybridVehicle.this) {subscription = current;}
            } catch (RuntimeException failure) {
                retryAt = now() + RETRY_MS;
                System.err.println("[HYBRID] " + type.getSimpleName() + " subscription failed: " + failure);
            }
        }

        boolean ready() {return registered && subscription == registrations;}

        public void registered(String name, int instance) {
            if (instance != 0) return;
            synchronized (HybridVehicle.this) {
                registered = true;
                registrations++;
            }
        }

        public void unregistered(String name, int instance) {
            if (instance != 0) return;
            synchronized (HybridVehicle.this) {
                registered = false;
                invalidate();
            }
        }
    }

    private final DSIProxy proxy;
    private final DSICarDrivingCharacteristics driving;
    private final DSICarHybrid hybrid;
    private final DSIPowerManagement power;
    private final DSIGeneralVehicleStates general;
    private Boolean ignition, standstill;
    private CharismaViewOptions options;
    private Integer operationMode, charge;
    private HybridChargeTrend trend;
    private long modeSequence, modeAt, trendSequence, trendAt;
    private EtrakChargingAPI charging;
    private long chargingRetryAt = Long.MIN_VALUE;

    private final DSICarDrivingCharacteristicsListener drivingListener = new DSICarDrivingCharacteristicsListener() {
        public void updateCharismaActiveOperationMode(int value, int valid) {
            synchronized (HybridVehicle.this) {
                operationMode = valid(valid) ? Integer.valueOf(value) : null;
                modeSequence++;
                modeAt = now();
            }
        }
        public void updateCharismaViewOptions(CharismaViewOptions value, int valid) {
            synchronized (HybridVehicle.this) {options = valid(valid) ? value : null;}
        }
        public void asyncException(int code, String message, int request) {
            synchronized (HybridVehicle.this) {operationMode = null;}
        }
    };
    private final DSICarHybridListener hybridListener = new DSICarHybridListener() {
        public void updateHybridCharge(int value, int valid) {
            synchronized (HybridVehicle.this) {charge = valid(valid) ? Integer.valueOf(value) : null;}
        }
        public void updateHybridChargeTrend(HybridChargeTrend value, int valid) {
            synchronized (HybridVehicle.this) {
                trend = valid(valid) ? value : null;
                trendSequence++;
                trendAt = now();
            }
        }
        public void asyncException(int code, String message, int request) {
            synchronized (HybridVehicle.this) {trend = null;}
        }
    };
    private final DSIPowerManagementListener powerListener = new DSIPowerManagementListener() {
        public void updateClampSignal(ClampSignal value, int valid) {
            synchronized (HybridVehicle.this) {ignition = valid(valid) && value != null ? Boolean.valueOf(value.clamp15) : null;}
        }
        public void asyncException(int code, String message, int request) {
            synchronized (HybridVehicle.this) {ignition = null;}
        }
    };
    private final DSIGeneralVehicleStatesListener generalListener = new DSIGeneralVehicleStatesListener() {
        public void updateVehicleStandstill(boolean value, int valid) {
            synchronized (HybridVehicle.this) {standstill = valid(valid) ? Boolean.valueOf(value) : null;}
        }
        public void asyncException(int code, String message, int request) {
            synchronized (HybridVehicle.this) {standstill = null;}
        }
    };

    private final Service drivingService = new Service(DSICarDrivingCharacteristics.class) {
        void subscribe() {
            driving.setNotification(new int[]{DSICarDrivingCharacteristics.ATTR_CHARISMAACTIVEOPERATIONMODE,
                    DSICarDrivingCharacteristics.ATTR_CHARISMAVIEWOPTIONS}, drivingListener);
        }
        void invalidate() {
            operationMode = null;
            options = null;
        }
    };
    private final Service hybridService = new Service(DSICarHybrid.class) {
        void subscribe() {
            hybrid.setNotification(new int[]{DSICarHybrid.ATTR_HYBRIDCHARGE, DSICarHybrid.ATTR_HYBRIDCHARGETREND}, hybridListener);
        }
        void invalidate() {
            charge = null;
            trend = null;
        }
    };
    private final Service powerService = new Service(DSIPowerManagement.class) {
        void subscribe() {power.setNotification(DSIPowerManagement.ATTR_CLAMPSIGNAL, powerListener);}
        void invalidate() {ignition = null;}
    };
    private final Service generalService = new Service(DSIGeneralVehicleStates.class) {
        void subscribe() {general.setNotification(DSIGeneralVehicleStates.ATTR_VEHICLESTANDSTILL, generalListener);}
        void invalidate() {standstill = null;}
    };

    HybridVehicle() {this(DSIProxyFactory.getDSIProxyAPI().getDSIProxy());}

    private HybridVehicle(DSIProxy proxy) {
        this.proxy = proxy;
        driving = (DSICarDrivingCharacteristics) proxy.getService(null, DSICarDrivingCharacteristics.class);
        hybrid = (DSICarHybrid) proxy.getService(null, DSICarHybrid.class);
        power = (DSIPowerManagement) proxy.getService(null, DSIPowerManagement.class);
        general = (DSIGeneralVehicleStates) proxy.getService(null, DSIGeneralVehicleStates.class);
        if (driving == null || hybrid == null || power == null || general == null)
            throw new IllegalStateException("Hybrid services are not available");
    }

    void connect() {
        powerService.connect();
        hybridService.connect();
        drivingService.connect();
        generalService.connect();
        if (charging == null && now() >= chargingRetryAt) {
            chargingRetryAt = now() + RETRY_MS;
            charging = chargingApi();
        }
    }

    public long now() {return System.nanoTime() / 1000000L;}

    public synchronized HybridState read() {
        HybridState.Builder state = new HybridState.Builder();
        state.ready = powerService.ready() && hybridService.ready() && drivingService.ready();
        state.ignition = Boolean.TRUE.equals(ignition);
        state.ignitionOff = Boolean.FALSE.equals(ignition);
        state.standstill = standstill;
        state.mode = mode(operationMode, trend);
        state.target = trend == null ? 0 : trend.chargeLevelRequest;
        state.charge = charge == null ? -1 : charge;
        state.modeSequence = modeSequence;
        state.modeAt = modeAt;
        state.trendSequence = trendSequence;
        state.trendAt = trendAt;
        if (options != null) {
            state.electric = option(options.evMode);
            state.hybrid = option(options.hybridMode);
            state.control = option(options.socControlMode);
        }
        return state.build();
    }

    public void send(HybridTap tap) {
        switch (tap) {
            case ELECTRIC:
                driving.setCharismaActiveOperationMode(DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_EVMODE);
                break;
            case HYBRID:
                driving.setCharismaActiveOperationMode(DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_HYBRIDMODE);
                break;
            case INDIVIDUAL:
                driving.setCharismaActiveOperationMode(DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_SOCCONTROLMODE);
                hybrid.setHybridChargeTrend(FACTORY_LEVEL, DSICarHybrid.HYBRIDTRENDSELECTION_HOLD);
                break;
            case HOLD:
                hybrid.setHybridChargeTrend(FACTORY_LEVEL, DSICarHybrid.HYBRIDTRENDSELECTION_HOLD);
                driving.setCharismaActiveOperationMode(DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_SOCCONTROLMODE);
                break;
            case RAISE:
                hybrid.setHybridChargeTrend(FACTORY_LEVEL, DSICarHybrid.HYBRIDTRENDSELECTION_INCREASE);
                driving.setCharismaActiveOperationMode(DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_CHARGINGMODE);
                break;
            case LOWER:
                hybrid.setHybridChargeTrend(FACTORY_LEVEL, DSICarHybrid.HYBRIDTRENDSELECTION_DECREASE);
                driving.setCharismaActiveOperationMode(DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_SUSTAININGMODE);
                break;
            default: throw new IllegalArgumentException(tap.toString());
        }
    }

    /** True for the reduced AC charging current, false for the maximum, null while the vehicle does not report it. */
    Boolean reducedCurrent() {
        if (charging == null || !charging.attributes().isMaxChargingCurrentValid()) return null;
        int current = charging.attributes().getMaxChargingCurrent();
        return current == 1 ? Boolean.TRUE : current == 0 ? Boolean.FALSE : null;
    }

    void reduceCurrent(boolean reduced) {
        if (charging == null) throw new IllegalStateException("Charging settings are not available");
        charging.requests().setMaxChargingCurrent(new EtrakChargingAPI.Response.Adapter(), reduced ? 1 : 0);
    }

    private static EtrakChargingAPI chargingApi() {
        if (ServiceManager.bundleContext == null) return null;
        ServiceReference reference = ServiceManager.bundleContext.getServiceReference(ASLClientAPIRegistry.class.getName());
        if (reference == null) return null;
        ASLClientAPIRegistry registry = (ASLClientAPIRegistry) ServiceManager.bundleContext.getService(reference);
        ServiceManager.bundleContext.ungetService(reference);
        return registry == null ? null : registry.getAPI(EtrakChargingAPI.class, 0);
    }

    /** With battery control the operation mode stays the same; only the trend tells held, raised and lowered apart. */
    private static HybridState.Mode mode(Integer operationMode, HybridChargeTrend trend) {
        if (operationMode == null) return HybridState.Mode.UNKNOWN;
        switch (operationMode) {
            case DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_EVMODE: return HybridState.Mode.ELECTRIC;
            case DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_HYBRIDMODE: return HybridState.Mode.HYBRID;
            case DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_SUSTAININGMODE:
            case DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_CHARGINGMODE:
            case DSICarDrivingCharacteristics.CHARISMAOPERATIONMODE_SOCCONTROLMODE: break;
            default: return HybridState.Mode.UNKNOWN;
        }
        switch (trend == null ? DSICarHybrid.HYBRIDTRENDSELECTION_NONE : trend.trendSelection) {
            case DSICarHybrid.HYBRIDTRENDSELECTION_HOLD: return HybridState.Mode.HELD;
            case DSICarHybrid.HYBRIDTRENDSELECTION_INCREASE: return HybridState.Mode.RAISED;
            case DSICarHybrid.HYBRIDTRENDSELECTION_DECREASE: return HybridState.Mode.LOWERED;
            default: return HybridState.Mode.UNKNOWN;
        }
    }

    private static HybridState.Option option(CarViewOption option) {
        if (option == null || option.state == 0) return HybridState.Option.ABSENT;
        return option.state == 2 && option.reason == 0 ? HybridState.Option.AVAILABLE : HybridState.Option.BLOCKED;
    }

    private static boolean valid(int flag) {return flag == DSIListener.ATTRVALIDFLAG_VALID;}
}
