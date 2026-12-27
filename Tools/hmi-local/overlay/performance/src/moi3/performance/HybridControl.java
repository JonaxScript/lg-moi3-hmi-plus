package moi3.performance;

/**
 * Reaches a goal with the taps of the factory hybrid screen. The next tap follows only after the vehicle confirmed
 * the previous one. A missing confirmation ends the sequence; no tap is repeated because it went unanswered.
 *
 * The approach (confirm every tap by a newer readback, never retry) follows the steering-wheel function that
 * windowslucker1121 tested in a Cupra Leon plug-in hybrid with software 1989, see upstream issue #62.
 */
final class HybridControl {
    interface Vehicle {
        /** Milliseconds on the clock that also stamps the readbacks. */
        long now();
        HybridState read();
        void send(HybridTap tap);
    }

    enum Outcome {NONE, CHANGING, UNAVAILABLE, UNCONFIRMED, REJECTED}

    static final long CONFIRM_MS = 5000;
    /** After battery control starts, an old target can precede the new one for a moment. */
    static final long SETTLE_MS = 1000;
    static final long RESULT_MS = 4000;
    static final int MAX_TAPS = 8;

    private final Vehicle vehicle;
    private HybridGoal goal, confirmed;
    private HybridTap pending;
    private HybridState before = HybridState.NONE;
    private long deadline, resultUntil;
    private int taps, direction;
    private Outcome result = Outcome.NONE;

    HybridControl(Vehicle vehicle) {this.vehicle = vehicle;}

    /** Starts a goal, or replaces the present one. A tap that is already on its way is still awaited. */
    void request(HybridGoal next) {
        goal = next;
        confirmed = null;
        taps = 0;
        direction = 0;
        result = Outcome.NONE;
        if (pending == null) advance(vehicle.read());
    }

    void tick() {
        if (pending == null) return;
        // Read the clock first: every readback that arrived before it is part of the snapshot.
        long now = vehicle.now();
        HybridState state = vehicle.read();
        if (!state.usable()) cancel();
        else if (answered(state, now)) {
            pending = null;
            advance(state);
        } else if (now >= deadline) finish(Outcome.UNCONFIRMED);
    }

    /** Forgets the sequence; nothing is sent or undone. */
    void cancel() {
        goal = null;
        pending = null;
        result = Outcome.NONE;
    }

    /** The goal on its way, or null. */
    HybridGoal goal() {return goal;}

    /** Returns the last reached goal once. */
    HybridGoal takeConfirmed() {
        HybridGoal reached = confirmed;
        confirmed = null;
        return reached;
    }

    Outcome outcome() {
        if (goal != null) return Outcome.CHANGING;
        return vehicle.now() < resultUntil ? result : Outcome.NONE;
    }

    private void advance(HybridState state) {
        if (!state.usable()) {
            finish(Outcome.UNAVAILABLE);
            return;
        }
        if (goal.reached(state)) {
            confirmed = goal;
            finish(Outcome.NONE);
            return;
        }
        HybridTap next = goal.next(state);
        if (next == null || !next.available(state)) {
            finish(Outcome.UNAVAILABLE);
            return;
        }
        // The vehicle passed the target: stop instead of tapping back and forth.
        boolean passed = direction != 0 && direction != next.direction();
        if (passed || ++taps > MAX_TAPS) {
            finish(Outcome.UNCONFIRMED);
            return;
        }
        direction = next.direction();
        System.err.println("[HYBRID] " + goal + ": " + next + " requested; mode " + state.mode + ", target " + state.target + " %");
        before = state;
        try {
            vehicle.send(next);
        } catch (RuntimeException failure) {
            System.err.println("[HYBRID] " + failure);
            finish(Outcome.REJECTED);
            return;
        }
        pending = next;
        deadline = vehicle.now() + CONFIRM_MS;
    }

    private boolean answered(HybridState state, long now) {
        boolean mode = state.modeSequence > before.modeSequence && state.modeAt <= deadline;
        boolean trend = state.trendSequence > before.trendSequence && state.trendAt <= deadline;
        switch (pending) {
            case ELECTRIC: return mode && state.mode == HybridState.Mode.ELECTRIC;
            case HYBRID: return mode && state.mode == HybridState.Mode.HYBRID;
            case INDIVIDUAL:
                return state.mode.controlled() && (trend && state.mode == HybridState.Mode.HELD
                        || mode && now - state.modeAt >= SETTLE_MS);
            case HOLD: return trend && state.mode == HybridState.Mode.HELD;
            default:
                // While holding, the target follows the battery charge. That alone does not answer "+" or "-".
                boolean moved = state.mode.controlled()
                        && !(state.mode == HybridState.Mode.HELD && before.mode == HybridState.Mode.HELD);
                return trend && moved && Integer.signum(state.target - before.target) == pending.direction();
        }
    }

    private void finish(Outcome outcome) {
        System.err.println("[HYBRID] " + goal + (outcome == Outcome.NONE ? " reached" : " ended: " + outcome));
        goal = null;
        pending = null;
        result = outcome;
        resultUntil = vehicle.now() + RESULT_MS;
    }
}
