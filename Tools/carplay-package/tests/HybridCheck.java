package moi3.performance;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.PriorityQueue;

/** Drives the packaged hybrid sequence and memory against a simulated car. Every tap is counted. */
public final class HybridCheck {
    private static final int[] FACTORY = {15, 35, 55, 75, 100};
    private static int cases;

    /** Answers like the car: mode and trend are separate readbacks that arrive some time after a request. */
    private static final class Car implements HybridControl.Vehicle {
        final HybridState.Builder state = new HybridState.Builder();
        final List<HybridTap> taps = new ArrayList<HybridTap>();
        final PriorityQueue<Object[]> events = new PriorityQueue<Object[]>(11, (a, b) -> Long.compare((Long) a[0], (Long) b[0]));
        int[] steps = FACTORY;
        int soc;
        long now = 1000, modeDelay = 300, trendDelay = 400;
        boolean silent, broken;
        HybridState.Mode trend = HybridState.Mode.UNKNOWN;
        int target;
        /** Mode as the operation mode alone tells it: HELD stands for battery control. */
        HybridState.Mode operation;

        Car(HybridState.Mode mode, int target, int soc) {
            this.soc = soc;
            this.target = target;
            state.ready = state.ignition = true;
            state.standstill = true;
            state.electric = state.hybrid = state.control = HybridState.Option.AVAILABLE;
            operation = mode.controlled() ? HybridState.Mode.HELD : mode;
            if (mode.controlled()) trend = mode;
        }

        public long now() {return now;}

        public HybridState read() {
            state.charge = soc;
            state.mode = operation == HybridState.Mode.HELD ? trend : operation;
            state.target = target;
            return state.build();
        }

        void at(long delay, Runnable change) {events.add(new Object[]{now + delay, change});}

        void mode(long delay, final HybridState.Mode next) {
            at(delay, () -> {operation = next; state.modeSequence++; state.modeAt = now;});
        }

        void trend(long delay, final HybridState.Mode next, final int level) {
            at(delay, () -> {trend = next; target = level; state.trendSequence++; state.trendAt = now;});
        }

        public void send(HybridTap tap) {
            if (broken) throw new IllegalStateException("simulated");
            check(events.isEmpty() || silent, "tap while an answer is on its way: " + taps + " " + tap);
            taps.add(tap);
            if (silent) return;
            switch (tap) {
                case ELECTRIC: mode(modeDelay, HybridState.Mode.ELECTRIC); break;
                case HYBRID: mode(modeDelay, HybridState.Mode.HYBRID); break;
                case INDIVIDUAL:
                    check(operation == HybridState.Mode.HYBRID, "Individual outside hybrid mode");
                    mode(modeDelay, HybridState.Mode.HELD);
                    trend(trendDelay, HybridState.Mode.HELD, soc);
                    break;
                case HOLD: trend(trendDelay, HybridState.Mode.HELD, soc); break;
                default:
                    int from = trend == HybridState.Mode.HELD ? soc : target, next = from;
                    if (tap == HybridTap.RAISE) {
                        for (int i = steps.length - 1; i >= 0; i--) if (steps[i] > from) next = steps[i];
                    } else for (int step : steps) if (step < from) next = step;
                    trend(trendDelay, next >= soc ? HybridState.Mode.RAISED : HybridState.Mode.LOWERED, next);
            }
        }

        void advance(long milliseconds) {
            long end = now + milliseconds;
            while (!events.isEmpty() && (Long) events.peek()[0] <= end) {
                Object[] event = events.poll();
                now = Math.max(now, (Long) event[0]);
                ((Runnable) event[1]).run();
            }
            now = end;
        }
    }

    private static final class Store implements DrivingProfileMemory.Preference {
        boolean enabled, saving, loaded = true;
        int goal, writes;
        public boolean loaded() {return loaded;}
        public boolean enabled() {return enabled;}
        public int profile() {return goal;}
        public boolean saving() {return saving;}
        public String failure() {return null;}
        public void save(boolean on, int value) {
            check(value >= 0 && value <= 8 && !(on && value == 0), "stored " + value);
            enabled = on;
            goal = value;
            writes++;
        }
    }

    private static void check(boolean condition, String message) {if (!condition) throw new AssertionError(message);}

    private static void run(HybridControl control, Car car, long milliseconds) {
        for (long end = car.now + milliseconds; car.now < end; ) {
            car.advance(100);
            control.tick();
        }
    }

    private static HybridControl request(Car car, HybridGoal goal) {
        HybridControl control = new HybridControl(car);
        control.request(goal);
        return control;
    }

