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
import mccalculatorconnect.RemoteMenu.Group;

final class RemoteScreen extends AbstractContainerScreen<RemoteMenu> {
    private final RemoteMenu draft;
    private EditBox machine;
    private int x, y, visible;
    private static RemoteMenu approved;
    private static java.lang.ref.WeakReference<Player> owner = new java.lang.ref.WeakReference<>(null);

    static void open(Player player) {
        if (owner.get() != player) {
            owner = new java.lang.ref.WeakReference<>(player);
            approved = null;
        }
        RemoteMenu menu = new RemoteMenu();
        if (approved != null) {
            menu.capture(approved.rows, approved.machines);
            menu.machine = approved.machine;
            menu.approved = true;
        }
        Minecraft.m_91087_().m_91152_(new RemoteScreen(menu, player));
    }

    private RemoteScreen(RemoteMenu menu, Player player) {
        super(menu, player.m_150109_(), Component.m_237113_("MCCalc Remote"));
        draft = menu;
        f_97726_ = 232;
        f_97727_ = 218;
    }

    private void button(String text, int left, int top, int width, Runnable action) {
        m_142416_(Button.m_253074_(Component.m_237113_(text), b -> action.run())
            .m_252987_(x + left, y + top, width, 18).m_253136_());
    }

    @Override protected void m_7856_() {
        super.m_7856_();
        x = f_97735_;
        y = f_97736_;
        visible = 6;
        machine = new EditBox(f_96547_, x + 31, y + 32, 170, 16, Component.m_237113_("Machine"));
        machine.m_94199_(128);
        machine.m_94144_(draft.machine);
        machine.m_94151_(value -> { draft.machine = value; changed(); });
        m_142416_(machine);
        button("<", 8, 31, 19, () -> cycleMachine(-1));
        button(">", 205, 31, 19, () -> cycleMachine(1));
        button("Approve", 8, 193, 76, this::approve);
        button("Clear", 88, 193, 62, () -> {
            approved = null;
            draft.capture(java.util.List.of(), java.util.List.of());
            machine.m_94144_("");
        });
        button("Close", 154, 193, 70, this::m_7379_);
    }

    private void changed() {
        draft.approved = false;
        draft.notice = "";
    }

    private void cycleMachine(int step) {
        int n = draft.machines.size();
        if (n == 0) return;
        int i = draft.machines.indexOf(draft.machine);
        machine.m_94144_(draft.machines.get(Math.floorMod(i < 0 ? (step > 0 ? 0 : -1) : i + step, n)));
    }

    private void approve() {
        if (draft.rows.isEmpty() || draft.machine.isBlank()) {
            draft.notice = draft.rows.isEmpty() ? "Capture a recipe first" : "Choose or enter a machine";
            return;
        }
        approved = new RemoteMenu();
        approved.capture(draft.rows, draft.machines);
        approved.machine = draft.machine;
        draft.approved = true;
        draft.notice = "";
    }

    // The menu is local. Do not send vanilla slot clicks or close a server menu.
    @Override protected void m_6597_(Slot slot, int id, int key, ClickType type) {}
    @Override public void m_7379_() { Minecraft.m_91087_().m_91152_(null); }
    @Override public void m_7861_() {}
    @Override protected void m_280003_(GuiGraphics gui, int mx, int my) {}

    private int hovered(double mx, double my) {
        if (mx < x + 8 || mx >= x + 224 || my < y + 56 || my >= y + 176) return -1;
        int index = draft.offset + (int)((my - y - 56) / 20);
        return index < draft.rows.size() ? index : -1;
    }

    @Override public boolean m_6375_(double mx, double my, int key) {
        int i = hovered(mx, my);
        if (i < 0) return super.m_6375_(mx, my, key);
        Group g = draft.rows.get(i);
        if (g.choices().size() > 1) {
            int selected = Math.floorMod(g.selected() + (key == 1 ? -1 : 1), g.choices().size());
            draft.rows.set(i, new Group(g.role(), g.choices(), selected, g.slots()));
            changed();
        }
        return true;
    }

    @Override public boolean m_6050_(double mx, double my, double delta) {
        if (hovered(mx, my) < 0) return super.m_6050_(mx, my, delta);
        draft.offset = Math.max(0, Math.min(draft.rows.size() - visible,
            draft.offset - (int)Math.signum(delta)));
        return true;
    }

    private void text(GuiGraphics gui, String value, int left, int top, int colour) {
        gui.m_280056_(f_96547_, value, x + left, y + top, colour, false);
    }

    @Override protected void m_7286_(GuiGraphics gui, float delta, int mx, int my) {
        gui.m_280509_(x, y, x + 232, y + 218, 0xff866c42);
        gui.m_280509_(x + 1, y + 1, x + 231, y + 217, 0xff17181b);
        text(gui, "MCCalc Remote", 9, 7, 0xffffbf47);
        int n = draft.rows.size();
        if (n > 0) text(gui, (draft.offset + 1) + "-" + Math.min(draft.offset + visible, n)
            + " / " + n, 149, 7, 0xffdddddd);
        text(gui, "Machine (" + draft.machines.size() + " suggestions)", 9, 20, 0xffc1c6ca);
        if (n == 0) {
            gui.m_280137_(f_96547_, RemoteMenu.ready ? "Select a JEI recipe with +" : "JEI unavailable",
                          x + 116, y + 109, 0xffcccccc);
        }
        for (int i = 0; i < visible && draft.offset + i < n; i++) {
            Group g = draft.rows.get(draft.offset + i);
            int top = 56 + i * 20;
            gui.m_280509_(x + 8, y + top, x + 224, y + top + 19,
                hovered(mx, my) == draft.offset + i ? 0xff41444b : 0xff24262a);
            boolean out = g.role().equals("OUTPUT");
            text(gui, out ? "OUT" : g.role().equals("INPUT") ? "IN" : "CAT",
                 11, top + 6, out ? 0xff83e7a6 : 0xffefbe68);
            var part = g.part();
            if (!part.icon().m_41619_()) gui.m_280480_(part.icon(), x + 36, y + top + 1);
            String qty = g.amount() + part.unit();
            int right = 220 - f_96547_.m_92852_(Component.m_237113_(qty));
            String alt = g.choices().size() > 1 ? (g.selected()+1) + "/" + g.choices().size() + " " : "";
            text(gui, f_96547_.m_92834_(alt + part.name(), right - 60), 55, top + 6, 0xffeeeeee);
            text(gui, qty, right, top + 6, 0xffffffff);
        }
        text(gui, !draft.notice.isEmpty() ? draft.notice : draft.approved ? "Approved for this session"
            : "Preview only", 9, 180, draft.approved ? 0xff83e7a6 : 0xffefbe68);
    }

    @Override public void m_88315_(GuiGraphics gui, int mx, int my, float delta) {
        m_280273_(gui);
        super.m_88315_(gui, mx, my, delta);
        int i = hovered(mx, my);
        if (i >= 0 && !draft.rows.get(i).part().icon().m_41619_())
            gui.m_280153_(f_96547_, draft.rows.get(i).part().icon(), mx, my);
    }
}
