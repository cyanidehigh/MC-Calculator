package mccalculatorconnect;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.inventory.AbstractContainerScreen;
import net.minecraft.network.chat.Component;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.ClickType;
import net.minecraft.world.inventory.Slot;
import java.util.List;
import mccalculatorconnect.RemoteMenu.Entry;

final class RemoteScreen extends AbstractContainerScreen<RemoteMenu> {
    private static final int COLS = 7, CELL = 22, LEFT = 46, OUT = 18, IN = 87;
    private static final int GOLD = 0xffffbf47, LIGHT = 0xffe5e5e5;
    private final RemoteMenu draft;
    private EditBox machine, qty, chance;
    private Button kept, preferred, base, previous, next;
    private boolean loading;
    private int x, y;
    private Button save;
    private LiveLink.Session displayed;
    private java.util.concurrent.CompletableFuture<String> transfer;

    static void open(Player player) {
        Minecraft.m_91087_().m_91152_(new RemoteScreen(new RemoteMenu(), player));
    }

    private RemoteScreen(RemoteMenu menu, Player player) {
        super(menu, player.m_150109_(), Component.m_237113_("MCCalc Remote"));
        draft = menu;
        f_97726_ = 232;
        f_97727_ = 226;
    }

    private Button button(String title, int left, int top, int width, Runnable action) {
        return m_142416_(Button.m_253074_(Component.m_237113_(title), b -> action.run())
            .m_252987_(x + left, y + top, width, 18).m_253136_());
    }

    private EditBox field(String name, int left, int top, int width, int limit,
                          java.util.function.Consumer<String> setter) {
        var box = new EditBox(f_96547_, x + left, y + top, width, 15, Component.m_237113_(name));
        box.m_94199_(limit);
        box.m_94151_(s -> {
            if (!loading) { setter.accept(s); changed(); }
        });
        return m_142416_(box);
    }

    @Override protected void m_7856_() {
        super.m_7856_();
        x = f_97735_;
        y = f_97736_;
        machine = field("Machine", 68, 67, 133, 128, s -> draft.machine = s);
        loading = true;
        machine.m_94144_(draft.machine);
        loading = false;
        button("<", 46, 65, 18, () -> cycleMachine(-1));
        button(">", 205, 65, 18, () -> cycleMachine(1));
        for (int top : new int[]{OUT, IN}) {
            button("^", 204, top, 19, () -> scroll(top, -1));
            button("v", 204, top + 24, 19, () -> scroll(top, 1));
        }
        previous = button("<", 8, 134, 18, () -> cycle(-1));
        next = button(">", 206, 134, 18, () -> cycle(1));
        qty = field("Quantity", 36, 156, 65, 19, s -> draft.selected.quantity = s);
        chance = field("Chance", 157, 156, 52, 12, s -> draft.selected.chance = s);
        kept = button("", 110, 154, 114, () -> { draft.selected.kept ^= true; changed(); });
        preferred = button("", 8, 176, 106, () -> { draft.preferred ^= true; changed(); });
        base = button("", 118, 176, 106, () -> { draft.base ^= true; changed(); });
        button("Clear", 8, 200, 48, () -> {
            draft.capture(List.of(), List.of());
            machine.m_94144_("");
            select(null);
        });
        button("Close", 60, 200, 48, this::m_7379_);
        save = button("Approve & Save", 112, 200, 112, this::approve);
        save.f_93623_ = false;
        select(draft.selected);
    }

    private static void check(Button b, String name, boolean on) {
        b.m_93666_(Component.m_237113_((on ? "[x] " : "[ ] ") + name));
    }

    private void refresh() {
        check(preferred, "Desired route", draft.preferred);
        check(base, "Base material", draft.base);
        check(kept, "Doesn't use", draft.selected != null && draft.selected.kept);
    }

    private void changed() {
        draft.approved = false;
        draft.notice = "";
        refresh();
    }