    private static void ends(String name, Car car, HybridGoal goal, HybridControl.Outcome outcome, HybridTap... taps) {
        HybridControl control = request(car, goal);
        HybridControl.Outcome seen = control.outcome();
        for (int i = 0; i < 200 && control.goal() != null; i++) {
            car.advance(100);
            control.tick();
            seen = control.outcome();
        }
        check(control.goal() == null, name + ": never ended");
        check(seen == outcome, name + ": " + seen + ", expected " + outcome);
        check(car.taps.equals(Arrays.asList(taps)), name + ": " + car.taps);
        check((control.takeConfirmed() == goal) == (outcome == HybridControl.Outcome.NONE), name + ": confirmation");
        run(control, car, 10000);
        check(car.taps.size() == taps.length, name + ": tap after the end " + car.taps);
        check(control.outcome() == HybridControl.Outcome.NONE, name + ": result stays");
        cases++;
    }

    /** Every goal from every state and battery charge, with quick and slow answers in both orders. */
    private static void sweep() {
        HybridState.Mode[] modes = {HybridState.Mode.ELECTRIC, HybridState.Mode.HYBRID, HybridState.Mode.HELD, HybridState.Mode.RAISED, HybridState.Mode.LOWERED};
        for (HybridState.Mode mode : modes) for (int soc = 1; soc <= 100; soc++) for (int level : FACTORY) for (HybridGoal goal : HybridGoal.values()) {
            if (mode == HybridState.Mode.RAISED && level < soc || mode == HybridState.Mode.LOWERED && level >= soc) continue;
            if ((mode == HybridState.Mode.HYBRID || mode == HybridState.Mode.ELECTRIC || mode == HybridState.Mode.HELD) && level != 15) continue;
            Car car = new Car(mode, mode == HybridState.Mode.HELD ? soc : level, soc);
            boolean trendFirst = (soc & 1) == 0;
            car.modeDelay = trendFirst ? 900 : 200;
            car.trendDelay = trendFirst ? 200 : 900;
            HybridControl control = request(car, goal);
            run(control, car, 20000);
            HybridState end = car.read();
            String name = mode + " " + level + " charge " + soc + " to " + goal + ": " + car.taps;
            check(goal.reached(end) && control.takeConfirmed() == goal, name);
            int extra = goal.target == 0 && goal != HybridGoal.HOLD ? 0 : mode == HybridState.Mode.ELECTRIC ? 2 : mode == HybridState.Mode.HYBRID ? 1 : 0;
            check(car.taps.size() <= extra + 5, name + " takes too many taps");
            if (goal == HybridGoal.ELECTRIC || goal == HybridGoal.HYBRID) check(car.taps.size() <= 1, name);
            cases++;
        }
    }

