package moi3.performance;

import de.vw.mib.graphics.Color;
import de.vw.mib.graphics.Color4f;
import de.vw.mib.graphics.Graphics3D;
import de.vw.mib.graphics.GraphicsException;
import de.vw.mib.graphics.Rectangle;
import de.vw.mib.graphics.drawable.DrawableException;
import de.vw.mib.graphics.drawable.shape.PolyLineDrawable;
import de.vw.mib.graphics.font.FontAttribs;
import de.vw.mib.graphics.image.Image;
import de.vw.mib.graphics.math.geometry.Point2f;
import de.vw.mib.widgets.AbstractWidget;
import de.vw.mib.widgets.Button;
import de.vw.mib.widgets.StaticImage;
import de.vw.mib.widgets.TextArea;
import de.vw.mib.widgets.controller.DefaultPushButtonController;
import de.vw.mib.widgets.event.OutEventAdapter;
import de.vw.mib.widgets.models.ButtonModel;
import de.vw.mib.widgets.models.TextAreaModel;
import de.vw.mib.widgets.models.ViewModel;
import de.vw.mib.widgets.models.WidgetModel;
import de.vw.mib.widgets.params.ButtonParams;
import de.vw.mib.widgets.ui.ButtonUI;
import java.util.ArrayList;
import java.util.List;
import java.util.Properties;
import moi3.i18n.HmiLanguage;

/** The two pages of the hybrid tile: drive mode with charge target, and AC charging. Only a tap sends anything. */
final class HybridPage {
    private static final String NO_VALUE = "\u2013";
    private static final int GAP = 10, STATUS_SIZE = 25;
    /** The side borders of a factory tile move this far to the left per pixel, down to SKEW_END. */
    private static final float SLOPE = 104f / 478f;
    private static final int SKEW_END = 492;

    private final boolean charging;
    private final TextArea chargeLabel, chargeValue, targetLabel, targetValue, status;
    private final StaticImage chargeBar;
    private final List<Chip> chips = new ArrayList<Chip>();
    private final int canvas, displayPosition;
    private long languageRevision = -1;

    private HybridPage(List<AbstractWidget> widgets, boolean charging, int width, int height, int displayPosition,
            TextAreaModel title, TextAreaModel unit, TextAreaModel value) {
        this.charging = charging;
        this.canvas = width;
        this.displayPosition = displayPosition;
        int top = DialLayout.topBelowTitle(title.get_y(), title.get_height(), title.get_lineSpacing()) + 4;

        chargeLabel = text(widgets, "ChargeLabel", top, 32, 0, unit, 26);
        chargeValue = text(widgets, "Charge", top + 20, 78, 0, value, 50);
        int bar = top + 94, barLeft = left(bar + 14) - 14, barWidth = right(bar) - barLeft + 14;
        chargeBar = ClusterPixelControl.image("Hybrid_ChargeBar", new Image(), Color.WHITE, barLeft, bar, barWidth, 14);
        chargeBar.setUI(new ShiftLightUI(barWidth, 14, false));
        widgets.add(chargeBar);
        int row = top + 122;
        if (charging) {
            targetLabel = text(widgets, "CurrentLabel", row + 14, 34, 0, unit, 28);
            targetValue = null;
            chip(widgets, row + 58, 74, 2, 0, unit, new Choice("tile.hybrid.maximum") {
                boolean selected() {return Boolean.FALSE.equals(HybridTile.reducedCurrent());}
                boolean available() {return HybridTile.reducedCurrent() != null;}
                void tap() {HybridTile.selectCurrent(false);}
            });
            chip(widgets, row + 58, 74, 2, 1, unit, new Choice("tile.hybrid.reduced") {
                boolean selected() {return Boolean.TRUE.equals(HybridTile.reducedCurrent());}
                boolean available() {return HybridTile.reducedCurrent() != null;}
                void tap() {HybridTile.selectCurrent(true);}
            });
        } else {
            targetLabel = text(widgets, "TargetLabel", top, 32, 2, unit, 26);
            targetValue = text(widgets, "Target", top + 20, 78, 2, value, 50);
            goal(widgets, row, 3, 0, unit, HybridGoal.ELECTRIC, "tile.hybrid.electric");
            goal(widgets, row, 3, 1, unit, HybridGoal.HYBRID, "tile.hybrid.hybrid");
            goal(widgets, row, 3, 2, unit, HybridGoal.HOLD, "tile.hybrid.hold");
            for (int i = 0; i < HybridGoal.TARGETS.length; i++)
                goal(widgets, row + 62 + GAP, HybridGoal.TARGETS.length, i, unit, HybridGoal.TARGETS[i], null);
            chip(widgets, row + 2 * (62 + GAP), 50, 1, 0, unit, new Choice("tile.hybrid.remember") {
                boolean selected() {return HybridTile.remembers();}
                boolean available() {return HybridTile.canRemember();}
                void tap() {HybridTile.toggleMemory();}
                @Override String label() {
                    HybridGoal goal = HybridTile.remembered();
                    return goal == null ? super.label() : super.label() + ": " + name(goal);
                }
            });
        }
        status = text(widgets, "Status", height - 46, 32, 1, unit, STATUS_SIZE);
    }