    private void select(Entry entry) {
        m_7522_(null);
        draft.selected = entry;
        loading = true;
        qty.f_93624_ = entry != null;
        chance.f_93624_ = entry != null && entry.output();
        kept.f_93624_ = entry != null && !entry.output();
        previous.f_93624_ = next.f_93624_ = entry != null && entry.group.choices().size() > 1;
        qty.m_94144_(entry == null ? "" : entry.quantity);
        chance.m_94144_(entry == null ? "" : entry.chance);
        loading = false;
        refresh();
    }

    private void cycleMachine(int step) {
        int n = draft.machines.size();
        if (n == 0) return;
        int i = draft.machines.indexOf(draft.machine);
        machine.m_94144_(draft.machines.get(Math.floorMod(i < 0 ? (step > 0 ? 0 : -1) : i + step, n)));
    }

    private void cycle(int step) {
        draft.selected.cycle(step);
        select(draft.selected);
        changed();
    }

    private void approve() {
        if (transfer != null || displayed == null || !displayed.equals(LiveLink.live())) {
            draft.notice = "Link changed. Approve again";
            return;
        }
        if (draft.outputs.isEmpty() || draft.machine.isBlank()) {
            draft.notice = draft.outputs.isEmpty() ? "Capture a recipe first" : "Enter a machine";
            return;
        }
        for (var list : List.of(draft.outputs, draft.inputs)) {
            for (Entry entry : list) {
                if (!entry.problem().isEmpty()) {
                    int top = entry.output() ? OUT : IN;
                    scroll(top, list.indexOf(entry) / COLS - offset(top));
                    select(entry);
                    draft.notice = entry.problem();
                    return;
                }
            }
        }
        Entry output = draft.outputs.size() == 1 ? draft.outputs.get(0) : draft.selected;
        if (output == null || !output.output()) {
            draft.notice = "Select one output to save";
            return;
        }
        draft.notice = "Saving...";
        transfer = LiveLink.save(displayed, draft.payload(output));
    }

    private List<Entry> entries(int top) { return top == OUT ? draft.outputs : draft.inputs; }
    private int offset(int top) { return top == OUT ? draft.outputRow : draft.inputRow; }
    private void scroll(int top, int step) {
        int maximum = (entries(top).size() + COLS - 1) / COLS - 2;
        int row = Math.max(0, Math.min(maximum, offset(top) + step));
        if (top == OUT) draft.outputRow = row;
        else draft.inputRow = row;
    }

    private int grid(double mx, double my) {
        if (mx < x + LEFT || mx >= x + LEFT + COLS * CELL) return -1;
        if (my >= y + OUT && my < y + OUT + 2 * CELL) return OUT;
        if (my >= y + IN && my < y + IN + 2 * CELL) return IN;
        return -1;
    }

    private Entry hovered(double mx, double my) {
        int top = grid(mx, my);
        if (top < 0) return null;
        int index = (offset(top) + (int)(my - y - top) / CELL) * COLS + (int)(mx - x - LEFT) / CELL;
        return index < entries(top).size() ? entries(top).get(index) : null;
    }

    // The menu is local. Do not send vanilla slot clicks or close a server menu.
    @Override protected void m_6597_(Slot slot, int id, int key, ClickType type) {}
    @Override public void m_7379_() { Minecraft.m_91087_().m_91152_(null); }
    @Override public void m_7861_() {}
    @Override protected void m_280003_(GuiGraphics gui, int mx, int my) {}

    // Don't treat typed letters (notably the inventory key) as container shortcuts.
    @Override public boolean m_7933_(int key, int scan, int mods) {
        if (transfer != null) return true;
        for (var box : List.of(machine, qty, chance)) {
            if (box.m_93696_()) {
                if (key == 256 || key == 257) m_7522_(null);
                else box.m_7933_(key, scan, mods);
                return true;
            }
        }
        return super.m_7933_(key, scan, mods);
    }

    @Override public boolean m_6375_(double mx, double my, int key) {
        if (transfer != null) return true;
        Entry e = hovered(mx, my);
        if (e == null) return super.m_6375_(mx, my, key);
        draft.notice = "";
        select(e);
        if (key == 1 && e.group.choices().size() > 1) cycle(1);
        return true;
    }