    private static void sequences() {
        HybridTap electric = HybridTap.ELECTRIC, hybrid = HybridTap.HYBRID, individual = HybridTap.INDIVIDUAL, hold = HybridTap.HOLD,
                raise = HybridTap.RAISE, lower = HybridTap.LOWER;
        HybridControl.Outcome done = HybridControl.Outcome.NONE, unconfirmed = HybridControl.Outcome.UNCONFIRMED,
                unavailable = HybridControl.Outcome.UNAVAILABLE;
        ends("E-Mode to 75", new Car(HybridState.Mode.ELECTRIC, 0, 42), HybridGoal.TARGET_75, done, hybrid, individual, raise, raise);
        ends("E-Mode to 15", new Car(HybridState.Mode.ELECTRIC, 0, 42), HybridGoal.TARGET_15, done, hybrid, individual, lower, lower);
        ends("E-Mode to hold", new Car(HybridState.Mode.ELECTRIC, 0, 42), HybridGoal.HOLD, done, hybrid, individual);
        ends("100 to 55", new Car(HybridState.Mode.RAISED, 100, 42), HybridGoal.TARGET_55, done, lower, lower);
        ends("75 to hold", new Car(HybridState.Mode.RAISED, 75, 42), HybridGoal.HOLD, done, hold);
        ends("75 to E-Mode", new Car(HybridState.Mode.RAISED, 75, 42), HybridGoal.ELECTRIC, done, electric);
        ends("already there", new Car(HybridState.Mode.RAISED, 75, 42), HybridGoal.TARGET_75, done);
        ends("empty target", new Car(HybridState.Mode.RAISED, 0, 42), HybridGoal.TARGET_75, unavailable);
        ends("unknown mode", new Car(HybridState.Mode.UNKNOWN, 0, 42), HybridGoal.TARGET_75, unavailable);

        Car car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
        car.silent = true;
        ends("no answer", car, HybridGoal.TARGET_75, unconfirmed, hybrid);
        car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
        car.modeDelay = 5300;
        ends("answer after the deadline", car, HybridGoal.TARGET_75, unconfirmed, hybrid);
        // The same with a slow HMI: only the arrival time counts, not the time of the next look.
        for (int delay : new int[]{4900, 5300}) {
            car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
            car.modeDelay = delay;
            HybridControl slow = request(car, HybridGoal.HYBRID);
            car.advance(6000);
            slow.tick();
            check((slow.takeConfirmed() != null) == (delay < 5000), "slow look at an answer after " + delay + " ms");
            check(slow.outcome() == (delay < 5000 ? done : unconfirmed) && car.taps.size() == 1, "slow look, outcome");
            cases++;
        }
        car = new Car(HybridState.Mode.RAISED, 55, 42);
        car.steps = new int[]{55};
        ends("target does not move", car, HybridGoal.TARGET_100, unconfirmed, raise);
        car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
        car.broken = true;
        ends("request fails", car, HybridGoal.TARGET_75, HybridControl.Outcome.REJECTED);
        car = new Car(HybridState.Mode.HELD, 42, 42);
        car.steps = new int[]{20, 40, 60, 80, 100};
        ends("other steps than expected", car, HybridGoal.TARGET_75, unconfirmed, raise, raise);

        car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
        car.state.hybrid = HybridState.Option.BLOCKED;
        ends("hybrid mode blocked", car, HybridGoal.TARGET_75, unavailable);
        car = new Car(HybridState.Mode.HYBRID, 0, 42);
        car.state.control = HybridState.Option.BLOCKED;
        ends("battery control blocked", car, HybridGoal.HOLD, unavailable);
        car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
        car.state.control = HybridState.Option.BLOCKED;
        ends("blocked half way", car, HybridGoal.TARGET_75, unavailable, hybrid);
        for (HybridGoal goal : new HybridGoal[]{HybridGoal.HOLD, HybridGoal.TARGET_75}) {
            car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
            car.state.control = HybridState.Option.ABSENT;
            ends("no battery control", car, goal, unavailable);
        }
        car = new Car(HybridState.Mode.HYBRID, 0, 42);
        car.state.ignition = false;
        ends("ignition off", car, HybridGoal.ELECTRIC, unavailable);

        // The mode answers first and an old target is still there: neither its direction nor its level may count.
        for (HybridState.Mode old : new HybridState.Mode[]{HybridState.Mode.RAISED, HybridState.Mode.HELD}) {
            car = new Car(HybridState.Mode.HYBRID, 100, 42);
            car.trend = old;
            car.modeDelay = 100;
            car.trendDelay = 900;
            ends("old target " + old, car, HybridGoal.TARGET_55, done, individual, raise);
        }

        // The battery charge moves while "+" is on its way. That is no answer.
        final Car drift = new Car(HybridState.Mode.HELD, 42, 42);
        drift.trendDelay = 3000;
        HybridControl control = request(drift, HybridGoal.TARGET_75);
        drift.events.add(new Object[]{drift.now + 500, (Runnable) () -> {
            drift.soc = drift.target = 43;
            drift.state.trendSequence++;
            drift.state.trendAt = drift.now;
        }});
        run(control, drift, 2000);
        check(drift.taps.size() == 1, "charge drift counted as an answer: " + drift.taps);
        run(control, drift, 8000);
        check(drift.taps.equals(Arrays.asList(raise, raise)) && control.takeConfirmed() == HybridGoal.TARGET_75, "after drift: " + drift.taps);

        // The driver takes over on the factory screen between two taps.
        final Car driver = new Car(HybridState.Mode.HELD, 42, 42);
        control = request(driver, HybridGoal.TARGET_100);
        driver.events.clear();
        driver.mode(500, HybridState.Mode.ELECTRIC);
        run(control, driver, 15000);
        check(driver.taps.size() == 1 && driver.operation == HybridState.Mode.ELECTRIC, "worked against the driver: " + driver.taps);
        final Car back = new Car(HybridState.Mode.ELECTRIC, 0, 42);
        control = request(back, HybridGoal.TARGET_100);
        run(control, back, 400);
        back.events.clear();
        back.mode(100, HybridState.Mode.HELD);
        back.trend(100, HybridState.Mode.HELD, 42);
        run(control, back, 300);
        back.events.clear();
        back.mode(100, HybridState.Mode.ELECTRIC);
        back.trend(150, HybridState.Mode.RAISED, 55);
        run(control, back, 15000);
        check(back.taps.equals(Arrays.asList(hybrid, individual, raise)), "worked against the driver: " + back.taps);

        // A second tap replaces the goal without a second request at the same time.
        car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
        control = request(car, HybridGoal.TARGET_100);
        car.advance(100);
        control.request(HybridGoal.TARGET_35);
        check(car.taps.equals(Arrays.asList(hybrid)) && control.outcome() == HybridControl.Outcome.CHANGING, "replaced goal: " + car.taps);
        run(control, car, 9000);
        check(car.taps.equals(Arrays.asList(hybrid, individual, lower)) && control.takeConfirmed() == HybridGoal.TARGET_35, "replaced goal: " + car.taps);

        // Ignition off ends the sequence at once and shows no error.
        car = new Car(HybridState.Mode.ELECTRIC, 0, 42);
        control = request(car, HybridGoal.TARGET_100);
        car.state.ignition = false;
        run(control, car, 1000);
        check(control.goal() == null && control.outcome() == HybridControl.Outcome.NONE && car.taps.size() == 1, "ignition off");
        cases += 6;
    }

