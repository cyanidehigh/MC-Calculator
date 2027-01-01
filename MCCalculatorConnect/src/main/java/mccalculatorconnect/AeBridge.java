package mccalculatorconnect;

import appeng.api.networking.*;
import appeng.api.stacks.AEItemKey;
import appeng.api.stacks.AEFluidKey;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import appeng.api.stacks.GenericStack;
import appeng.api.crafting.IPatternDetails;
import java.util.EnumSet;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;

final class AeBridge extends BridgeEntity implements IInWorldGridNodeHost {
    private final IManagedGridNode grid;

    AeBridge(BlockPos pos, BlockState state) {
        super(pos, state);
        status = "Starting";
        grid = GridHelper.createManagedNode(this, (host, node) -> host.m_6596_())
            .setInWorldNode(true).setExposedOnSides(EnumSet.allOf(Direction.class))
            .setFlags(GridFlags.CANNOT_CARRY).setIdlePowerUsage(1.0)
            .setVisualRepresentation(state.m_60734_());
    }

    @Override public IGridNode getGridNode(Direction side) { return grid.getNode(); }

    private static JsonObject part(GenericStack stack, long multiplier) {
        var key = stack.what();
        boolean fluid = key instanceof AEFluidKey;
        if (!fluid && !(key instanceof AEItemKey)) throw new IllegalArgumentException();
        long quantity = Math.multiplyExact(stack.amount(), multiplier);
        if (quantity <= 0 || quantity >= (1L << 53)) throw new IllegalArgumentException();
        var part = new JsonObject();
        part.addProperty("item", key.getDisplayName().getString());
        part.addProperty("id", key.getId().toString());
        part.addProperty("unit", fluid ? "mB" : "item");
        part.addProperty("amount", quantity);
        part.addProperty("tagged", fluid ? ((AEFluidKey)key).hasTag() : ((AEItemKey)key).hasTag());
        return part;
    }

    private static JsonObject describe(IPatternDetails pattern) {
        var row = new JsonObject();
        row.addProperty("definition", pattern.getDefinition().getId().toString());
        var inputs = new JsonArray();
        for (var input : pattern.getInputs()) {
            var choices = new JsonArray();
            for (var stack : input.getPossibleInputs()) {
                var entry = part(stack, input.getMultiplier());
                var remainder = input.getRemainingKey(stack.what());
                entry.addProperty("consumed", !stack.what().equals(remainder));
                if (remainder != null) entry.addProperty("returns", remainder.getDisplayName().getString());
                choices.add(entry);
            }
            if (choices.size() == 0) throw new IllegalArgumentException();
            inputs.add(choices);
        }
        var outputs = new JsonArray();
        for (var output : pattern.getOutputs()) outputs.add(part(output, 1));
        row.add("inputs", inputs);
        row.add("outputs", outputs);
        return row;
    }

    @Override JsonArray patterns() {
        if (!grid.isActive() || grid.getNode().getConnectedSides().isEmpty())
            throw new IllegalStateException("Offline");
        var service = grid.getNode().getGrid().getCraftingService();
        var rows = new JsonArray();
        var seen = new java.util.HashSet<IPatternDetails>();
        for (var key : service.getCraftables(k -> true)) {
            for (var pattern : service.getCraftingFor(key)) {
                if (!seen.add(pattern)) continue;
                if (rows.size() >= 20000) throw new IllegalStateException("Too many patterns");
                try {
                    rows.add(describe(pattern));
                } catch (RuntimeException unsupported) {
                    // Keep the skipped count visible without importing a partial recipe.
                    rows.add(new JsonObject());
                }
            }
        }
        return rows;
    }

    // Server thread only. Read AE2's view, never extract, simulate or request crafts.
    @Override JsonArray inventory() {
        if (!grid.isActive() || grid.getNode().getConnectedSides().isEmpty())
            throw new IllegalStateException("Offline");
        var rows = new JsonArray();
        for (var entry : grid.getNode().getGrid().getStorageService().getCachedInventory()) {
            var key = entry.getKey();
            long amount = entry.getLongValue();
            if (amount == 0) continue;
            boolean fluid = key instanceof AEFluidKey;
            if (!fluid && !(key instanceof AEItemKey)) continue;
            if (amount < 0 || rows.size() >= 100000) throw new IllegalStateException("Invalid inventory");
            var row = new JsonArray();
            row.add(key.getDisplayName().getString());
            row.add(key.getId().toString());
            row.add(fluid ? "mB" : "item");
            row.add(Long.toString(amount));
            row.add(fluid ? ((AEFluidKey)key).hasTag() : ((AEItemKey)key).hasTag());
            rows.add(row);
        }
        return rows;
    }

    @Override void tick(Level level) {
        // Wait until the block entity is in the world before discovering neighbours.
        if (!grid.isReady()) grid.create(level, m_58899_());
        else if (level.m_46467_() % 10 != 0) return;
        var node = grid.getNode();
        String next = node == null || node.getConnectedSides().isEmpty() ? "Disconnected"
            : !grid.isPowered() ? "No power" : grid.isActive() ? "Online" : "Starting";
        if (!status.equals(next)) {
            status = next;
            level.m_7260_(m_58899_(), m_58900_(), m_58900_(), 2);
        }
    }

    @Override public void m_142466_(CompoundTag tag) {
        super.m_142466_(tag);
        if (!tag.m_128441_("BridgeStatus")) grid.loadFromNBT(tag);
    }

    @Override protected void m_183515_(CompoundTag tag) {
        super.m_183515_(tag);
        grid.saveToNBT(tag);
    }

    @Override public void m_7651_() {
        grid.destroy();
        super.m_7651_();
    }

    @Override public void onChunkUnloaded() {
        grid.destroy();
        super.onChunkUnloaded();
    }
}