    private static int skew(int y) {return Math.round((SKEW_END - y) * SLOPE);}

    /** First usable column at this height. Rows follow the slanted border, except where the screen edge cuts the tile. */
    private int left(int y) {
        switch (displayPosition) {
            case 0: return -4;
            case 3: return Math.max(skew(y) + 40, 53);
            case 5: return skew(y) - 62;
            default: return skew(y) + 40;
        }
    }

    private int right(int y) {
        return displayPosition == 5 ? canvas - 136 : canvas + skew(y) - (displayPosition == 0 ? 193 : 140);
    }

    static HybridPage add(List<AbstractWidget> widgets, boolean charging, int width, int height, int displayPosition,
            TextAreaModel title, TextAreaModel unit, TextAreaModel value) {
        return new HybridPage(widgets, charging, width, height, displayPosition, title, unit, value);
    }

    private static String name(HybridGoal goal) {
        switch (goal) {
            case ELECTRIC: return TileText.text("tile.hybrid.electric");
            case HYBRID: return TileText.text("tile.hybrid.hybrid");
            case HOLD: return TileText.text("tile.hybrid.hold");
            default: return goal.target + "%";
        }
    }

    /** One line across the tile. A text that does not fit into the height would stay hidden. */
    private TextArea text(List<AbstractWidget> widgets, String name, int y, int height, int alignment, TextAreaModel template, int size) {
        int middle = y + height / 2, left = left(middle);
        TextArea widget = PerformancePage.text("Hybrid_" + name, "", left, y, right(middle) - left, height, template, false);
        widget.set_alignmentHorizontal(alignment);
        widget.set_alignmentVertical(1);
        widget.set_baselineOffset(0);
        widget.set_lineBreakMode(TextAreaModel.LINEBREAKMODE_NONE);
        size(widget, size);
        widgets.add(widget);
        return widget;
    }

    private static void size(TextArea widget, int size) {
        FontAttribs font = new FontAttribs(widget.get_font());
        if (font.getSize() == size) return;
        font.setSize(size);
        widget.set_font(font);
    }

    private void goal(List<AbstractWidget> widgets, int y, int count, int index, TextAreaModel style, final HybridGoal goal, String key) {
        chip(widgets, y, 62, count, index, style, new Choice(key) {
            boolean selected() {return HybridTile.selected(goal);}
            boolean available() {return HybridTile.available(goal);}
            void tap() {HybridTile.select(goal);}
            @Override String label() {return name(goal);}
            @Override String widest() {return goal.target == 0 ? label() : "100%";}
        });
    }

    private void chip(List<AbstractWidget> widgets, int y, int height, int count, int index, TextAreaModel style, Choice choice) {
        int left = left(y + height), pitch = right(y + height) - left + GAP;
        int from = pitch * index / count, to = pitch * (index + 1) / count - GAP;
        Chip chip = new Chip("Hybrid_Chip_" + chips.size(), left + from, y, to - from + Math.round(height * SLOPE), height, style, choice);
        chips.add(chip);
        widgets.add(chip);
    }