    @Override public boolean m_6050_(double mx, double my, double delta) {
        int top = grid(mx, my);
        if (top < 0) return super.m_6050_(mx, my, delta);
        scroll(top, -(int)Math.signum(delta));
        return true;
    }

    private void text(GuiGraphics gui, String value, int left, int top, int colour) {
        gui.m_280056_(f_96547_, value, x + left, y + top, colour, false);
    }

    private void drawGrid(GuiGraphics gui, int top, Entry hover) {
        var list = entries(top);
        text(gui, top == OUT ? "Out" : "In", 9, top + 10, GOLD);
        text(gui, Integer.toString(list.size()), 9, top + 24, LIGHT);
        for (int i = 0; i < COLS * 2; i++) {
            int left = LEFT + CELL * (i % COLS), row = top + CELL * (i / COLS);
            int index = offset(top) * COLS + i;
            Entry e = index < list.size() ? list.get(index) : null;
            int colour = e == null ? 0xff45474a : e == draft.selected ? GOLD :
                e == hover ? LIGHT : e.kept ? 0xff67c8be : 0xff77797b;
            int a = x + left, b = y + row;
            gui.m_280509_(a, b, a + 21, b + 21, colour);
            gui.m_280509_(a + 1, b + 1, a + 20, b + 20, 0xff282b2f);
            if (e == null) continue;
            String count = e.quantity.length() > 3 ? "..." : e.quantity;
            if (!e.part().icon().m_41619_()) {
                gui.m_280480_(e.part().icon(), a + 2, b + 2);
                gui.m_280302_(f_96547_, e.part().icon(), a + 2, b + 2, count);
            } else {
                text(gui, "mB", left + 3, row + 2, 0xff74cfff);
                text(gui, count, left + 2, row + 11, LIGHT);
            }
        }
    }

    @Override protected void m_7286_(GuiGraphics gui, float delta, int mx, int my) {
        gui.m_280509_(x, y, x + 232, y + 226, 0xff866c42);
        gui.m_280509_(x + 1, y + 1, x + 231, y + 225, 0xff17181b);
        text(gui, "MCCalc Remote", 9, 6, GOLD);
        String status = displayed == null ? "Offline" : "Live: " + displayed.profile();
        text(gui, f_96547_.m_92834_(status, 132), 93, 6, displayed == null ? LIGHT : 0xff83e7a6);
        drawGrid(gui, OUT, hovered(mx, my));
        drawGrid(gui, IN, hovered(mx, my));
        text(gui, "Process", 5, 70, LIGHT);
        Entry e = draft.selected;
        String line = !RemoteMenu.ready ? "JEI unavailable" : "Select a JEI recipe with +";
        if (e != null) {
            int n = e.group.choices().size();
            line = (n > 1 ? (e.choice + 1) + "/" + n + " " : "") + e.part().name() + e.part().unit();
            text(gui, "Qty", 9, 159, LIGHT);
            if (e.output()) {
                text(gui, "Chance", 112, 159, LIGHT);
                text(gui, "%", 213, 159, LIGHT);
            }
        }
        boolean error = !draft.notice.isEmpty();
        text(gui, f_96547_.m_92834_(error ? draft.notice : line, 174), 29, 139,
             draft.approved ? 0xff83e7a6 : error ? GOLD : LIGHT);
    }

    @Override public void m_88315_(GuiGraphics gui, int mx, int my, float delta) {
        if (transfer != null && transfer.isDone()) {
            draft.notice = transfer.join();
            draft.approved = draft.notice.equals("Saved");
            transfer = null;
        }
        displayed = LiveLink.live();
        save.f_93623_ = displayed != null && transfer == null && !draft.approved;
        save.m_93666_(Component.m_237113_(draft.outputs.size() > 1 ? "Save selected" : "Approve & Save"));
        m_280273_(gui);
        super.m_88315_(gui, mx, my, delta);
        Entry e = hovered(mx, my);
        if (e == null) return;
        if (!e.part().icon().m_41619_()) gui.m_280153_(f_96547_, e.part().icon(), mx, my);
        else gui.m_280557_(f_96547_, Component.m_237113_(e.part().name() + " " + e.quantity + " mB"), mx, my);
    }
}
