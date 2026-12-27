package moi3.performance;

/**
 * Remembers the last goal that was reached from the tile and requests it once per ignition cycle. The request waits
 * until the car starts to move: a charge target or hybrid mode can start the combustion engine, and that must not
 * happen in a parked car.
 */
final class HybridMemory {
    /** The vehicle reports several values while it wakes up. They are not a choice of the driver. */
    static final long WAKE_MS = 3000;
    /** How long the restore waits for a mode that the vehicle does not offer yet. */
    static final long OFFER_MS = 60000;

    private final DrivingProfileMemory.Preference preference;
    private final HybridControl control;
    private boolean cycle, done, observed;
    private HybridState.Mode mode = HybridState.Mode.UNKNOWN;
    private int target;
    private long awakeAt, movingAt = -1;
    private HybridGoal unsaved;

    HybridMemory(DrivingProfileMemory.Preference preference, HybridControl control) {
        this.preference = preference;
        this.control = control;
    }

    boolean enabled() {return preference.loaded() && preference.enabled();}
    HybridGoal goal() {return preference.loaded() ? HybridGoal.of(preference.profile()) : null;}

    boolean canToggle(HybridState state) {
        return preference.loaded() && !preference.saving() && (preference.enabled() || choice(state) != null);
    }

    /** Switching on stores the present choice, so the driver sees at once what will be restored. */
    void toggle(HybridState state) {
        if (!canToggle(state)) return;
        done = true;
        unsaved = null;
        if (preference.enabled()) preference.save(false, preference.profile());
        else preference.save(true, choice(state).id());
    }

    private HybridGoal choice(HybridState state) {
        if (control.goal() != null) return control.goal();
        return state.usable() ? HybridGoal.current(state) : null;
    }

    /** The driver chose something on the tile: nothing is restored in this cycle any more. */
    void chosen() {done = true;}

    /** A goal was reached from the tile. */
    void reached(HybridGoal goal) {unsaved = goal;}

    void tick(HybridState state, long now) {
        save();
        if (state.ignitionOff) cycle = false;
        if (!state.usable()) return;
        if (!cycle) {
            cycle = true;
            done = observed = false;
            mode = HybridState.Mode.UNKNOWN;
            movingAt = -1;
        }
        if (done || state.standstill == null || !preference.loaded()) return;
        if (!observed) {
            observed = true;
            // The HMI started during the trip. What the driver chose before is not known.
            if (!state.standstill) done = true;
        }
        if (!done) restore(state, now);
    }

    private void restore(HybridState state, long now) {
        if (state.mode == HybridState.Mode.UNKNOWN) return;
        if (mode == HybridState.Mode.UNKNOWN) awakeAt = now + WAKE_MS;
        if (now < awakeAt) {
            mode = state.mode;
            target = state.target;
            return;
        }
        boolean held = mode == HybridState.Mode.HELD;
        if (mode != state.mode || !held && target != state.target) {
            done = true;
            return;
        }
        if (state.standstill) return;
        if (movingAt < 0) movingAt = now;
        HybridGoal goal = goal();
        if (!preference.enabled() || goal == null || goal.reached(state)) {
            done = true;
            return;
        }
        HybridTap first = goal.next(state);
        if (first != null && first.available(state)) {
            done = true;
            System.err.println("[HYBRID] Restoring " + goal);
            control.request(goal);
        } else if (now - movingAt >= OFFER_MS) done = true;
    }

    private void save() {
        if (unsaved == null || !preference.loaded() || preference.saving()) return;
        if (preference.enabled() && preference.profile() != unsaved.id()) preference.save(true, unsaved.id());
        unsaved = null;
    }
}