    /** One trip: the vehicle wakes up, stands for a while and drives off. */
    private static final class Trip {
        final Car car;
        final Store store;
        final HybridControl control;
        final HybridMemory memory;
        Trip(Car car, Store store) {
            this.car = car;
            this.store = store;
            control = new HybridControl(car);
            memory = new HybridMemory(store, control);
        }
        Trip run(long milliseconds) {
            for (long end = car.now + milliseconds; car.now < end; ) {
                car.advance(500);
                control.tick();
                HybridGoal reached = control.takeConfirmed();
                if (reached != null) memory.reached(reached);
                memory.tick(car.read(), car.now);
            }
            return this;
        }
        Trip ignition(boolean on) {
            car.state.ignition = on;
            car.state.ignitionOff = !on;
            return this;
        }
        Trip drive(boolean moving) {car.state.standstill = !moving; return this;}
        void tap(HybridGoal goal) {memory.chosen(); control.request(goal);}
        void expect(String name, HybridTap... taps) {
            check(car.taps.equals(Arrays.asList(taps)), name + ": " + car.taps);
            car.taps.clear();
            cases++;
        }
    }

    private static Trip trip(HybridState.Mode mode, HybridGoal stored) {
        Store store = new Store();
        store.enabled = stored != null;
        store.goal = stored == null ? 0 : stored.id();
        return new Trip(new Car(mode, 0, 42), store).ignition(false).run(1000).ignition(true);
    }

    private static void memory() {
        HybridTap[] to55 = {HybridTap.HYBRID, HybridTap.INDIVIDUAL, HybridTap.RAISE}, none = {};
        Trip trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55).run(60000);
        trip.expect("parked car", none);
        trip.drive(true).run(20000).expect("driving off", to55);
        trip.drive(false).run(5000).tap(HybridGoal.ELECTRIC);
        trip.run(5000).expect("choice on the tile", HybridTap.ELECTRIC);
        check(trip.store.goal == HybridGoal.ELECTRIC.id(), "tile choice not stored");
        trip.drive(true).run(60000).expect("only once per trip", none);
        trip.tap(HybridGoal.TARGET_55);
        trip.run(20000).drive(false).ignition(false).run(5000);
        trip.car.taps.clear();
        trip.car.operation = HybridState.Mode.ELECTRIC;
        trip.ignition(true).run(8000).drive(true).run(20000).expect("next trip", to55);
        check(trip.store.writes == 2, "unnecessary writes: " + trip.store.writes);

