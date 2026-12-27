package moi3.performance;

import java.nio.file.Path;
import java.nio.file.Paths;

/** Owns the vehicle connection, the sequence and the memory behind the hybrid tile. Runs on the HMI thread. */
final class HybridTile {
    private static final long CONNECT_MS = 1000;

    private static boolean supported;
    private static HybridVehicle vehicle;
    private static HybridControl control;
    private static HybridMemory memory;
    private static HybridState state = HybridState.NONE;
    private static long connectAt = Long.MIN_VALUE;
    private static Boolean wantedCurrent;
    private static long currentDeadline, currentResultUntil;
    private static HybridControl.Outcome currentResult = HybridControl.Outcome.NONE;

    private HybridTile() {}

    /** Other cars neither get the tile nor a subscription to the hybrid services. */
    static boolean supported() {
        if (supported) return true;
        try {
            supported = NativePerformance.plugInHybrid();
        } catch (RuntimeException | LinkageError unavailable) {
            // The HMI is still starting. Ask again with the next tick.
        }
        return supported;
    }

    /** Once per second, also while the tile is not on screen: the memory works without it. */
    static void tick() {
        if (!supported() || !PerformanceExtension.enabled("Hybrid")) return;
        try {
            if (vehicle == null) {
                vehicle = new HybridVehicle();
                control = new HybridControl(vehicle);
                memory = new HybridMemory(new DrivingProfilePreference(file()), control);
            }
            long now = vehicle.now();
            if (now >= connectAt) {
                connectAt = now + CONNECT_MS;
                vehicle.connect();
            }
            advance();
            memory.tick(state, now);
        } catch (RuntimeException | LinkageError unavailable) {
            // Not registered yet, or a different HMI version. The other tiles must keep running.
            state = HybridState.NONE;
        }
    }

    private static Path file() {
        return Boolean.getBoolean("moi3.oncar") ? Paths.get("/vw/moi3-hmi-trial/hybrid.properties")
                : Paths.get(System.getProperty("moi3.local.root", "") + "/tmp/hybrid.properties");
    }

    /** Also called several times per second while a page is visible, so that a sequence does not wait for the tick. */
    static void advance() {
        if (vehicle == null) return;
        control.tick();
        state = vehicle.read();
        HybridGoal reached = control.takeConfirmed();
        if (reached != null) memory.reached(reached);
        if (wantedCurrent == null) return;
        if (wantedCurrent.equals(vehicle.reducedCurrent())) finishCurrent(HybridControl.Outcome.NONE);
        else if (vehicle.now() >= currentDeadline) finishCurrent(HybridControl.Outcome.UNCONFIRMED);
    }

    static HybridState state() {return state;}

    static boolean available(HybridGoal goal) {
        HybridTap first = goal.next(state);
        return state.usable() && (goal.reached(state) || first != null && first.available(state));
    }

    /** The goal that is on its way, otherwise the one the vehicle has reached. */
    static boolean selected(HybridGoal goal) {
        HybridGoal pending = control == null ? null : control.goal();
        return pending != null ? pending == goal : state.usable() && goal.reached(state);
    }

    static void select(HybridGoal goal) {
        if (vehicle == null || !available(goal)) return;
        memory.chosen();
        control.request(goal);
        advance();
    }

    static HybridControl.Outcome outcome() {return control == null ? HybridControl.Outcome.NONE : control.outcome();}

    static boolean remembers() {return memory != null && memory.enabled();}
    static HybridGoal remembered() {return remembers() ? memory.goal() : null;}
    static boolean canRemember() {return memory != null && memory.canToggle(state);}
    static void toggleMemory() {if (memory != null) memory.toggle(state);}

    /** True for reduced, false for maximum, null while unknown. A request shows at once. */
    static Boolean reducedCurrent() {
        return wantedCurrent != null ? wantedCurrent : vehicle == null ? null : vehicle.reducedCurrent();
    }

    static void selectCurrent(boolean reduced) {
        if (vehicle == null || vehicle.reducedCurrent() == null || vehicle.reducedCurrent() == reduced) return;
        try {
            vehicle.reduceCurrent(reduced);
            wantedCurrent = reduced;
            currentDeadline = vehicle.now() + HybridControl.CONFIRM_MS;
        } catch (RuntimeException failure) {
            System.err.println("[HYBRID] " + failure);
            finishCurrent(HybridControl.Outcome.REJECTED);
        }
    }

    static HybridControl.Outcome currentOutcome() {
        if (wantedCurrent != null) return HybridControl.Outcome.CHANGING;
        return vehicle != null && vehicle.now() < currentResultUntil ? currentResult : HybridControl.Outcome.NONE;
    }

    private static void finishCurrent(HybridControl.Outcome outcome) {
        wantedCurrent = null;
        currentResult = outcome;
        currentResultUntil = vehicle.now() + HybridControl.RESULT_MS;
    }
}
