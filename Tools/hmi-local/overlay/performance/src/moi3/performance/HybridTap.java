package moi3.performance;

/** The taps of the factory hybrid screen that the tile may repeat. HybridVehicle sends the factory's own requests. */
enum HybridTap {
    ELECTRIC, HYBRID, INDIVIDUAL, HOLD, RAISE, LOWER;

    int direction() {return this == RAISE ? 1 : this == LOWER ? -1 : 0;}

    boolean available(HybridState state) {
        HybridState.Option option = this == ELECTRIC ? state.electric : this == HYBRID ? state.hybrid : state.control;
        return state.usable() && option == HybridState.Option.AVAILABLE;
    }
}
