package mccalculatorconnect;

import java.util.*;
import com.google.gson.*;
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

    static final class Entry {
        final Group group;
        int choice;
        String quantity;
        String chance = "100";
        boolean kept;

        Entry(Group g) {
            group = g;
            choice = g.selected();
            kept = g.role().equals("CATALYST");
            quantity = Long.toString(g.amount());
        }

        Entry(Entry other) {
            this(other.group);
            choice = other.choice;
            quantity = other.quantity;
            chance = other.chance;
            kept = other.kept;
        }

        Part part() { return group.choices().get(choice); }
        boolean output() { return group.role().equals("OUTPUT"); }

        JsonObject payload() {
            JsonObject row = new JsonObject();
            row.addProperty("item", part().name());
            row.addProperty("unit", part().unit().isBlank() ? "item" : "mB");
            row.addProperty("amount", Long.parseLong(quantity));
            row.addProperty("consumed", !kept);
            return row;
        }

        void cycle(int delta) {
            boolean original = quantity.equals(Long.toString(part().count() * group.slots()));
            choice = Math.floorMod(choice + delta, group.choices().size());
            if (original) quantity = Long.toString(part().count() * group.slots());
        }

        String problem() {
            try {
                if (!quantity.matches("[0-9]+") || Long.parseLong(quantity) < 1) return "Invalid quantity";
            } catch (NumberFormatException e) { return "Invalid quantity"; }
            if (output()) {
                if (!chance.matches("[0-9]*[.]?[0-9]+")) return "Invalid chance";
                var percent = new java.math.BigDecimal(chance);
                if (percent.signum() <= 0 || percent.compareTo(java.math.BigDecimal.valueOf(100)) > 0)
                    return "Chance must be > 0 and <= 100";
            }
            return "";
        }
    }

    static boolean ready;
    final List<Entry> outputs = new ArrayList<>();
    final List<Entry> inputs = new ArrayList<>();
    List<String> machines = List.of();
    String machine = "";
    int outputRow, inputRow;
    Entry selected;
    boolean preferred, base;
    boolean approved;
    String notice = "";

    RemoteMenu() { super(null, -1); }

    void capture(List<Group> parts, List<String> stations) {
        outputs.clear();
        inputs.clear();
        for (Group group : parts) {
            Entry entry = new Entry(group);
            (entry.output() ? outputs : inputs).add(entry);
        }
        selected = outputs.isEmpty() ? null : outputs.get(0);
        machines = stations;
        machine = "";
        outputRow = inputRow = 0;
        preferred = base = false;
        approved = false;
        notice = "";
    }

    JsonObject payload(Entry output) {
        JsonObject recipe = new JsonObject();
        recipe.add("output", output.payload());
        recipe.addProperty("chance", new java.math.BigDecimal(output.chance));
        recipe.addProperty("machine", machine.strip());
        recipe.addProperty("preferred", preferred);
        recipe.addProperty("base", base);
        JsonArray parts = new JsonArray();
        for (Entry e : inputs) parts.add(e.payload());
        recipe.add("inputs", parts);
        return recipe;
    }

    @Override public ItemStack m_7648_(Player player, int slot) { return ItemStack.f_41583_; }
    @Override public boolean m_6875_(Player player) { return true; }
}