    void update() {
        HybridState state = HybridTile.state();
        long language = HmiLanguage.revision();
        if (languageRevision != language) {
            languageRevision = language;
            chargeLabel.set_text(TileText.text("tile.hybrid.battery"));
            targetLabel.set_text(TileText.text(charging ? "tile.hybrid.current" : "tile.hybrid.target"));
        }
        set(chargeValue, state.charge < 0 ? NO_VALUE : state.charge + "%");
        double level = state.charge < 0 ? Double.NaN : state.charge / 100.0;
        if (((ShiftLightUI) chargeBar.getUI()).updateLevel(level, ShiftLightTheme.accentColor())) chargeBar.repaint();
        if (targetValue != null) set(targetValue, state.target == 0 ? NO_VALUE : state.target + "%");
        for (Chip chip : chips) chip.update();
        String text = status(state);
        if (!text.equals(status.get_text())) {
            size(status, Math.min(STATUS_SIZE, Chip.fit(text, status.get_width())));
            status.set_text(text);
        }
    }

    private String status(HybridState state) {
        if (charging) {
            if (HybridTile.reducedCurrent() == null) return TileText.text("vehicle.status.dataUnavailable");
            return outcome(HybridTile.currentOutcome());
        }
        if (!state.ready || state.control == HybridState.Option.UNKNOWN) return TileText.text("vehicle.status.dataUnavailable");
        if (state.control == HybridState.Option.ABSENT) return TileText.text("vehicle.status.unsupported");
        if (!state.ignition || state.control == HybridState.Option.BLOCKED) return TileText.text("vehicle.status.temporary");
        return outcome(HybridTile.outcome());
    }

    private static String outcome(HybridControl.Outcome outcome) {
        switch (outcome) {
            case CHANGING: return TileText.text("vehicle.status.changing");
            case UNAVAILABLE: return TileText.text("vehicle.status.temporary");
            case UNCONFIRMED: return TileText.text("vehicle.status.unconfirmed");
            case REJECTED: return TileText.text("vehicle.status.rejected");
            default: return "";
        }
    }

    private static void set(TextArea widget, String text) {if (!text.equals(widget.get_text())) widget.set_text(text);}

    /** Simulator diagnostics only. */
    void snapshot(Properties out, String prefix) {
        out.setProperty(prefix + "hybrid.charge", chargeValue.get_text());
        if (targetValue != null) out.setProperty(prefix + "hybrid.target", targetValue.get_text());
        out.setProperty(prefix + "hybrid.status", status.get_text());
        StringBuilder all = new StringBuilder();
        for (Chip chip : chips) {
            all.append(all.length() == 0 ? "" : " | ").append(chip.label.get_text()).append(chip.look.selected ? " [x]" : "")
                    .append(chip.is_enabled() ? "" : " (off)").append(" @").append(chip.getAbsX() + chip.get_width() / 2)
                    .append(',').append(chip.getAbsY() + chip.get_height() / 2);
        }
        out.setProperty(prefix + "hybrid.chips", all.toString());
    }

    private abstract static class Choice {
        private final String key;
        Choice(String key) {this.key = key;}
        abstract boolean selected();
        abstract boolean available();
        abstract void tap();
        String label() {return TileText.text(key);}
        /** The label that decides about the text size, so that all targets look the same. */
        String widest() {return label();}
    }

    /** A factory push button with its own look. Swiping over it still turns the page. */
    private static final class Chip extends Button {
        private final Choice choice;
        private final TextArea label;
        private final Look look;
        private final OutEventAdapter listener = new OutEventAdapter() {
            @Override public void outHMIEventFired(String event) {
                if (!"released".equals(event) || !choice.available()) return;
                try {
                    choice.tap();
                } catch (RuntimeException failure) {
                    System.err.println("[HYBRID] " + failure);
                }
                update();
            }
        };