        trip(HybridState.Mode.ELECTRIC, null).run(8000).drive(true).run(20000).expect("switched off", none);
        trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55);
        trip.store.enabled = false;
        trip.run(8000).drive(true).run(20000).expect("switched off, choice kept", none);
        trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55).run(8000);
        trip.car.silent = true;
        trip.tap(HybridGoal.HYBRID);
        trip.run(9000);
        trip.car.silent = false;
        trip.drive(true).run(20000).expect("unanswered choice of the driver still counts", HybridTap.HYBRID);
        trip(HybridState.Mode.ELECTRIC, HybridGoal.ELECTRIC).run(8000).drive(true).run(20000).expect("already there", none);
        trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55).run(8000);
        trip.car.mode(0, HybridState.Mode.HYBRID);
        trip.run(1000).drive(true).run(20000).expect("chosen on the factory screen before driving off", none);
        check(trip.store.goal == HybridGoal.TARGET_55.id(), "factory choice stored");
        trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55).run(8000);
        trip.tap(HybridGoal.HYBRID);
        trip.run(3000).drive(true).run(20000).expect("chosen on the tile before driving off", HybridTap.HYBRID);
        trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55).drive(true).run(20000).expect("HMI started during the trip", none);

        // Values that change while the car wakes up are not a choice of the driver.
        trip = trip(HybridState.Mode.UNKNOWN, HybridGoal.TARGET_55).run(2000);
        trip.car.mode(0, HybridState.Mode.HYBRID);
        trip.car.mode(1500, HybridState.Mode.ELECTRIC);
        trip.run(8000).drive(true).run(20000).expect("waking up", to55);
        // While holding, the target follows the charge.
        trip = trip(HybridState.Mode.HELD, HybridGoal.TARGET_55).run(8000);
        trip.car.trend(0, HybridState.Mode.HELD, 41);
        trip.run(1000).drive(true).run(20000).expect("charge moved while holding", HybridTap.RAISE);

        trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55).run(8000).drive(true);
        trip.car.state.hybrid = HybridState.Option.BLOCKED;
        trip.run(30000).expect("not offered yet", none);
        trip.car.state.hybrid = HybridState.Option.AVAILABLE;
        trip.run(20000).expect("offered later", to55);
        trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55).run(8000).drive(true);
        trip.car.state.hybrid = HybridState.Option.BLOCKED;
        trip.run(70000);
        trip.car.state.hybrid = HybridState.Option.AVAILABLE;
        trip.run(20000).expect("offered too late", none);
        trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55).run(8000);
        trip.car.silent = true;
        trip.drive(true).run(60000).expect("no answer, no retry", HybridTap.HYBRID);

        trip = trip(HybridState.Mode.ELECTRIC, HybridGoal.TARGET_55);
        trip.car.state.control = HybridState.Option.ABSENT;
        trip.run(8000).drive(true).run(20000).expect("no battery control", none);

        // Switching on stores what is active now. Switching off keeps it and sends nothing.
        trip = trip(HybridState.Mode.HYBRID, null).run(8000);
        check(trip.memory.canToggle(trip.car.read()), "cannot switch on");
        trip.memory.toggle(trip.car.read());
        check(trip.store.enabled && trip.store.goal == HybridGoal.HYBRID.id() && trip.memory.enabled(), "switched on");
        trip.memory.toggle(trip.car.read());
        check(!trip.store.enabled && trip.store.goal == HybridGoal.HYBRID.id() && !trip.memory.enabled(), "switched off");
        trip.tap(HybridGoal.ELECTRIC);
        trip.run(5000).expect("not remembered while switched off", HybridTap.ELECTRIC);
        check(trip.store.goal == HybridGoal.HYBRID.id(), "stored while switched off");
        trip = trip(HybridState.Mode.UNKNOWN, null).run(8000);
        check(!trip.memory.canToggle(trip.car.read()), "stored an unknown state");
        cases += 3;
    }

    /** The real file, read again like after a restart of the HMI. */
    private static void file(Path file) throws Exception {
        DrivingProfilePreference store = open(file);
        check(!store.enabled() && store.profile() == 0, "empty memory");
        for (HybridGoal goal : HybridGoal.values()) {
            store.save(true, goal.id());
            for (int i = 0; i < 200 && store.saving(); i++) Thread.sleep(10);
            DrivingProfilePreference again = open(file);
            check(again.enabled() && HybridGoal.of(again.profile()) == goal && again.failure() == null, "file " + goal);
            cases++;
        }
        Files.write(file, "enabled=true\nprofile=77\n".getBytes("US-ASCII"));
        store = open(file);
        check(!store.enabled() && store.failure() != null, "damaged file");
        cases++;
    }

    private static DrivingProfilePreference open(Path file) throws InterruptedException {
        DrivingProfilePreference store = new DrivingProfilePreference(file);
        for (int i = 0; i < 200 && !store.loaded(); i++) Thread.sleep(10);
        check(store.loaded(), "file not read");
        return store;
    }

    public static void main(String[] args) throws Exception {
        java.io.PrintStream errors = System.err;
        System.setErr(new java.io.PrintStream(new java.io.ByteArrayOutputStream()));
        try {
            check(args);
        } catch (Exception | Error failure) {
            failure.printStackTrace(errors);
            System.exit(1);
        }
        System.out.println("HYBRID_OK " + cases + " cases");
    }

    private static void check(String[] args) throws Exception {
        check(HybridGoal.of(0) == null && HybridGoal.of(9) == null, "goal ids");
        sweep();
        sequences();
        memory();
        file(Paths.get(args[0], "hybrid.properties"));
    }
}
