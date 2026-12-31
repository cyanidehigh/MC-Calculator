package mccalculatorconnect;

import java.util.*;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.item.ItemStack;

// Client-only preview: no real slots, inventory operations or network packets.
public final class RemoteMenu extends AbstractContainerMenu {
    record Part(Object identity, Object tag, String name, ItemStack icon, long count, String unit) {}
    record Group(String role, List<Part> choices, int selected, int slots) {
        Part part() { return choices.get(selected); }
        long amount() { return part().count() * slots; }
    }

    static boolean ready;
    final List<Group> rows = new ArrayList<>();
    List<String> machines = List.of();
    String machine = "";
    int offset;
    boolean approved;
    String notice = "";

    RemoteMenu() { super(null, -1); }

    void capture(List<Group> parts, List<String> stations) {
        rows.clear();
        rows.addAll(parts);
        machines = stations;
        machine = stations.size() == 1 ? stations.get(0) : "";
        offset = 0;
        approved = false;
        notice = "";
    }

    @Override public ItemStack m_7648_(Player player, int slot) { return ItemStack.f_41583_; }
    @Override public boolean m_6875_(Player player) { return true; }
}