        Chip(String name, int x, int y, int width, int height, TextAreaModel style, Choice choice) {
            this.choice = choice;
            ButtonParams params = new ButtonParams();
            params.x = x;
            params.y = y;
            params.width = width;
            params.height = height;
            params.layoutable = false;
            params.eventSender = name;
            init(params, name, 0);
            look = new Look(width, height);
            setUI(look);
            setController(new DefaultPushButtonController());
            label = PerformancePage.text(name + "_Label", "", 0, 0, width, height, style, false);
            label.set_alignmentHorizontal(1);
            label.set_alignmentVertical(1);
            label.set_baselineOffset(0);
            label.set_lineBreakMode(TextAreaModel.LINEBREAKMODE_NONE);
            setChildren(new WidgetModel[]{label});
        }

        @Override public void init(ViewModel view) {
            super.init(view);
            getController().addOutEventListener(listener);
        }

        @Override public void deInit() {
            getController().removeOutEventListener(listener);
            super.deInit();
        }

        void update() {
            String text = choice.label();
            if (!text.equals(label.get_text())) {
                size(label, fit(choice.widest(), get_width() - look.slant - 8));
                label.set_text(text);
            }
            boolean available = choice.available(), selected = choice.selected();
            if (available != is_enabled()) set_enabled(available);
            // A selected chip stays readable while the vehicle does not allow a change.
            int alpha = available || selected ? 255 : 110;
            if (get_alpha() != alpha) set_alpha(alpha);
            if (look.update(selected, ShiftLightTheme.accentColor())) {
                label.set_colorForeground(selected ? Color.BLACK : Color.WHITE);
                repaint();
            }
        }

        /** Conservative widths in the Skin2 font: 0.56 of its size for a character, 0.9 for a percent sign. */
        private static int fit(String text, int width) {
            float units = 0.56f * Math.max(1, text.length()) + (text.endsWith("%") ? 0.34f : 0);
            return Math.max(18, Math.min(30, (int) (width / units)));
        }
    }

    /** Slanted like the edge of the factory tile: outline, or filled with the accent colour when selected. */
    private static final class Look extends ButtonUI {
        private static final int OUTLINE = 0xFF6E757D, SURFACE = 0xFF23282E, PRESSED = 0xFF4A525B;
        final int slant;
        private final float width, height;
        boolean selected;
        private int accent;
        private VectorInstrumentsUI.FillArcMesh surface;
        private PolyLineDrawable outline;

        Look(int width, int height) {
            this.width = width;
            this.height = height;
            slant = Math.round(height * SLOPE);
        }

        boolean update(boolean nextSelected, int nextAccent) {
            if (selected == nextSelected && accent == nextAccent) return false;
            selected = nextSelected;
            accent = nextAccent;
            return true;
        }

        @Override public void paint(Graphics3D graphics, ViewModel view, WidgetModel widget, Rectangle clip, Rectangle bounds,
                boolean debug, float alpha, int effect) {
            try {
                int color = ((ButtonModel) widget).isPressed() ? PRESSED : selected ? accent : SURFACE;
                if (surface == null) surface = new VectorInstrumentsUI.FillArcMesh(graphics.getMeshManager(), 4);
                if (surface.argb != color)
                    surface.upload(new VectorDial.FillArc(new float[]{slant, 0, 0, height, width, 0, width - slant, height}, color), 0);
                surface.draw(graphics, 0, 0, alpha);
                if (outline == null) {
                    outline = graphics.getDrawableManager().createPolyLineDrawable();
                    outline.setCoordinates2D(new Point2f[]{new Point2f(slant, 1), new Point2f(width - 1, 1),
                            new Point2f(width - slant, height - 1), new Point2f(1, height - 1)});
                    outline.setClosed(true);
                    outline.setStrokeWidth(2);
                }
                outline.setColor(new Color4f(selected ? accent : OUTLINE));
                outline.setAlpha(alpha);
                outline.draw();
            } catch (DrawableException failure) {
                logDrawableError(failure);
            } catch (GraphicsException failure) {
                logDrawableError(new DrawableException(failure));
            }
            super.paint(graphics, view, widget, clip, bounds, debug, alpha, effect);
        }

        @Override public void deInit() {
            if (surface != null) surface.mesh.dispose();
            surface = null;
            disposeDrawable(outline);
            outline = null;
            super.deInit();
        }
    }
}
