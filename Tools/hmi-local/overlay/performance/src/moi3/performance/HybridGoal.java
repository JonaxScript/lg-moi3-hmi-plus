package moi3.performance;

/** What one tap on the hybrid tile asks for. The order is stored in the memory file. */
enum HybridGoal {
    ELECTRIC(0), HYBRID(0), HOLD(0), TARGET_15(15), TARGET_35(35), TARGET_55(55), TARGET_75(75), TARGET_100(100);

    /** The vehicle only knows these charge targets; the factory "+" and "-" move between them. */
    static final HybridGoal[] TARGETS = {TARGET_15, TARGET_35, TARGET_55, TARGET_75, TARGET_100};

    final int target;

    HybridGoal(int target) {this.target = target;}

    /** 1 to 8. 0 means that nothing was stored. */
    int id() {return ordinal() + 1;}

    static HybridGoal of(int id) {return id >= 1 && id <= values().length ? values()[id - 1] : null;}

    boolean reached(HybridState state) {
        switch (this) {
            case ELECTRIC: return state.mode == HybridState.Mode.ELECTRIC;
            case HYBRID: return state.mode == HybridState.Mode.HYBRID;
            case HOLD: return state.mode == HybridState.Mode.HELD;
            default: return state.target == target;
        }
    }

    /** The goal that describes the present state, or null. */
    static HybridGoal current(HybridState state) {
        switch (state.mode) {
            case ELECTRIC: return ELECTRIC;
            case HYBRID: return HYBRID;
            case HELD: return HOLD;
            default:
                for (HybridGoal goal : TARGETS) if (goal.reached(state)) return goal;
                return null;
        }
    }

    /** The next tap of the factory screen on the way from this state, or null if there is none or the state is unclear. */
    HybridTap next(HybridState state) {
        if (this == ELECTRIC) return HybridTap.ELECTRIC;
        if (this == HYBRID) return HybridTap.HYBRID;
        // Do not even change to hybrid mode when the vehicle has no battery control.
        if (state.control == HybridState.Option.ABSENT) return null;
        switch (state.mode) {
            case UNKNOWN: return null;
            // The factory screen offers battery control only in hybrid mode.
            case ELECTRIC: return HybridTap.HYBRID;
            case HYBRID: return HybridTap.INDIVIDUAL;
            default:
                if (this == HOLD) return HybridTap.HOLD;
                if (state.target == 0) return null;
                return state.target < target ? HybridTap.RAISE : HybridTap.LOWER;
        }
    }
}
