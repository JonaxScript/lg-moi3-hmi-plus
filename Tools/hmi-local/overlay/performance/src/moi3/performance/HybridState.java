package moi3.performance;

/** One snapshot of the hybrid drive as the vehicle reports it. Contains no supplier types. */
final class HybridState {
    enum Mode {
        UNKNOWN, ELECTRIC, HYBRID, HELD, RAISED, LOWERED;

        /** Battery control ("Individual" on the factory screen): the vehicle holds, raises or lowers the charge. */
        boolean controlled() {return this == HELD || this == RAISED || this == LOWERED;}
    }

    enum Option {UNKNOWN, ABSENT, BLOCKED, AVAILABLE}

    static final HybridState NONE = new Builder().build();

    /** All vehicle services are registered and subscribed. */
    final boolean ready;
    final boolean ignition;
    /** The vehicle reported a switched off ignition, as opposed to no report at all. */
    final boolean ignitionOff;
    /** Null while the vehicle does not report it. */
    final Boolean standstill;
    final Mode mode;
    /** Charge target in percent while the battery is controlled, otherwise 0. */
    final int target;
    /** Battery charge in percent, or -1. */
    final int charge;
    /** Count and arrival time of the readbacks, to tell the answer to a request from an older value. */
    final long modeSequence, modeAt, trendSequence, trendAt;
    final Option electric, hybrid, control;

    private HybridState(Builder from) {
        ready = from.ready;
        ignition = from.ignition;
        ignitionOff = from.ignitionOff;
        standstill = from.standstill;
        mode = from.mode;
        target = from.mode.controlled() && from.target >= 1 && from.target <= 100 ? from.target : 0;
        charge = from.charge >= 0 && from.charge <= 100 ? from.charge : -1;
        modeSequence = from.modeSequence;
        modeAt = from.modeAt;
        trendSequence = from.trendSequence;
        trendAt = from.trendAt;
        electric = from.electric;
        hybrid = from.hybrid;
        control = from.control;
    }

    /** The vehicle can be operated: connected and ignition on. */
    boolean usable() {return ready && ignition;}

    static final class Builder {
        boolean ready, ignition, ignitionOff;
        Boolean standstill;
        Mode mode = Mode.UNKNOWN;
        int target, charge = -1;
        long modeSequence, modeAt, trendSequence, trendAt;
        Option electric = Option.UNKNOWN, hybrid = Option.UNKNOWN, control = Option.UNKNOWN;

        HybridState build() {return new HybridState(this);}
    }
}
